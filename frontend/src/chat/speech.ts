import type { SpeechSynthesisAdapter } from "@assistant-ui/react";
import { checkedFetch, read } from "../api";
import type { ReadAloud, VoiceState } from "../api-types";
import { preferences } from "../preferences";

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

/** Whether the app itself can speak and hold a voice chat. Asked once, and after each change. */
let server: VoiceState | undefined;
let asked = false;
const listeners = new Set<() => void>();

function askServer() {
  if (asked) return;
  asked = true;
  read<VoiceState>("voice").then(
    (state) => {
      server = state;
      for (const listener of listeners) listener();
    },
    () => {
      asked = false;
    },
  );
}

/** Ask again: the owner chose who listens, or a download is done. */
export function speechChanged() {
  asked = false;
  askServer();
}

export const voiceState = () => server;

export const canSpeak = () => server?.speaks || localVoice() !== undefined;

export function onSpeechChange(listener: () => void) {
  askServer();
  listeners.add(listener);
  if (typeof speechSynthesis !== "undefined")
    speechSynthesis.addEventListener("voiceschanged", listener);
  return () => {
    listeners.delete(listener);
    if (typeof speechSynthesis !== "undefined")
      speechSynthesis.removeEventListener("voiceschanged", listener);
  };
}

/** What assistant-ui follows while a reply is read. `stop` is called once, however it ends. */
function utterance(stop: () => void) {
  const listeners = new Set<() => void>();
  const end = (reason: "finished" | "cancelled" | "error", error?: unknown) => {
    if (result.status.type === "ended") return;
    result.status = { type: "ended", reason, error };
    stop();
    for (const listener of listeners) listener();
  };
  const result: SpeechSynthesisAdapter.Utterance = {
    status: { type: "running" },
    cancel: () => end("cancelled"),
    subscribe: (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
  return { result, end };
}

/** Each WAV file in the stream. Its fifth to eighth byte say how long the rest is. */
async function* files(stream: ReadableStream<Uint8Array>) {
  const reader = stream.getReader();
  let bytes = new Uint8Array();
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    const joined = new Uint8Array(bytes.length + value.length);
    joined.set(bytes);
    joined.set(value, bytes.length);
    bytes = joined;
    while (bytes.length >= 8) {
      const size = new DataView(bytes.buffer, bytes.byteOffset).getUint32(4, true) + 8;
      if (bytes.length < size) break;
      yield bytes.slice(0, size).buffer;
      bytes = bytes.slice(size);
    }
  }
}

/** The app's own voice, the one from Settings. It starts with the first sentence that is ready. */
function serverSpeech(text: string) {
  // Made at the press of the button, or the browser would keep it silent.
  const context = new AudioContext();
  const request = new AbortController();
  const { result, end } = utterance(() => {
    request.abort();
    void context.close();
  });
  const play = async () => {
    const { voice } = preferences();
    const body: ReadAloud = { text, ...(voice && { voice }) };
    const response = await checkedFetch("/api/voice/read", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: request.signal,
    });
    let until = 0;
    if (response.body)
      for await (const file of files(response.body)) {
        const sound = context.createBufferSource();
        sound.buffer = await context.decodeAudioData(file);
        sound.connect(context.destination);
        const start = Math.max(until, context.currentTime);
        sound.start(start);
        until = start + sound.buffer.duration;
      }
    setTimeout(() => end("finished"), Math.max(0, until - context.currentTime) * 1000);
  };
  // After Stop this changes nothing: it has ended already.
  play().catch((error) => end("error", error));
  return result;
}

/** The server does this for its own voice, in aloud.py. */
const withoutMarkdown = (text: string) =>
  text
    .replace(
      /^[ \t]*(`{3,}|~{3,})[^`\n]*\n(?:[\s\S]*?\n)??(?:[ \t]*\1[ \t]*$|(?![\s\S]))/gm,
      "The code is on the screen.",
    )
    .replace(/(?:^[ \t]*\|.*(?:\n|$))+/gm, "The table is on the screen.\n")
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/^[ \t]*(?:#+|>|[-*+])[ \t]+/gm, "")
    .replace(/[*`~#_|\\]+/g, " ");

function browserSpeech(text: string) {
  const { result, end } = utterance(() => speechSynthesis.cancel());
  const voice = localVoice();
  if (!voice) {
    queueMicrotask(() => end("error", "This browser has no voice of its own"));
    return result;
  }
  const words = new SpeechSynthesisUtterance(withoutMarkdown(text));
  words.voice = voice;
  words.lang = voice.lang;
  words.addEventListener("end", () => end("finished"));
  words.addEventListener("error", (event) => end("error", event.error));
  speechSynthesis.speak(words);
  return result;
}

export const speech: SpeechSynthesisAdapter = {
  speak: (text) => (server?.speaks ? serverSpeech(text) : browserSpeech(text)),
};
