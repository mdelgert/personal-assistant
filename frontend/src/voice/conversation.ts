import type { PipecatClient } from "@pipecat-ai/client-js";
import { ApiError, read } from "../api";
import { tuning } from "../preferences";
import { Sound } from "./sound";

export type VoiceState = {
  status: "off" | "connecting" | "listening" | "speaking";
  muted: boolean;
  /** When it first listened. A lost connection doesn't start the time again. */
  since?: number;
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

const CONNECT_AGAIN_AFTER = [500, 1000, 2000, 4000, 8000];
const wait = (milliseconds: number) => new Promise((resolve) => setTimeout(resolve, milliseconds));

/** Answers why it didn't work, or nothing once it listens or was given up. */
function connect(muted: boolean): Promise<string | undefined> {
  const mine: Call = { id: crypto.randomUUID(), sound: new Sound() };
  call = mine;
  const { since } = state;
  state = OFF;
  change({ status: "connecting", muted, since });
  /** Passes news on only while this is still the open conversation. */
  const current =
    <T extends unknown[]>(then: (...news: T) => void) =>
    (...news: T) => {
      if (call === mine) then(...news);
    };
  return new Promise((answer) => {
    let ready = false;
    let gone = false;
    /** It is told more than once: letting go of a lost connection counts as losing it. */
    const lost = () => {
      if (gone) return;
      gone = true;
      if (call !== mine) return answer(undefined);
      if (ready) void connectAgain(mine);
      else answer("The voice conversation could not start.");
    };
    const open = async () => {
      const [pipecat, { WebSocketTransport }] = await Promise.all([
        import("@pipecat-ai/client-js"),
        import("@pipecat-ai/websocket-transport"),
        mine.sound.open(
          tuning(),
          current(() => end("The microphone was disconnected.")),
        ),
      ]);
      if (call !== mine) return answer(undefined);
      mine.sound.enableMic(!state.muted);
      pipecat.setAboutClient({ library: "personal-assistant" });
      mine.client = new pipecat.PipecatClient({
        transport: new WebSocketTransport({ mediaManager: mine.sound }),
        callbacks: {
          onBotReady: current(() => {
            ready = true;
            change({ status: "listening", since: state.since ?? Date.now() });
            answer(undefined);
          }),
          onBotStartedSpeaking: current(() => change({ status: "speaking" })),
          onBotStoppedSpeaking: current(() => change({ status: "listening" })),
          onServerMessage: current((message: VoiceMessage) => {
            handled = handled.then(() => page(message)).catch(() => {});
          }),
          onError: lost,
          onDisconnected: lost,
        },
      });
      const address = new URL(`/api/voice?id=${mine.id}`, location.href);
      for (const [name, value] of Object.entries(tuning()))
        address.searchParams.set(name, String(value));
      address.protocol = address.protocol.replace("http", "ws");
      await mine.client.connect({ wsUrl: address.href });
    };
    open().catch((error) => answer(call === mine ? reason(error) : undefined));
  });
}

async function start() {
  if (call) return;
  if (!navigator.mediaDevices) {
    state = OFF;
    return change({ problem: "This browser can't use a microphone here." });
  }
  const problem = await connect(false);
  if (problem) end(problem);
}

/** After the connection was lost, unless the server ended the conversation itself. */
async function connectAgain(lost: Call) {
  const { muted } = state;
  lost.sound.close();
  lost.client?.disconnect().catch(() => {});
  change({ status: "connecting" });
  const over = await read<boolean>(`voice/ended/${lost.id}`).catch(
    (error) => error instanceof ApiError && error.status === 401,
  );
  if (call === lost && over) return end("The voice conversation ended.");
  let last = lost;
  for (const delay of CONNECT_AGAIN_AFTER) {
    await wait(delay);
    // The owner ended it meanwhile.
    if (call !== last) return;
    const problem = await connect(state.muted || muted);
    if (!problem || !call) return;
    last = call;
    last.sound.close();
    last.client?.disconnect().catch(() => {});
  }
  if (call === last) end("The connection was lost. Start the voice conversation again.");
}

/** The one voice conversation. Nothing listens until `start`. */
export const conversation = {
  start,
  end: () => end(),
  mute(muted: boolean) {
    call?.sound.enableMic(!muted);
    change({ muted });
  },
  /** Silences the reply being read. It stays whole, and the conversation goes on. */
  hush() {
    call?.sound.interruptBotAudio();
    call?.client?.sendClientMessage("hush");
  },
  /** The owner saved something in Settings. */
  tune() {
    if (state.status !== "listening" && state.status !== "speaking") return;
    call?.client?.sendClientMessage("tuning", tuning());
    // If the browser refuses, the microphone goes on as before.
    call?.sound.tune(tuning()).catch(() => {});
  },
  /** The server reads aloud the replies to messages that carry this. */
  id: () => call?.id,
  client: () => call?.client,
  attach(next: Page) {
    page = next;
  },
  state: () => state,
  watch(watcher: () => void) {
    watchers.add(watcher);
    return () => watchers.delete(watcher);
  },
};
