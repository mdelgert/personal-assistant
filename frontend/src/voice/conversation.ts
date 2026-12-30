import type { PipecatClient } from "@pipecat-ai/client-js";
import { preferences } from "../preferences";
import { Sound } from "./sound";

export type VoiceState = {
  status: "off" | "connecting" | "listening" | "speaking";
  muted: boolean;
  /** Why it ended or never started, if the owner didn't end it. */
  problem?: string;
};

/** What the server asks the page to do. See voice.py. */
export type VoiceMessage =
  { type: "said"; text: string } | { type: "interrupted"; chat: string; reply: string };

type Call = { id: string; sound: Sound; client?: PipecatClient };
type Page = (message: VoiceMessage) => Promise<void> | void;

const OFF: VoiceState = { status: "off", muted: false };

let state = OFF;
const watchers = new Set<() => void>();
let call: Call | undefined;
let page: Page = () => {};
/** Messages are handled one at a time: a cut-off reply is reloaded before the next question. */
let handled: Promise<void> = Promise.resolve();

function change(next: Partial<VoiceState>) {
  state = { ...state, ...next };
  for (const watcher of watchers) watcher();
}

function end(problem?: string) {
  const ended = call;
  call = undefined;
  if (!ended) return;
  ended.sound.close();
  ended.client?.disconnect().catch(() => {});
  state = OFF;
  change(problem ? { problem } : {});
}

function reason(error: unknown) {
  switch (error instanceof DOMException ? error.name : "") {
    case "NotAllowedError":
      return "The browser blocked the microphone. Allow it for this page, then try again.";
    case "NotFoundError":
      return "No microphone was found.";
    case "NotReadableError":
      return "The microphone is in use by another program.";
    default:
      return "The voice conversation could not start.";
  }
}

async function start() {
  if (call) return;
  if (!navigator.mediaDevices) {
    state = OFF;
    return change({ problem: "This browser can't use a microphone here." });
  }
  const mine: Call = { id: crypto.randomUUID(), sound: new Sound() };
  call = mine;
  state = OFF;
  change({ status: "connecting" });
  /** Passes news on only while this is still the open conversation. */
  const current =
    <T extends unknown[]>(then: (...news: T) => void) =>
    (...news: T) => {
      if (call === mine) then(...news);
    };
  const ended = current(() => end("The voice conversation ended."));
  try {
    const [pipecat, { WebSocketTransport }] = await Promise.all([
      import("@pipecat-ai/client-js"),
      import("@pipecat-ai/websocket-transport"),
      mine.sound.open(current(() => end("The microphone was disconnected."))),
    ]);
    if (call !== mine) return;
    pipecat.setAboutClient({ library: "personal-assistant" });
    mine.client = new pipecat.PipecatClient({
      transport: new WebSocketTransport({ mediaManager: mine.sound }),
      callbacks: {
        onBotReady: current(() => change({ status: "listening" })),
        onBotStartedSpeaking: current(() => change({ status: "speaking" })),
        onBotStoppedSpeaking: current(() => change({ status: "listening" })),
        onServerMessage: current((message: VoiceMessage) => {
          handled = handled.then(() => page(message)).catch(() => {});
        }),
        onError: ended,
        onDisconnected: ended,
      },
    });
    const address = new URL(`/api/voice?id=${mine.id}`, location.href);
    const { voice } = preferences();
    if (voice) address.searchParams.set("voice", voice);
    address.protocol = address.protocol.replace("http", "ws");
    await mine.client.connect({ wsUrl: address.href });
  } catch (error) {
    if (call === mine) end(reason(error));
  }
}

/** The one voice conversation. Nothing listens until `start`. */
export const conversation = {
  start,
  end: () => end(),
  mute(muted: boolean) {
    call?.sound.enableMic(!muted);
    change({ muted });
  },
  /** The server reads aloud the replies to messages that carry this. */
  id: () => call?.id,
  attach(next: Page) {
    page = next;
  },
  state: () => state,
  watch(watcher: () => void) {
    watchers.add(watcher);
    return () => watchers.delete(watcher);
  },
};
