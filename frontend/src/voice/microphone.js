// Runs on the browser's sound thread, so it is a file of its own. It turns what the microphone
// hears into 16 kHz, 16-bit sound, in pieces of 20 ms.
const STEP = sampleRate / 16000;
const PIECE = 320;

class Microphone extends AudioWorkletProcessor {
  piece = new Int16Array(PIECE);
  written = 0;
  sum = 0;
  width = 0;

  process([[sound]]) {
    // Each new sample is the average of the time it covers, which can end part-way through an
    // old one.
    for (const sample of sound ?? []) {
      let left = 1;
      while (left >= STEP - this.width) {
        const part = STEP - this.width;
        this.write((this.sum + sample * part) / STEP);
        left -= part;
        this.sum = 0;
        this.width = 0;
      }
      this.sum += sample * left;
      this.width += left;
    }
    return true;
  }

  write(sample) {
    this.piece[this.written++] = Math.max(-1, Math.min(1, sample)) * 32767;
    if (this.written < PIECE) return;
    this.port.postMessage(this.piece.buffer, [this.piece.buffer]);
    this.piece = new Int16Array(PIECE);
    this.written = 0;
  }
}

registerProcessor("microphone", Microphone);
