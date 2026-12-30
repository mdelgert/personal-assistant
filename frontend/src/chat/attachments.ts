import {
  type AppendMessage,
  type Attachment,
  type AttachmentAdapter,
  type CompleteAttachment,
  CompositeAttachmentAdapter,
  type PendingAttachment,
  SimpleTextAttachmentAdapter,
} from "@assistant-ui/react";
import type { FileUIPart, TextUIPart } from "ai";
import { useSyncExternalStore } from "react";

/** The server refuses larger files too, but only after they are sent. */
const LARGEST_FILE = 10 * 1024 * 1024;

const LARGEST_TEXT = 256 * 1024;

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

const imageAttachments: AttachmentAdapter = {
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

/** By ending, because browsers know few of these types. */
const TEXT_FILES =
  ".txt .md .markdown .rst .log .csv .tsv .json .jsonl .yaml .yml .toml .ini .cfg .conf .xml .html .css .svg " +
  ".js .jsx .ts .tsx .py .sh .ps1 .sql .c .h .cpp .hpp .cs .go .java .kt .rs .rb .php .swift .lua .diff .patch";

/** Refuses what isn't text. The server writes the file into the message for the model. */
class TextAttachments extends SimpleTextAttachmentAdapter {
  override accept = TEXT_FILES.replaceAll(" ", ",");

  override async add({ file }: { file: File }) {
    const attachment = await super.add({ file });
    const failed = (message: string) => ({
      ...attachment,
      status: { type: "incomplete" as const, reason: "error" as const, message },
    });
    if (file.size > LARGEST_TEXT) return failed("A text file can be at most 256 KB");
    try {
      const text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      if (!text.includes("\0")) return attachment;
    } catch {}
    return failed(`${file.name} isn't a text file`);
  }

  override async send(attachment: Parameters<SimpleTextAttachmentAdapter["send"]>[0]) {
    if (attachment.status.type === "incomplete") throw new Error(attachment.status.message);
    // As a file, so that the message shows it as one and not all of its text.
    const plain = new File([attachment.file], attachment.name, { type: "text/plain" });
    const data = await readAsUrl(plain);
    return {
      ...attachment,
      status: { type: "complete" as const },
      content: [{ type: "file" as const, data, mimeType: "text/plain", filename: attachment.name }],
    };
  }
}

const textAttachments = new TextAttachments();
const allAttachments = new CompositeAttachmentAdapter([imageAttachments, textAttachments]);

/** Whether the model picked in the open chat can see images. */
let sees = false;
const watchers = new Set<() => void>();
export function setSeesImages(now: boolean) {
  if (sees === now) return;
  sees = now;
  for (const watcher of watchers) watcher();
}

/** What can be attached with that model. */
export const useAttachments = () =>
  useSyncExternalStore(
    (watcher) => {
      watchers.add(watcher);
      return () => watchers.delete(watcher);
    },
    () => (sees ? allAttachments : textAttachments),
  );

/** The files that can go with a message now. The others stay in the message box. */
export async function readyToSend(waiting: readonly Attachment[]): Promise<CompleteAttachment[]> {
  const ready = await Promise.all(
    waiting.map(async (attachment) => {
      if (attachment.status.type === "complete") return attachment as CompleteAttachment;
      if (attachment.type === "image" && !sees) return undefined;
      return allAttachments.send(attachment as PendingAttachment).catch(() => undefined);
    }),
  );
  return ready.filter((attachment) => attachment !== undefined);
}

/** The text and files of a message, in the form the AI SDK sends. */
export function partsOf({ content, attachments = [] }: AppendMessage): (TextUIPart | FileUIPart)[] {
  const parts: (TextUIPart | FileUIPart)[] = [];
  for (const part of [...content, ...attachments.flatMap((attachment) => attachment.content)]) {
    if (part.type === "text") parts.push({ type: "text", text: part.text });
    if (part.type === "file") {
      const { data: url, mimeType: mediaType, filename } = part;
      parts.push({ type: "file", mediaType, url, ...(filename && { filename }) });
    }
    if (part.type !== "image") continue;
    const mediaType = /^data:([^;,]+)/.exec(part.image)?.[1] ?? "image/png";
    parts.push({ type: "file", mediaType, url: part.image });
  }
  return parts;
}
