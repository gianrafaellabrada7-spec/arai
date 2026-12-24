// Runs on the audio thread: gathers 80 ms of 16 kHz sound at a time as 16-bit samples.
const SIZE = 1280;

registerProcessor(
  "microphone",
  class extends AudioWorkletProcessor {
    samples = new Int16Array(SIZE);
    filled = 0;

    process([input]) {
      const channel = input[0];
      if (!channel) return true;
      for (const value of channel) {
        this.samples[this.filled++] = Math.max(-1, Math.min(1, value)) * 32767;
        if (this.filled === SIZE) {
          this.port.postMessage(this.samples.buffer, [this.samples.buffer]);
          this.samples = new Int16Array(SIZE);
          this.filled = 0;
        }
      }
      return true;
    }
  },
);
