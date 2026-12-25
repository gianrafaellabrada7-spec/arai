/** ARAI's central visual: an array of segments that moves differently in each state. */
import { useEffect, useRef } from "react";
import { wantsMotion } from "./Backdrop";
import { useLook } from "./look";
import type { Appearance, AssistantState } from "./types";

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
  return state !== "error" && detail ? detail : LABELS[state];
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

type Visual = Appearance["visual"];
type Pair = readonly [outer: string, inner: string];

/** The moving ring, in the shape the user chose. All of them are driven by `reach`. */
function drawRing(context: CanvasRenderingContext2D, visual: Visual, state: AssistantState, t: number, half: number, [outer, inner]: Pair): void {
  context.lineCap = context.lineJoin = "round";
  if (visual === "wave") {
    for (const [color, delay, width] of [[inner, 0.35, 0.016], [outer, 0, 0.026]] as const) {
      context.strokeStyle = color;
      context.lineWidth = half * width;
      context.beginPath();
      for (let i = 0; i < SEGMENTS * 2; i++) {
        const at = i / (SEGMENTS * 2);
        const angle = at * TAU - TAU / 4;
        const far = half * (0.62 + 0.3 * reach(state, at, t - delay));
        context.lineTo(Math.cos(angle) * far, Math.sin(angle) * far);
      }
      context.closePath();
      context.stroke();
    }
    return;
  }
  const count = visual === "dots" ? 40 : SEGMENTS;
  context.strokeStyle = context.fillStyle = outer;
  context.lineWidth = half * 0.022;
  for (let i = 0; i < count; i++) {
    const at = i / count;
    const length = reach(state, at, t);
    context.save();
    context.rotate(at * TAU - TAU / 4);
    context.globalAlpha = 0.35 + 0.65 * Math.min(1, length);
    context.beginPath();
    if (visual === "dots") {
      context.arc(half * (0.64 + 0.26 * length), 0, half * (0.012 + 0.03 * length), 0, TAU);
      context.fill();
    } else {
      context.moveTo(half * 0.62, 0);
      context.lineTo(half * (0.64 + 0.3 * length), 0);
      context.stroke();
    }
    context.restore();
  }
}

function draw(canvas: HTMLCanvasElement, visual: Visual, state: AssistantState, t: number, [outer, inner]: Pair): void {
  const context = canvas.getContext("2d");
  if (!context) return;
  const size = canvas.width;
  const half = size / 2;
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

  drawRing(context, visual, state, t, half, [outer, inner]);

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

export function Orb(props: {
  state: AssistantState;
  detail?: string;
  size: number;
  /** Instead of the shape the user chose. */
  visual?: Visual;
  /** For a sample that says nothing about what ARAI is doing. */
  decorative?: boolean;
}) {
  const { state, detail = "", size, decorative = false } = props;
  const { look, palette } = useLook();
  const canvas = useRef<HTMLCanvasElement>(null);
  const visual = props.visual ?? look.visual;
  const motion = wantsMotion(look.motion);
  const outer = palette.vars[state === "error" ? "--red" : "--accent"]!;
  const inner = palette.vars[state === "error" ? "--red" : "--second"]!;

  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    element.width = element.height = Math.round(size * look.text_size * window.devicePixelRatio);
    if (!motion) {
      draw(element, visual, state, 0.4, [outer, inner]);
      return;
    }
    let frame = 0;
    const step = (now: number) => {
      draw(element, visual, state, now / 1000, [outer, inner]);
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [state, size, visual, motion, outer, inner, look.text_size]);

  const label = decorative ? { "aria-hidden": true } : { role: "img", "aria-label": `ARAI: ${stateLabel(state, detail)}` };
  return <canvas ref={canvas} className="orb" style={{ width: `min(${size}px, 45cqh)` }} {...label} />;
}
