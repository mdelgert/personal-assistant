import type { AppendMessage, AttachmentAdapter } from "@assistant-ui/react";
import type { FileUIPart, TextUIPart } from "ai";

/** The server refuses larger files too, but only after they are sent. */
const LARGEST_FILE = 10 * 1024 * 1024;

const readAsUrl = (file: File) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });

export const imageAttachments: AttachmentAdapter = {
  accept: "image/png,image/jpeg,image/webp,image/gif",
  async add({ file }) {
    const tooLarge = file.size > LARGEST_FILE;
    return {
      id: crypto.randomUUID(),
      type: "image",
      name: file.name,
      contentType: file.type,
      file,
      status: tooLarge
        ? { type: "incomplete", reason: "error", message: "An image can be at most 10 MB" }
        : { type: "requires-action", reason: "composer-send" },
    };
  },
  async send(attachment) {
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
