/** The outlines behind the flat and the round shapes, as plain points. Knows nothing about drawing. */
import type { Drawn, Form, Shape } from "./types";

export type Corner = [number, number];

/** How many sides, points, teeth or steps a shape has unless told otherwise. The same as in Core. */
export const USUAL_SIDES: Partial<Record<Shape, number>> = {
  prism: 6, pyramid: 4, star: 5, gear: 12, diamond: 8, stairs: 5,
};

const TURN = 2 * Math.PI;

function arc(x: number, y: number, radius: number, from: number, to: number, steps: number): Corner[] {
  return Array.from({ length: steps + 1 }, (_, i) => {
    const angle = from + ((to - from) * i) / steps;
    return [x + Math.cos(angle) * radius, y + Math.sin(angle) * radius];
  });
}

/** An even polygon standing on a flat side. */
export function polygon(sides: number): Corner[] {
  return arc(0, 0, 1, -Math.PI / 2 + Math.PI / sides, -Math.PI / 2 + Math.PI / sides + TURN, sides).slice(0, -1);
}

function curved(start: Corner, curves: [Corner, Corner, Corner][], steps: number): Corner[] {
  const points: Corner[] = [];
  let from = start;
  for (const [a, b, to] of curves) {
    for (let i = 0; i < steps; i++) {
      const [t, u] = [i / steps, 1 - i / steps];
      const at = (k: 0 | 1) => u ** 3 * from[k] + 3 * u * u * t * a[k] + 3 * u * t * t * b[k] + t ** 3 * to[k];
      points.push([at(0), at(1)]);
    }
    from = to;
  }
  return points;
}

function gear(teeth: number): Corner[] {
  return Array.from({ length: teeth }, (_, tooth) =>
    // Each tooth is narrower at its tip than at its foot.
    ([[-0.3, 0.8], [-0.17, 1], [0.17, 1], [0.3, 0.8]] as Corner[]).map(([along, far]): Corner => {
      const angle = Math.PI / 2 + ((tooth + along) * TURN) / teeth;
      return [Math.cos(angle) * far, Math.sin(angle) * far];
    }),
  ).flat();
}

function stairs(steps: number): Corner[] {
  const climb = Array.from({ length: steps }, (_, i): Corner[] => [[steps - i, i], [steps - i, i + 1]]);
  return [[0, 0], ...climb.flat(), [0, steps]];
}

/** The outline of a flat shape in its own natural proportions, or null for one that isn't flat. */
function drawnFlat({ shape, sides, outline }: Form): Corner[] | null {
  const count = sides ?? USUAL_SIDES[shape] ?? 0;
  switch (shape) {
    case "box":
      return [[-1, -1], [1, -1], [1, 1], [-1, 1]];
    case "prism":
      return polygon(count);
    case "wedge":
      return [[0, 0], [1, 0], [0, 1]];
    case "star":
      return Array.from({ length: count * 2 }, (_, i) => {
        const angle = Math.PI / 2 + (i * Math.PI) / count;
        const far = i % 2 ? 0.42 : 1;
        return [Math.cos(angle) * far, Math.sin(angle) * far];
      });
    case "heart":
      return curved([0, -1], [
        [[0.5, -0.55], [1.1, -0.1], [1.1, 0.4]],
        [[1.1, 1.05], [0.25, 1.15], [0, 0.55]],
        [[-0.25, 1.15], [-1.1, 1.05], [-1.1, 0.4]],
        [[-1.1, -0.1], [-0.5, -0.55], [0, -1]],
      ], 14);
    case "arrow":
      return [[-1, -0.25], [0.2, -0.25], [0.2, -0.6], [1, 0], [0.2, 0.6], [0.2, 0.25], [-1, 0.25]];
    case "plus":
      return [
        [-1, -3], [1, -3], [1, -1], [3, -1], [3, 1], [1, 1], [1, 3], [-1, 3], [-1, 1], [-3, 1], [-3, -1], [-1, -1],
      ];
    case "moon": {
      // Two circles. The inner one starts and ends exactly on the outer one.
      const [open, away] = [0.9, 0.55];
      const tip: Corner = [Math.cos(open), Math.sin(open)];
      const radius = Math.hypot(tip[0] - away, tip[1]);
      const inner = Math.atan2(tip[1], tip[0] - away);
      return [
        ...arc(0, 0, 1, open, TURN - open, 32),
        ...arc(away, 0, radius, TURN - inner, inner, 24).slice(1, -1),
      ];
    }
    case "gear":
      return gear(count);
    case "arch":
      return [
        [-1, 0], [-0.6, 0], ...arc(0, 1, 0.6, Math.PI, 0, 20), [0.6, 0], [1, 0], ...arc(0, 1, 1, 0, Math.PI, 28),
      ];
    case "stairs":
      return stairs(count);
    case "bolt":
      return [[-0.1, 0], [0.62, 1.05], [0.18, 1.05], [0.5, 1.7], [-0.15, 1.7], [-0.5, 0.75], [-0.05, 0.75]];
    case "custom":
      return outline;
    default:
      return null;
  }
}

/** The right half of a round shape's silhouette, from bottom to top. */
function halfOf({ shape, outline }: Form): Corner[] | null {
  switch (shape) {
    case "cylinder":
      return [[0, 0], [1, 0], [1, 1], [0, 1]];
    case "cone":
      return [[0, 0], [1, 0], [0, 1]];
    case "tube":
      return [[0.7, 0], [1, 0], [1, 1], [0.7, 1]];
    case "dome":
      return [[0, 0], ...arc(0, 0, 1, 0, Math.PI / 2, 16)];
    case "sphere":
      return arc(0, 0, 1, -Math.PI / 2, Math.PI / 2, 24);
    case "capsule":
      return [...arc(0, 0, 1, -Math.PI / 2, 0, 12), ...arc(0, 2, 1, 0, Math.PI / 2, 12)];
    case "drop":
      return [...arc(0, 0, 1, -Math.PI / 2, Math.asin(1 / 2.1), 20), [0, 2.1]];
    case "custom":
      return outline;
    default:
      return null;
  }
}

export interface Outline {
  /** Corners as parts of the shape's own box, from -0.5 to 0.5. */
  corners: Corner[];
  drawn: Drawn;
  /** How much wider than high it naturally is. */
  aspect: number;
}

export function outlineOf(form: Form): Outline | null {
  const spin = form.shape === "custom" && form.drawn === "spin";
  const flat = spin ? null : drawnFlat(form);
  const points = flat ?? halfOf(form);
  if (!points) return null;
  const xs = points.map(([x]) => x);
  const ys = points.map(([, y]) => y);
  const [left, right] = flat ? [Math.min(...xs), Math.max(...xs)] : [-Math.max(...xs), Math.max(...xs)];
  const [low, high] = [Math.min(...ys), Math.max(...ys)];
  const corners = points.map(([x, y]): Corner => [
    (x - (left + right) / 2) / (right - left),
    (y - (low + high) / 2) / (high - low),
  ]);
  let drawn: Drawn = "front";
  if (!flat) drawn = "spin";
  else if (form.shape === "prism") drawn = "top";
  else if (form.shape === "custom") drawn = form.drawn;
  // A box is tapered and twisted upward. A hole goes through it from the front.
  else if (form.shape === "box" && !form.hole && (form.top !== 1 || form.twist)) drawn = "top";
  return { corners, drawn, aspect: (right - left) / (high - low) };
}

/** How far the middle is from the nearest side, or 0 when the middle is outside. */
export function roomInside(corners: Corner[], aspect: number): number {
  let inside = false;
  let nearest = Infinity;
  corners.forEach(([x1, y1], i) => {
    const [x2, y2] = corners[(i + 1) % corners.length]!;
    if (y1 > 0 !== y2 > 0 && (-y1 * (x2 - x1)) / (y2 - y1) + x1 > 0) inside = !inside;
    const [ax, ay, bx, by] = [x1 * aspect, y1, x2 * aspect, y2];
    const length = (bx - ax) ** 2 + (by - ay) ** 2;
    const along = length ? Math.min(1, Math.max(0, -(ax * (bx - ax) + ay * (by - ay)) / length)) : 0;
    nearest = Math.min(nearest, Math.hypot(ax + along * (bx - ax), ay + along * (by - ay)));
  });
  return inside ? nearest : 0;
}

/** Put a new corner in the middle of the side that starts at this corner. */
export function withCornerAfter(corners: Corner[], index: number): Corner[] {
  const [a, b] = [corners[index]!, corners[(index + 1) % corners.length]!];
  return corners.toSpliced(index + 1, 0, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]);
}
