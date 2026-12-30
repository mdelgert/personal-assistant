import type { SpeechSynthesisAdapter } from "@assistant-ui/react";

const voices = () => (typeof speechSynthesis === "undefined" ? [] : speechSynthesis.getVoices());

/** Chrome also offers voices that send the text to Google, so use only those on this computer. */
function localVoice() {
  const local = voices().filter((voice) => voice.localService);
  const language = navigator.language.slice(0, 2);
  return (
    local.find((voice) => voice.default && voice.lang.startsWith(language)) ??
    local.find((voice) => voice.lang.startsWith(language)) ??
    local[0]
  );
}

export const canSpeak = () => localVoice() !== undefined;

export function onVoicesChange(listener: () => void) {
  if (typeof speechSynthesis === "undefined") return () => {};
  speechSynthesis.addEventListener("voiceschanged", listener);
  return () => speechSynthesis.removeEventListener("voiceschanged", listener);
}

export const localSpeech: SpeechSynthesisAdapter = {
  speak(text) {
    const utterance = new SpeechSynthesisUtterance(text);
    const listeners = new Set<() => void>();
    const end = (reason: "finished" | "cancelled" | "error", error?: unknown) => {
      if (result.status.type === "ended") return;
      result.status = { type: "ended", reason, error };
      for (const listener of listeners) listener();
    };
    const result: SpeechSynthesisAdapter.Utterance = {
      status: { type: "running" },
      cancel: () => {
        speechSynthesis.cancel();
        end("cancelled");
      },
      subscribe: (listener) => {
        listeners.add(listener);
        return () => listeners.delete(listener);
      },
    };
    const voice = localVoice();
    if (!voice) {
      queueMicrotask(() => end("error", "This browser has no voice of its own"));
      return result;
    }
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.addEventListener("end", () => end("finished"));
    utterance.addEventListener("error", (event) => end("error", event.error));
    speechSynthesis.speak(utterance);
    return result;
  },
};
