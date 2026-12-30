import type { DataUIPart, UIDataTypes } from "ai";
import { useSyncExternalStore } from "react";

type Progress = { call: string; done: number; total: number | null; message: string | null };

/** The latest progress of a tool call. The server sends it beside the reply, and it isn't saved. */
let latest: Progress | undefined;
const listeners = new Set<() => void>();

export function onProgress(part: DataUIPart<UIDataTypes>) {
  if (part.type !== "data-progress") return;
  latest = part.data as Progress;
  for (const listener of listeners) listener();
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

/** For example "2 of 5, reading". Empty when this call has said nothing. */
export function useProgress(call: string): string {
  const progress = useSyncExternalStore(subscribe, () => latest);
  if (progress?.call !== call) return "";
  const { done, total, message } = progress;
  return [total ? `${done} of ${total}` : `${done}`, message].filter(Boolean).join(", ");
}
