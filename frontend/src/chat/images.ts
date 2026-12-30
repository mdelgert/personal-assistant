import type { AppendMessage, AttachmentAdapter } from "@assistant-ui/react";
import type { FileUIPart, TextUIPart } from "ai";

/** The server refuses larger files too, but only after they are sent. */
const LARGEST_FILE = 10 * 1024 * 1024;

/** Models shrink larger pictures themselves. */
const LONGEST_SIDE = 2048;

const readAsUrl = (file: File) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });

/** The picture drawn again: the right way up, not too large, and as PNG or JPEG only. */
async function redraw(file: File): Promise<File> {
  const picture = await createImageBitmap(file);
  const scale = Math.min(1, LONGEST_SIDE / Math.max(picture.width, picture.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(picture.width * scale));
  canvas.height = Math.max(1, Math.round(picture.height * scale));
  canvas.getContext("2d")?.drawImage(picture, 0, 0, canvas.width, canvas.height);
  picture.close();
  const type = file.type === "image/jpeg" ? "image/jpeg" : "image/png";
  const drawn = await new Promise<Blob | null>((done) => canvas.toBlob(done, type, 0.9));
  if (!drawn) throw new Error("The browser can't draw this image");
  return new File([drawn], file.name, { type });
}

export const imageAttachments: AttachmentAdapter = {
  accept: "image/png,image/jpeg,image/webp,image/gif",
  async add({ file }) {
    const attachment = { id: crypto.randomUUID(), type: "image" as const, name: file.name };
    const failed = (message: string) => ({
      ...attachment,
      contentType: file.type,
      file,
      status: { type: "incomplete" as const, reason: "error" as const, message },
    });
    if (file.size > LARGEST_FILE) return failed("An image can be at most 10 MB");
    try {
      const drawn = await redraw(file);
      const status = { type: "requires-action" as const, reason: "composer-send" as const };
      return { ...attachment, contentType: drawn.type, file: drawn, status };
    } catch {
      return failed("This image can't be opened");
    }
  },
  async send(attachment) {
    // Keeps the message in the box, so the image can be removed.
    if (attachment.status.type === "incomplete") throw new Error(attachment.status.message);
    const image = await readAsUrl(attachment.file);
    return {
      ...attachment,
      status: { type: "complete" },
      content: [{ type: "image", image, filename: attachment.name }],
    };
  },
  async remove() {},
};

/** The text and pictures of a message, in the form the AI SDK sends. */
export function partsOf({ content, attachments = [] }: AppendMessage): (TextUIPart | FileUIPart)[] {
  const parts: (TextUIPart | FileUIPart)[] = [];
  for (const part of [...content, ...attachments.flatMap((attachment) => attachment.content)]) {
    if (part.type === "text") parts.push({ type: "text", text: part.text });
    if (part.type !== "image") continue;
    const mediaType = /^data:([^;,]+)/.exec(part.image)?.[1] ?? "image/png";
    parts.push({ type: "file", mediaType, url: part.image });
  }
  return parts;
}
