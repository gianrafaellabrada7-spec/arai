/**
 * Finds hands in the camera picture. The picture is read here and goes nowhere else.
 *
 * MediaPipe tries to send usage statistics to Google. The connect-src rule in tauri.conf.json
 * blocks that, so don't widen it.
 */
import { HandLandmarker } from "@mediapipe/tasks-vision";
import loaderUrl from "@mediapipe/tasks-vision/wasm/vision_wasm_internal.js?url";
import binaryUrl from "@mediapipe/tasks-vision/wasm/vision_wasm_internal.wasm?url";
import { HandPointers, type Landmark, type Pointer } from "./gestures";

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
  const pointers = new HandPointers();
  const look = (now: number) => {
    if (!running) return;
    const { landmarks } = finder.detectForVideo(video, now);
    const aspect = video.videoWidth / video.videoHeight;
    onFrame({ pointers: pointers.update(landmarks, now, aspect), hands: landmarks });
    if (running) request = video.requestVideoFrameCallback(look);
  };
  if (running) request = video.requestVideoFrameCallback(look);
  return stop;
}

/** Draw the found hands over the small camera picture. */
export function drawHands(canvas: HTMLCanvasElement, hands: Landmark[][]): void {
  const context = canvas.getContext("2d");
  if (!context) return;
  const { width, height } = canvas;
  context.clearRect(0, 0, width, height);
  context.strokeStyle = getComputedStyle(canvas).getPropertyValue("--accent");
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
