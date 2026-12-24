/** ARAI's central visual: an array of segments that moves differently in each state. */
import { useEffect, useRef } from "react";
import type { AssistantState } from "./types";

const TAU = Math.PI * 2;
const SEGMENTS = 72;

const LABELS: Record<AssistantState, string> = {
  idle: "Ready",
  listening: "Listening",
  processing: "Thinking",
  replying: "Replying",
  executing: "Working",
  error: "Something needs attention",
};

export function stateLabel(state: AssistantState, detail: string): string {
  return (state === "executing" || state === "processing") && detail ? detail : LABELS[state];
}

/** How far a segment reaches out, from 0 to 1. `at` is its place on the ring, `t` is seconds. */
export function reach(state: AssistantState, at: number, t: number): number {
  switch (state) {
    case "idle":
      return 0.22 + 0.08 * Math.sin(t * 1.1 + at * TAU);
    case "listening":
      return 0.3 + 0.35 * Math.abs(Math.sin(at * TAU * 4 + t * 3) * Math.sin(t * 5 + at * 9));
    case "processing": {
      const behind = (((t * 0.55 - at) % 1) + 1) % 1;
      return 0.16 + 0.75 * Math.exp(-behind * 5);
    }
    case "replying":
      return 0.25 + 0.3 * (1 + Math.sin(at * TAU * 6 + t * 7) * Math.sin(at * TAU * 2 - t * 4));
    case "executing":
      return Math.floor(at * 6 - t * 0.8) % 2 === 0 ? 0.7 : 0.18;
    case "error":
      return at % 0.25 < 0.06 ? 0.05 : 0.2;
  }
}

function draw(canvas: HTMLCanvasElement, state: AssistantState, t: number): void {
  const context = canvas.getContext("2d");
  if (!context) return;
  const size = canvas.width;
  const half = size / 2;
  const [outer, inner] = state === "error" ? ["#ff7a7a", "#8f3b4a"] : ["#22d8f5", "#2f7dff"];
  context.clearRect(0, 0, size, size);
  context.save();
  context.translate(half, half);

  const pulse = 0.5 + 0.5 * Math.sin(t * (state === "idle" ? 1.1 : 3));
  const glow = context.createRadialGradient(0, 0, 0, 0, 0, half * 0.5);
  glow.addColorStop(0, `${outer}${state === "error" ? "55" : "aa"}`);
  glow.addColorStop(0.35, `${inner}44`);
  glow.addColorStop(1, `${inner}00`);
  context.fillStyle = glow;
  context.beginPath();
  context.arc(0, 0, half * (0.46 + 0.04 * pulse), 0, TAU);
  context.fill();

  context.lineCap = "round";
  for (let i = 0; i < SEGMENTS; i++) {
    const at = i / SEGMENTS;
    const length = reach(state, at, t);
    context.save();
    context.rotate(at * TAU - TAU / 4);
    context.strokeStyle = outer;
    context.globalAlpha = 0.35 + 0.65 * Math.min(1, length);
    context.lineWidth = size * 0.011;
    context.beginPath();
    context.moveTo(half * 0.62, 0);
    context.lineTo(half * (0.64 + 0.3 * length), 0);
    context.stroke();
    context.restore();
  }

  context.strokeStyle = inner;
  context.lineWidth = size * 0.014;
  const turn = t * (state === "idle" ? 0.15 : 0.7);
  for (const [start, span] of [[0, 0.3], [0.42, 0.16], [0.7, 0.2]] as const) {
    context.beginPath();
    context.arc(0, 0, half * 0.5, turn + start * TAU, turn + (start + span) * TAU);
    context.stroke();
  }
  context.restore();
}

export function Orb({ state, detail = "", size }: { state: AssistantState; detail?: string; size: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    element.width = element.height = Math.round(size * window.devicePixelRatio);
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      draw(element, state, 0.4);
      return;
    }
    let frame = 0;
    const step = (now: number) => {
      draw(element, state, now / 1000);
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [state, size]);

  return (
    <canvas
      ref={canvas}
      className="orb"
      style={{ width: size, height: size }}
      role="img"
      aria-label={`ARAI: ${stateLabel(state, detail)}`}
    />
  );
}
