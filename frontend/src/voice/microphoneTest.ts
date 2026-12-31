import type { PipecatClient } from "@pipecat-ai/client-js";
import type { Tuning } from "../api-types";
import { dial, whyNot } from "./dial";
import { Sound } from "./sound";

/** What the server says about the sound. See Meter in voice.py. */
type Message =
  | { type: "level"; level: number; limit: number }
  | { type: "speech"; on: boolean }
  | { type: "heard"; text: string };

type Clip = Int16Array[];

export type TestState = {
  status: "off" | "connecting" | "on";
  /** Both from 0 to 1. Only sound above the limit can count as speech. */
  level: number;
  limit: number;
  speech: boolean;
  /** Newest first. Empty for a sound that counted as speech but held no words. */
  heard: { id: number; text: string }[];
  recording: boolean;
  clips?: { raw: Clip; filtered: Clip; isRaw: boolean };
  playing: boolean;
  problem?: string;
};

export const OFF: TestState = {
  status: "off",
  level: 0,
  limit: 0,
  speech: false,
  heard: [],
  recording: false,
  playing: false,
};

const RATE = 16000;
export const LONGEST_CLIP = 10;
const RAW = { noise_suppression: false, echo_cancellation: false, auto_gain: false };

/** One test of the microphone. Its clips stay in the page, and are gone with it. */
export class MicrophoneTest {
  private state: TestState = { ...OFF, status: "connecting" };
  private sound = new Sound();
  private client: PipecatClient | undefined;
  private raw: Sound | undefined;
  private player: AudioContext | undefined;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private over = false;

  constructor(
    private how: Tuning,
    private show: (state: TestState) => void,
  ) {
    show(this.state);
    const lost = () => this.stop("The test ended. Start it again.");
    dial({
      path: "voice/test",
      id: crypto.randomUUID(),
      how,
      sound: this.sound,
      unplugged: () => this.stop("The microphone was disconnected."),
      made: (client) => {
        this.client = client;
      },
      callbacks: {
        onBotReady: () => {
          this.change({ status: "on" });
          // It may have been changed while connecting.
          this.tune(this.how);
        },
        onServerMessage: (message: Message) => this.told(message),
        onError: lost,
        onDisconnected: lost,
      },
    }).catch((error) => this.stop(whyNot(error, "The microphone test could not start.")));
  }

  private change(next: Partial<TestState>) {
    if (this.over) return;
    this.state = { ...this.state, ...next };
    this.show(this.state);
  }

  private told(message: Message) {
    if (message.type === "level") this.change({ level: message.level, limit: message.limit });
    else if (message.type === "speech") this.change({ speech: message.on });
    else if (message.type === "heard") {
      const { heard } = this.state;
      const id = (heard[0]?.id ?? 0) + 1;
      this.change({ heard: [{ id, text: message.text }, ...heard].slice(0, 20) });
    }
  }

  /** Counts at once, saved or not. */
  tune(how: Tuning) {
    this.how = how;
    if (this.state.status !== "on") return;
    this.client?.sendClientMessage("tuning", how);
    this.sound
      .tune(how)
      .catch((error) =>
        this.change({ problem: whyNot(error, "The microphone test could not start.") }),
      );
  }

  /** Records the same moment twice: as it comes in, and as the browser cleans it up. */
  async record() {
    const raw = new Sound();
    this.raw = raw;
    this.change({ recording: true, clips: undefined, problem: undefined });
    const clips = { raw: [] as Clip, filtered: [] as Clip };
    try {
      await raw.open(RAW, () => {});
    } catch (error) {
      raw.close();
      return this.change({
        recording: false,
        problem: whyNot(error, "The microphone test could not start."),
      });
    }
    if (raw.closed) return;
    const isRaw = raw.isRaw;
    raw.copy = (piece) => clips.raw.push(piece);
    this.sound.copy = (piece) => clips.filtered.push(piece);
    this.timer = setTimeout(() => this.finish(), LONGEST_CLIP * 1000);
    this.finish = () => {
      clearTimeout(this.timer);
      raw.close();
      this.sound.copy = undefined;
      this.change({ recording: false, clips: { ...clips, isRaw } });
    };
  }

  /** Ends the recording. Before it really began, there is nothing to keep. */
  finish = () => {
    this.raw?.close();
    this.change({ recording: false });
  };

  async play(clip: Clip) {
    const length = clip.reduce((sum, piece) => sum + piece.length, 0);
    if (!length) return this.change({ problem: "Nothing was recorded." });
    const player = new AudioContext();
    this.player = player;
    const buffer = player.createBuffer(1, length, RATE);
    let at = 0;
    for (const piece of clip) {
      buffer.copyToChannel(
        Float32Array.from(piece, (sample) => sample / 32768),
        0,
        at,
      );
      at += piece.length;
    }
    const source = player.createBufferSource();
    source.buffer = buffer;
    source.connect(player.destination);
    // The test shouldn't listen to its own recording.
    this.sound.enableMic(false);
    this.change({ playing: true, problem: undefined });
    source.onended = () => {
      void player.close();
      if (!this.over) this.sound.enableMic(true);
      this.change({ playing: false });
    };
    source.start();
  }

  stop(problem?: string) {
    if (this.over) return;
    clearTimeout(this.timer);
    this.state = { ...OFF, heard: this.state.heard, problem };
    this.show(this.state);
    this.over = true;
    this.raw?.close();
    this.sound.close();
    if (this.player?.state !== "closed") void this.player?.close();
    this.client?.disconnect().catch(() => {});
  }
}
