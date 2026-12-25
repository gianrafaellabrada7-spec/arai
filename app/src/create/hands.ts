/**
 * Finds hands in the camera picture. The picture is read here and goes nowhere else.
 *
 * MediaPipe tries to send usage statistics to Google. The connect-src rule in tauri.conf.json
 * blocks that, so don't widen it.
 */
import { HandLandmarker } from "@mediapipe/tasks-vision";
import loaderUrl from "@mediapipe/tasks-vision/wasm/vision_wasm_internal.js?url";
import binaryUrl from "@mediapipe/tasks-vision/wasm/vision_wasm_internal.wasm?url";
import { type HandFeel, HandPointers, type Landmark, type Pointer } from "./gestures";

/**
 * In dim light a camera picture is full of grain, and the model then finds no hands at all, even
 * still ones. A smaller, slightly blurred copy hides the grain and loses nothing the model needs:
 * see docs/decisions/0006-create-space.md for the measurements.
 */
const CLEAN_WIDTH = 640;
const CLEAN_BLUR = "blur(1.5px)";

const MODEL = "/hands/hand_landmarker.task";

async function load(delegate: "GPU" | "CPU"): Promise<HandLandmarker> {
  return HandLandmarker.createFromOptions(
    { wasmLoaderPath: loaderUrl, wasmBinaryPath: binaryUrl },
    { baseOptions: { modelAssetPath: MODEL, delegate }, runningMode: "VIDEO", numHands: 2 },
  );
}

export interface HandFrame {
  pointers: Pointer[];
  hands: Landmark[][];
}

/** Watch a camera stream until the returned function is called. */
export async function watchHands(
  video: HTMLVideoElement,
  stream: MediaStream,
  onFrame: (frame: HandFrame) => void,
  stillWanted: () => boolean,
  feel: () => HandFeel,
): Promise<() => void> {
  const finder = await load("GPU").catch(() => load("CPU"));
  if (!stillWanted()) {
    finder.close();
    return () => {};
  }
  let running = true;
  let request = 0;
  const stop = () => {
    if (!running) return;
    running = false;
    video.cancelVideoFrameCallback(request);
    video.srcObject = null;
    finder.close();
  };
  try {
    video.srcObject = stream;
    await video.play();
  } catch (error) {
    stop();
    throw error;
  }
  const pointers = new HandPointers(feel);
  const clean = document.createElement("canvas");
  const pen = clean.getContext("2d")!;
  const look = (now: number) => {
    if (!running) return;
    const aspect = video.videoWidth / video.videoHeight;
    const height = Math.round(CLEAN_WIDTH / aspect);
    if (clean.height !== height || clean.width !== CLEAN_WIDTH) {
      clean.width = CLEAN_WIDTH;
      clean.height = height;
      pen.imageSmoothingQuality = "high";
      pen.filter = CLEAN_BLUR;
    }
    pen.drawImage(video, 0, 0, CLEAN_WIDTH, height);
    const { landmarks } = finder.detectForVideo(clean, now);
    onFrame({ pointers: pointers.update(landmarks, now, aspect), hands: landmarks });
    if (running) request = video.requestVideoFrameCallback(look);
  };
  if (running) request = video.requestVideoFrameCallback(look);
  return stop;
}

/** Draw the found hands over the small camera picture. */
export function drawHands(canvas: HTMLCanvasElement, hands: Landmark[][], color: string): void {
  const context = canvas.getContext("2d");
  if (!context) return;
  const { width, height } = canvas;
  context.clearRect(0, 0, width, height);
  context.strokeStyle = color;
  context.lineWidth = 2;
  context.beginPath();
  for (const points of hands) {
    for (const { start, end } of HandLandmarker.HAND_CONNECTIONS) {
      context.moveTo(points[start]!.x * width, points[start]!.y * height);
      context.lineTo(points[end]!.x * width, points[end]!.y * height);
    }
  }
  context.stroke();
}

/** Draw whole hands over the space, each at its pointer. `hands[i]` belongs to `pointers[i]`. */
export function drawBigHands(
  canvas: HTMLCanvasElement,
  pointers: Pointer[],
  hands: Landmark[][],
  colorOf: (pointer: Pointer) => string,
  size: number,
  pictureAspect: number,
): void {
  const [width, height] = [canvas.clientWidth, canvas.clientHeight];
  if (canvas.width !== width || canvas.height !== height) [canvas.width, canvas.height] = [width, height];
  const context = canvas.getContext("2d");
  if (!context) return;
  context.clearRect(0, 0, width, height);
  context.lineCap = "round";
  hands.forEach((points, i) => {
    const pointer = pointers[i];
    if (!pointer) return;
    const [thumb, index] = [points[4]!, points[8]!];
    const middle = { x: (thumb.x + index.x) / 2, y: (thumb.y + index.y) / 2 };
    const scale = height * 0.6 * size;
    const place = ({ x, y }: Landmark): [number, number] => [
      pointer.x * width - (x - middle.x) * scale * pictureAspect,
      pointer.y * height + (y - middle.y) * scale,
    ];
    context.strokeStyle = context.fillStyle = colorOf(pointer);
    context.lineWidth = 2 + 1.5 * size;
    context.globalAlpha = pointer.pinching ? 0.95 : 0.6;
    context.beginPath();
    for (const { start, end } of HandLandmarker.HAND_CONNECTIONS) {
      context.moveTo(...place(points[start]!));
      context.lineTo(...place(points[end]!));
    }
    context.stroke();
    for (const point of points) {
      context.beginPath();
      context.arc(...place(point), 2 + 2 * size, 0, Math.PI * 2);
      context.fill();
    }
  });
}
