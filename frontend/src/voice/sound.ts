const SAYS_AT = 24000;
/** Enough to hide small delays between two pieces of sound. */
const HEAD_START = 0.05;

/**
 * The microphone and the speaker, in the shape Pipecat's transport asks for. Its own version
 * loads code from blobs, which the page's security policy blocks.
 */
export class Sound {
  // Made at the press of the button, or the browser would keep them silent.
  private hearing = new AudioContext();
  private speaking = new AudioContext({ sampleRate: SAYS_AT });
  private microphone: MediaStream | undefined;
  /** Both voices in one track, for the waveform. Nobody hears it. */
  private seen = this.hearing.createMediaStreamDestination();
  private playing = new Set<AudioBufferSourceNode>();
  private playedUntil = 0;
  private closed = false;
  private send: (sound: ArrayBuffer) => void = () => {};

  /** Asks for the microphone. `lost` is called if it is unplugged or no longer allowed. */
  async open(lost: () => void) {
    const microphone = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    this.microphone = microphone;
    // The answer can come after the owner has given up.
    if (this.closed) return this.release();
    microphone.getAudioTracks()[0]?.addEventListener("ended", lost);
    await this.hearing.audioWorklet.addModule(new URL("./microphone.js", import.meta.url));
    if (this.closed) return;
    const listener = new AudioWorkletNode(this.hearing, "microphone");
    listener.port.onmessage = ({ data }) => this.send(data);
    const heard = this.hearing.createMediaStreamSource(microphone);
    heard.connect(listener);
    heard.connect(this.seen);
    // It plays nothing, but only runs while connected.
    listener.connect(this.hearing.destination);
  }

  close() {
    if (this.closed) return;
    this.closed = true;
    this.release();
    this.interruptBotAudio();
    void this.hearing.close();
    void this.speaking.close();
  }

  private release() {
    for (const track of this.microphone?.getTracks() ?? []) track.stop();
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
