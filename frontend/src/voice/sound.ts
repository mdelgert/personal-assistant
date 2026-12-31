import type { Tuning } from "../api-types";

const SAYS_AT = 24000;
/** Enough to hide small delays between two pieces of sound. */
const HEAD_START = 0.05;

/** How the browser cleans up what the microphone hears. The defaults are those of tuning.py. */
const cleanedUp = (how: Partial<Tuning>): MediaTrackConstraints => ({
  echoCancellation: how.echo_cancellation ?? true,
  noiseSuppression: how.noise_suppression ?? true,
  autoGainControl: how.auto_gain ?? true,
});

const release = (microphone?: MediaStream) => {
  for (const track of microphone?.getTracks() ?? []) track.stop();
};

/**
 * The microphone and the speaker, in the shape Pipecat's transport asks for. Its own version
 * loads code from blobs, which the page's security policy blocks.
 */
export class Sound {
  // Made at the press of the button, or the browser would keep them silent.
  private hearing = new AudioContext();
  private speaking = new AudioContext({ sampleRate: SAYS_AT });
  private microphone: MediaStream | undefined;
  /** What the browser was last asked for. */
  private wanted = "";
  private lost = () => {};
  private listener: AudioWorkletNode | undefined;
  private heard: MediaStreamAudioSourceNode | undefined;
  /** Both voices in one track, for the waveform. Nobody hears it. */
  private seen = this.hearing.createMediaStreamDestination();
  private playing = new Set<AudioBufferSourceNode>();
  private playedUntil = 0;
  closed = false;
  /** Gets a copy of the sound that is sent, in pieces of 16 kHz. */
  copy: ((sound: Int16Array) => void) | undefined;
  private send: (sound: ArrayBuffer) => void = () => {};

  /** Asks for the microphone. `lost` is called if it is unplugged or no longer allowed. */
  async open(how: Partial<Tuning>, lost: () => void) {
    this.lost = lost;
    await this.tune(how);
    if (this.closed) return;
    await this.hearing.audioWorklet.addModule(new URL("./microphone.js", import.meta.url));
    if (this.closed) return;
    this.listener = new AudioWorkletNode(this.hearing, "microphone");
    this.listener.port.onmessage = ({ data }) => {
      this.copy?.(new Int16Array(data.slice(0)));
      this.send(data);
    };
    // It plays nothing, but only runs while connected.
    this.listener.connect(this.hearing.destination);
    this.listen();
  }

  /** Opens the microphone again if it should clean up differently. Browsers can't change that later. */
  async tune(how: Partial<Tuning>) {
    const audio = cleanedUp(how);
    const before = this.wanted;
    const wanted = JSON.stringify(audio);
    if (wanted === before) return;
    this.wanted = wanted;
    let microphone: MediaStream;
    try {
      microphone = await navigator.mediaDevices.getUserMedia({ audio });
    } catch (error) {
      if (this.wanted === wanted) this.wanted = before;
      throw error;
    }
    // The answer can come after the owner has given up, or changed it again.
    if (this.closed || this.wanted !== wanted) return release(microphone);
    const old = this.microphone;
    this.microphone = microphone;
    for (const track of microphone.getTracks()) {
      if (old) track.enabled = old.getTracks().some((track) => track.enabled);
      track.addEventListener("ended", () => this.microphone === microphone && this.lost());
    }
    this.listen();
    release(old);
  }

  private listen() {
    if (!this.listener || !this.microphone) return;
    this.heard?.disconnect();
    this.heard = this.hearing.createMediaStreamSource(this.microphone);
    this.heard.connect(this.listener);
    this.heard.connect(this.seen);
  }

  close() {
    if (this.closed) return;
    this.closed = true;
    release(this.microphone);
    this.interruptBotAudio();
    void this.hearing.close();
    void this.speaking.close();
  }

  // Pipecat's transport calls these.

  setUserAudioCallback(send: (sound: ArrayBuffer) => void) {
    this.send = send;
  }

  bufferBotAudio(sound: Int16Array) {
    if (this.closed || !sound.length) return;
    const buffer = this.speaking.createBuffer(1, sound.length, SAYS_AT);
    buffer.getChannelData(0).set(Float32Array.from(sound, (sample) => sample / 32768));
    const now = this.speaking.currentTime;
    const start = this.playedUntil > now ? this.playedUntil : now + HEAD_START;
    this.play(buffer, this.speaking.destination, start);
    this.play(buffer, this.seen, this.hearing.currentTime + start - now);
    this.playedUntil = start + buffer.duration;
  }

  private play(buffer: AudioBuffer, to: AudioNode, start: number) {
    const source = to.context.createBufferSource();
    source.buffer = buffer;
    source.connect(to);
    source.onended = () => this.playing.delete(source);
    source.start(start);
    this.playing.add(source);
  }

  interruptBotAudio() {
    for (const source of this.playing) source.stop();
    this.playing.clear();
    this.playedUntil = 0;
  }

  enableMic(on: boolean) {
    for (const track of this.microphone?.getTracks() ?? []) track.enabled = on;
  }

  /** Whether the browser really left the sound alone, as far as it says. */
  get isRaw() {
    const now = this.microphone?.getAudioTracks()[0]?.getSettings();
    return !now?.noiseSuppression && !now?.echoCancellation && !now?.autoGainControl;
  }

  get isMicEnabled() {
    return this.microphone?.getTracks().some((track) => track.enabled) ?? false;
  }

  get mediaSupport() {
    return { mic: true, cam: false, screenShare: false };
  }

  tracks() {
    return { local: { audio: this.seen.stream.getAudioTracks()[0] } };
  }

  // `open` and `close` do this work.
  setClientOptions() {}
  async initialize() {}
  async connect() {}
  async disconnect() {}
  enableCam() {}
}
