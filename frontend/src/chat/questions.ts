import type { DataUIPart, UIDataTypes } from "ai";
import { useSyncExternalStore } from "react";
import type { Question } from "../api-types";

/** The open questions. They come beside the reply, like progress, and end with it. */
let open: Question[] = [];
const listeners = new Set<() => void>();

export function onQuestion(part: DataUIPart<UIDataTypes>) {
  if (part.type !== "data-question") return;
  const question = part.data as Question;
  open = open.filter((each) => each.id !== question.id);
  if (question.open) open = [...open, question];
  for (const listener of listeners) listener();
}

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

/** What a tool call's server asks now, if anything. */
export const useQuestion = (call: string) =>
  useSyncExternalStore(subscribe, () => open).find((question) => question.call === call);
