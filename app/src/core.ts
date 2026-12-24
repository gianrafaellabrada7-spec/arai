/** The private connection to ARAI Core. */
import type { CoreAddress } from "./shell";

type Listener = (data: any) => void;
type Waiting = { resolve: (value: any) => void; reject: (error: Error) => void };

const RETRY_MS = 1000;

export class CoreConnection {
  private socket: WebSocket | null = null;
  private waiting = new Map<number, Waiting>();
  private listeners = new Map<string, Set<Listener>>();
  private nextId = 1;
  /** Goes up on every open and close, so work left over from an earlier one stops itself. */
  private session = 0;

  constructor(private findCore: () => Promise<CoreAddress>) {}

  /** Connects, and keeps reconnecting until closed. Emits "ready" and "lost". */
  open(): void {
    void this.connect(++this.session);
  }

  private async connect(session: number): Promise<void> {
    let address: CoreAddress;
    try {
      address = await this.findCore();
    } catch (error) {
      if (session === this.session) this.emit("lost", { reason: String(error) });
      return;
    }
    if (session !== this.session) return;
    const socket = new WebSocket(`ws://127.0.0.1:${address.port}`);
    this.socket = socket;
    socket.binaryType = "arraybuffer";
    socket.onopen = () => socket.send(JSON.stringify({ token: address.token }));
    socket.onmessage = ({ data }) =>
      typeof data === "string" ? this.receive(JSON.parse(data)) : this.emit("audio", data);
    socket.onclose = () => {
      if (session !== this.session) return;
      this.socket = null;
      this.giveUpWaiting();
      this.emit("lost", { reason: "Reconnecting to ARAI Core..." });
      setTimeout(() => session === this.session && void this.connect(session), RETRY_MS);
    };
  }

  close(): void {
    this.session++;
    this.socket?.close();
    this.socket = null;
    this.giveUpWaiting();
  }

  private giveUpWaiting(): void {
    for (const { reject } of this.waiting.values()) reject(new Error("ARAI Core disconnected."));
    this.waiting.clear();
  }

  private receive(message: any): void {
    if ("event" in message) return this.emit(message.event, message.data);
    const waiting = this.waiting.get(message.id);
    this.waiting.delete(message.id);
    if ("error" in message) waiting?.reject(new Error(message.error));
    else waiting?.resolve(message.result);
  }

  private emit(event: string, data: any): void {
    this.listeners.get(event)?.forEach((run) => run(data));
  }

  on(event: string, run: Listener): () => void {
    const set = this.listeners.get(event) ?? new Set();
    this.listeners.set(event, set.add(run));
    return () => set.delete(run);
  }

  /** Offer this window's microphone and loudspeaker to ARAI Voice. */
  attachAudio(): void {
    this.socket?.send("attach-audio");
  }

  sendAudio(samples: ArrayBuffer): void {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(samples);
  }

  call<T = void>(method: string, params: Record<string, unknown> = {}): Promise<T> {
    return new Promise((resolve, reject) => {
      if (this.socket?.readyState !== WebSocket.OPEN) {
        reject(new Error("ARAI Core isn't connected."));
        return;
      }
      const id = this.nextId++;
      this.waiting.set(id, { resolve, reject });
      this.socket.send(JSON.stringify({ id, method, params }));
    });
  }
}
