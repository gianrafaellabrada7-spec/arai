/**
 * What pinching hands do to the space.
 *
 *   One hand on an object      moves it
 *   Two hands, one on it       stretches it: sideways, upward, or all over when diagonal
 *   One hand on a corner       pulls it, while corners are being edited
 *   One hand on empty space    turns the view
 *   Two hands on empty space   zooms
 */
import type { Pointer } from "./gestures";
import { clampSize, type Placement, type Point, type Vec3 } from "./types";

export interface Stage {
  pick(at: Point): number | null;
  placement(id: number): Placement | null;
  /** How far an object at `position` moves when a hand goes from one point to another. */
  shift(position: Vec3, from: Point, to: Point): Vec3;
  /** Which of the object's own sides runs most nearly along this direction on screen. */
  sideAlong(id: number, direction: Point): 0 | 1 | 2;
  preview(id: number, placement: Placement): void;
  /** Take hold of a corner near here, if corners are being edited. */
  takeCorner(at: Point): boolean;
  pullCorner(to: Point): void;
  dropCorner(): void;
  /** Width divided by height, so distances on screen come out even. */
  aspect(): number;
  turnView(across: number, down: number): void;
  zoomView(factor: number): void;
}

type Mode =
  | { kind: "idle" }
  | { kind: "move"; id: number; hand: number; from: Point; start: Placement }
  | { kind: "stretch"; id: number; hands: [number, number]; gap: number; side: 0 | 1 | 2 | null; start: Placement }
  | { kind: "corner"; hand: number }
  | { kind: "turn"; hand: number; last: Point }
  | { kind: "zoom"; hands: [number, number]; gap: number };

export type Doing = "idle" | "corner" | "move" | "stretch" | "turn" | "zoom";

const SMALLEST_GAP = 0.05;
/** Between these angles from level, two hands stretch every side at once. */
const DIAGONAL = [30, 60] as const;

export class Manipulator {
  private mode: Mode = { kind: "idle" };
  private pinching = new Set<number>();
  /** Where the held object was when it was first taken. */
  private original: Placement | null = null;

  constructor(
    private stage: Stage,
    private onHold: (id: number) => void,
    private onRelease: (id: number, before: Placement, after: Placement) => void,
    private step: () => number = () => 0,
  ) {}

  get doing(): Doing {
    return this.mode.kind;
  }

  get heldId(): number | null {
    return "id" in this.mode ? this.mode.id : null;
  }

  update(pointers: Pointer[]): void {
    const pinched = pointers.filter((p) => p.pinching);
    const started = pinched.filter((p) => !this.pinching.has(p.id));
    this.pinching = new Set(pinched.map((p) => p.id));

    // The held object can disappear, for example when ARAI removes it.
    if (this.heldId !== null && !this.stage.placement(this.heldId)) {
      this.mode = { kind: "idle" };
      this.original = null;
    }
    this.dropMissing(pinched);
    for (const pointer of started) this.take(pointer, pinched);
    this.follow(pinched);
  }

  /** Let go of everything, keeping what was done so far. */
  release(): void {
    this.pinching.clear();
    this.dropMissing([]);
  }

  private dropMissing(pinched: Pointer[]): void {
    const find = (id: number) => pinched.find((p) => p.id === id);
    const mode = this.mode;
    if (mode.kind === "move" && !find(mode.hand)) this.finish(mode.id);
    else if (mode.kind === "corner" && !find(mode.hand)) {
      this.stage.dropCorner();
      this.mode = { kind: "idle" };
    } else if (mode.kind === "turn" && !find(mode.hand)) this.mode = { kind: "idle" };
    else if (mode.kind === "stretch" || mode.kind === "zoom") {
      const left = mode.hands.map(find).filter((p) => p !== undefined);
      if (left.length === 2) return;
      const [one] = left;
      if (mode.kind === "stretch") {
        if (one) this.move(mode.id, one);
        else this.finish(mode.id);
      } else this.mode = one ? { kind: "turn", hand: one.id, last: one } : { kind: "idle" };
    }
  }

  private finish(id: number): void {
    const after = this.stage.placement(id);
    if (this.original && after) this.onRelease(id, this.original, after);
    this.original = null;
    this.mode = { kind: "idle" };
  }

  private take(pointer: Pointer, pinched: Pointer[]): void {
    const mode = this.mode;
    if (mode.kind === "move") {
      const first = pinched.find((p) => p.id === mode.hand);
      if (first && first !== pointer) this.stretch(mode.id, first, pointer);
      return;
    }
    if (mode.kind === "stretch" || mode.kind === "zoom" || mode.kind === "corner") return;
    if (mode.kind === "idle" && this.stage.takeCorner(pointer)) {
      this.mode = { kind: "corner", hand: pointer.id };
      return;
    }

    const id = this.stage.pick(pointer);
    const other = mode.kind === "turn" ? pinched.find((p) => p.id === mode.hand) : undefined;
    if (id !== null) {
      this.original = this.stage.placement(id);
      if (!this.original) return;
      this.onHold(id);
      if (other) this.stretch(id, other, pointer);
      else this.move(id, pointer);
    } else if (other) {
      this.mode = { kind: "zoom", hands: [other.id, pointer.id], gap: this.gap(other, pointer) };
    } else {
      this.mode = { kind: "turn", hand: pointer.id, last: pointer };
    }
  }

  private move(id: number, pointer: Pointer): void {
    const start = this.stage.placement(id)!;
    this.mode = { kind: "move", id, hand: pointer.id, from: pointer, start };
  }

  private stretch(id: number, a: Pointer, b: Pointer): void {
    const across = Math.abs(a.x - b.x) * this.stage.aspect();
    const down = Math.abs(a.y - b.y);
    const angle = (Math.atan2(down, across) * 180) / Math.PI;
    let side: 0 | 1 | 2 | null = null;
    if (angle < DIAGONAL[0]) side = this.stage.sideAlong(id, { x: 1, y: 0 });
    else if (angle > DIAGONAL[1]) side = this.stage.sideAlong(id, { x: 0, y: 1 });
    this.mode = {
      kind: "stretch",
      id,
      hands: [a.id, b.id],
      gap: this.gap(a, b),
      side,
      start: this.stage.placement(id)!,
    };
  }

  private gap(a: Point, b: Point): number {
    return Math.max(SMALLEST_GAP, Math.hypot((a.x - b.x) * this.stage.aspect(), a.y - b.y));
  }

  private follow(pinched: Pointer[]): void {
    const find = (id: number) => pinched.find((p) => p.id === id)!;
    const mode = this.mode;
    switch (mode.kind) {
      case "move": {
        const by = this.stage.shift(mode.start.position, mode.from, find(mode.hand));
        const position = mode.start.position.map((value, i) => value + by[i]!) as Vec3;
        this.stage.preview(mode.id, snapPosition({ ...mode.start, position }, this.step()));
        break;
      }
      case "stretch": {
        const factor = this.gap(find(mode.hands[0]), find(mode.hands[1])) / mode.gap;
        this.stage.preview(mode.id, snapSize(mode.start, resized(mode.start, factor, mode.side), this.step()));
        break;
      }
      case "corner":
        this.stage.pullCorner(find(mode.hand));
        break;
      case "turn": {
        const now = find(mode.hand);
        this.stage.turnView(now.x - mode.last.x, now.y - mode.last.y);
        mode.last = now;
        break;
      }
      case "zoom": {
        const gap = this.gap(find(mode.hands[0]), find(mode.hands[1]));
        this.stage.zoomView(gap / mode.gap);
        mode.gap = gap;
        break;
      }
    }
  }
}

function nearest(value: number, step: number): number {
  return Math.round(value / step) * step;
}

/** Put it on whole steps across the floor, and its underside on whole steps above it. */
export function snapPosition(placement: Placement, step: number): Placement {
  if (!step) return placement;
  const [x, y, z] = placement.position;
  const half = placement.size[1] / 2;
  return { ...placement, position: [nearest(x, step), nearest(y - half, step) + half, nearest(z, step)] };
}

/** Give the sides that changed a whole number of steps, and keep the underside where it is. */
export function snapSize(before: Placement, after: Placement, step: number): Placement {
  if (!step) return after;
  const size = after.size.map((value, i) =>
    Math.abs(value - before.size[i]!) < 0.05 ? value : clampSize(Math.max(step, nearest(value, step))),
  ) as Vec3;
  const [x, y, z] = after.position;
  const moved = Math.abs(y - before.position[1]) >= 1e-6;
  return { ...after, size, position: [x, moved ? y + (size[1] - after.size[1]) / 2 : y, z] };
}

/** Grow one side, or all of them. Something standing on the floor stays on it. */
export function resized(start: Placement, factor: number, side: 0 | 1 | 2 | null): Placement {
  const size = start.size.map((value, i) =>
    side === null || side === i ? clampSize(value * factor) : value,
  ) as Vec3;
  const [x, y, z] = start.position;
  const upright = !start.rotation[0] && !start.rotation[2];
  const onFloor = upright && Math.abs(y - start.size[1] / 2) < 0.05;
  return { ...start, size, position: onFloor ? [x, size[1] / 2, z] : [x, y, z] };
}
