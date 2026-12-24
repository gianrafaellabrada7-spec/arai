/**
 * The microphone and ARAI's voice. Only the dashboard window runs this.
 *
 * Both go through the same web view on purpose: it knows what it is playing, so it can take
 * ARAI's own voice out of what the microphone hears.
 */
import type { CoreConnection } from "./core";
import type { VoiceStatus } from "./types";

const RATE_IN = 16_000;
const RATE_OUT = 24_000;

function explain(error: unknown): string {
  switch ((error as DOMException).name) {
    case "NotAllowedError":
      return "Windows is blocking the microphone. Open Windows Settings, Privacy & security, Microphone, and let desktop apps use it.";
    case "NotFoundError":
      return "I can't find a microphone on this PC.";
    case "NotReadableError":
      return "Another app is holding the microphone.";
    default:
      return `The microphone didn't start: ${(error as Error).message}`;
  }
}

class Microphone {
  private stream: MediaStream | null = null;
  private context: AudioContext | null = null;
  /** Goes up on every open and close, so a slow start can tell it is no longer wanted. */
  private session = 0;
  private wanted = false;

  constructor(
    private onSound: (samples: ArrayBuffer) => void,
    private onChange: (open: boolean) => void,
    private onProblem: (text: string) => void,
  ) {}

  async open(deviceId: string): Promise<void> {
    if (this.wanted) return;
    this.wanted = true;
    const session = ++this.session;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          deviceId: deviceId ? { ideal: deviceId } : undefined,
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      if (session !== this.session) return stopTracks(stream);
      this.stream = stream;
      const context = new AudioContext({ sampleRate: RATE_IN });
      this.context = context;
      await context.audioWorklet.addModule("/microphone-worklet.js");
      if (session !== this.session) return;
      const worklet = new AudioWorkletNode(context, "microphone", { numberOfOutputs: 0 });
      worklet.port.onmessage = ({ data }) => session === this.session && this.onSound(data);
      context.createMediaStreamSource(stream).connect(worklet);
      stream.getAudioTracks()[0]!.onended = () => {
        if (session !== this.session) return;
        this.close();
        this.onProblem("The microphone was disconnected.");
      };
      this.onChange(true);
    } catch (error) {
      if (session !== this.session) return;
      this.close();
      this.onProblem(explain(error));
    }
  }

  close(): void {
    this.session++;
    this.wanted = false;
    if (this.stream) stopTracks(this.stream);
    this.stream = null;
    void this.context?.close();
    this.context = null;
    this.onChange(false);
  }

  get isWanted(): boolean {
    return this.wanted;
  }
}

function stopTracks(stream: MediaStream): void {
  for (const track of stream.getTracks()) track.stop();
}

class Loudspeaker {
  private context: AudioContext | null = null;
  private playing = new Set<AudioBufferSourceNode>();
  private playedUntil = 0;
  private speech = 0;
  private complete = false;

  constructor(private onPlayed: (speech: number) => void) {}

  /** The first four bytes say which speech this sound belongs to. */
  play(data: ArrayBuffer): void {
    const speech = new DataView(data).getUint32(0, true);
    if (speech !== this.speech) {
      this.stop();
      this.speech = speech;
      this.complete = false;
    }
    const samples = Float32Array.from(new Int16Array(data.slice(4)), (value) => value / 32768);
    if (samples.length === 0) return;
    const context = (this.context ??= new AudioContext());
    const buffer = context.createBuffer(1, samples.length, RATE_OUT);
    buffer.copyToChannel(samples, 0);
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(context.destination);
    const start = Math.max(this.playedUntil, context.currentTime + 0.05);
    source.start(start);
    this.playedUntil = start + buffer.duration;
    this.playing.add(source);
    source.onended = () => {
      this.playing.delete(source);
      this.checkPlayed();
    };
  }

  /** No more sound is coming for this speech. */
  end(speech: number): void {
    if (speech !== this.speech) return;
    this.complete = true;
    this.checkPlayed();
  }

  private checkPlayed(): void {
    if (!this.complete || this.playing.size > 0) return;
    this.complete = false;
    this.onPlayed(this.speech);
  }

  stop(): void {
    for (const source of this.playing) {
      source.onended = null;
      source.stop();
    }
    this.playing.clear();
    this.playedUntil = 0;
    this.complete = false;
  }
}

/** Connect this window's sound to ARAI Voice. Returns how to disconnect it. */
export function runAudio(
  core: CoreConnection,
  microphoneId: () => string,
  tell: (work: Promise<unknown>) => void,
): () => void {
  let openedWith = "";
  const microphone = new Microphone(
    (samples) => core.sendAudio(samples),
    (open) => tell(core.call("voice.mic_open", { open })),
    (problem) => tell(core.call("voice.mic_failed", { problem })),
  );
  const loudspeaker = new Loudspeaker((id) => tell(core.call("voice.played", { id })));

  const follow = (voice: VoiceStatus) => {
    const id = microphoneId();
    if (microphone.isWanted && (!voice.mic_wanted || id !== openedWith)) microphone.close();
    if (voice.mic_wanted && !microphone.isWanted) {
      openedWith = id;
      void microphone.open(id);
    }
  };

  const silence = () => {
    loudspeaker.stop();
    if (microphone.isWanted) microphone.close();
  };
  const stops = [
    core.on("ready", () => core.attachAudio()),
    core.on("lost", silence),
    core.on("voice.changed", follow),
    core.on("audio", (data: ArrayBuffer) => loudspeaker.play(data)),
    core.on("voice.speech_end", ({ id }) => loudspeaker.end(id)),
    core.on("voice.hush", () => loudspeaker.stop()),
  ];
  return () => {
    stops.forEach((stop) => stop());
    silence();
  };
}
