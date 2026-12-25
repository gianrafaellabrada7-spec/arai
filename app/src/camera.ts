/**
 * The camera. Only the dashboard window opens it, once, and shares the picture with whatever
 * needs it. It closes when the last use ends, and "Turn off" ends every use at once.
 */
import type { CoreConnection } from "./core";
import { onShellEvent } from "./shell";

export interface BorrowedCamera {
  stream: MediaStream;
  release: () => void;
}

interface Use {
  /** Shown beside the camera indicator. */
  purpose: string;
  /** The camera closed under it. An empty problem means the user turned it off. */
  onEnded: (problem: string) => void;
  /** A photo may be taken while the dashboard is hidden. Anything longer ends with it. */
  photo: boolean;
}

const WIDTH = 1280;
const HEIGHT = 720;
/** Cameras start dark, and need a moment to adjust. */
const ADJUST_MS = 900;
const TURNED_OFF = "The camera was turned off.";

function explain(error: unknown): string {
  switch ((error as DOMException).name) {
    case "NotAllowedError":
      return "Windows is blocking the camera. Open Windows Settings, Privacy & security, Camera, and let desktop apps use it.";
    case "NotFoundError":
      return "I can't find a camera on this PC.";
    case "NotReadableError":
      return "Another app is using the camera.";
    default:
      return `The camera didn't start: ${(error as Error).message}`;
  }
}

class Camera {
  private uses = new Set<Use>();
  private stream: MediaStream | null = null;
  private opening: Promise<MediaStream> | null = null;
  /** Goes up on every close, so a slow start can tell it is unwanted. */
  private session = 0;
  private timesEnded = 0;

  constructor(
    private core: CoreConnection,
    private cameraId: () => string,
  ) {}

  async borrow(use: Use): Promise<BorrowedCamera> {
    const timesEnded = this.timesEnded;
    await this.core.call("camera.ask");
    if (timesEnded !== this.timesEnded) throw new Error(TURNED_OFF);
    this.uses.add(use);
    try {
      const stream = await (this.opening ??= this.open());
      if (!this.uses.has(use)) throw new Error(TURNED_OFF);
      this.report();
      return { stream, release: () => this.release(use) };
    } catch (error) {
      this.release(use);
      throw error;
    }
  }

  private async open(): Promise<MediaStream> {
    const session = this.session;
    const id = this.cameraId();
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: {
          deviceId: id ? { ideal: id } : undefined,
          width: { ideal: WIDTH },
          height: { ideal: HEIGHT },
          frameRate: { ideal: 30 },
        },
      });
    } catch (error) {
      if (session === this.session) this.opening = null;
      throw new Error(explain(error));
    }
    if (session !== this.session) {
      stopTracks(stream);
      throw new Error(TURNED_OFF);
    }
    this.stream = stream;
    stream.getVideoTracks()[0]!.onended = () => this.end("The camera was disconnected.");
    return stream;
  }

  private release(use: Use): void {
    if (!this.uses.delete(use)) return;
    if (this.uses.size === 0) this.close();
    this.report();
  }

  private close(): void {
    this.session++;
    if (this.stream) stopTracks(this.stream);
    this.stream = null;
    this.opening = null;
  }

  /** Take the camera away from every use, or only from the ones that match. */
  end(problem: string, matches: (use: Use) => boolean = () => true): void {
    this.timesEnded++;
    const wasOpen = this.stream !== null;
    const ended = [...this.uses].filter(matches);
    ended.forEach((use) => this.uses.delete(use));
    if (this.uses.size === 0) this.close();
    this.report();
    if (wasOpen) ended.forEach((use) => use.onEnded(problem));
  }

  /** Tell ARAI Core what the camera is really doing. */
  report(): void {
    const uses = this.stream ? [...this.uses].map((use) => use.purpose) : [];
    this.core.call("camera.changed", { uses }).catch(() => {});
  }
}

function stopTracks(stream: MediaStream): void {
  for (const track of stream.getTracks()) {
    track.onended = null;
    track.stop();
  }
}

async function photograph(stream: MediaStream): Promise<string> {
  const camera = new ImageCapture(stream.getVideoTracks()[0]!);
  (await camera.grabFrame()).close();
  await new Promise((resolve) => setTimeout(resolve, ADJUST_MS));
  const frame = await camera.grabFrame();
  const scale = Math.min(1, WIDTH / Math.max(frame.width, frame.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(frame.width * scale);
  canvas.height = Math.round(frame.height * scale);
  canvas.getContext("2d")!.drawImage(frame, 0, 0, canvas.width, canvas.height);
  frame.close();
  return canvas.toDataURL("image/jpeg", 0.88).split(",")[1]!;
}

let camera: Camera | null = null;

/**
 * Use the camera until you release it. Fails with a readable reason if it is off in Settings,
 * blocked or missing. `onEnded` runs if the camera is taken away: with an empty text when the
 * user turned it off or hid the window, and with the reason otherwise.
 */
export function borrowCamera(purpose: string, onEnded: (problem: string) => void): Promise<BorrowedCamera> {
  if (!camera) return Promise.reject(new Error("Only ARAI's main window can use the camera."));
  return camera.borrow({ purpose, onEnded, photo: false });
}

/** Connect this window's camera to ARAI Core. Returns how to disconnect it. */
export function runCamera(core: CoreConnection, cameraId: () => string): () => void {
  const mine = new Camera(core, cameraId);
  camera = mine;

  const look = async (id: string) => {
    let answer: { image: string } | { problem: string };
    try {
      const { stream, release } = await mine.borrow({ purpose: "Taking a photo", onEnded: () => {}, photo: true });
      try {
        answer = { image: await photograph(stream) };
      } finally {
        release();
      }
    } catch (error) {
      answer = { problem: (error as Error).message };
    }
    await core.call("camera.photo", { id, ...answer });
  };

  const stops = [
    core.on("ready", () => mine.report()),
    core.on("lost", () => mine.end("ARAI Core stopped.")),
    core.on("camera.off", () => mine.end("")),
    core.on("camera.look", ({ id }) => void look(id).catch(() => {})),
    onShellEvent("dashboard-hidden", () => mine.end("", (use) => !use.photo)),
  ];
  return () => {
    stops.forEach((stop) => stop());
    mine.end("");
    if (camera === mine) camera = null;
  };
}
