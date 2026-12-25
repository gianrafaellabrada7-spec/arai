/** Turns the points of a hand into a steady pointer that can pinch. */
import type { Point } from "./types";

export interface Landmark extends Point {
  z: number;
}

export interface Pointer extends Point {
  /** Stays the same for as long as the hand stays in view. */
  id: number;
  pinching: boolean;
}

const WRIST = 0;
const THUMB_TIP = 4;
const INDEX_KNUCKLE = 5;
const INDEX_TIP = 8;
const LITTLE_KNUCKLE = 17;

// How far apart the finger tips are, compared with the size of the palm. Letting go takes a
// wider gap than taking hold, so a pinch doesn't flicker.
const PINCH_BELOW = 0.32;
const RELEASE_ABOVE = 0.5;
/** How long a hand may be lost before it counts as gone. */
const LOST_MS = 300;
/** The part of the picture that covers the whole view, so nobody has to reach its very edge. */
const REACH = { left: 0.15, right: 0.85, top: 0.12, bottom: 0.78 };
const SAME_HAND = 0.3;

/** The One Euro filter: steady when the hand is slow, quick when it is fast. */
export class Steady {
  private value: number | null = null;
  private speed = 0;

  constructor(private calm = 1.2, private follow = 6) {}

  next(raw: number, seconds: number): number {
    if (this.value === null || seconds <= 0) return (this.value ??= raw);
    const blend = (cutoff: number) => 1 / (1 + 1 / (2 * Math.PI * cutoff * seconds));
    this.speed += blend(1) * ((raw - this.value) / seconds - this.speed);
    this.value += blend(this.calm + this.follow * Math.abs(this.speed)) * (raw - this.value);
    return this.value;
  }
}

interface Hand {
  pointer: Pointer;
  wrist: Point;
  seen: number;
  x: Steady;
  y: Steady;
}

export class HandPointers {
  private hands: Hand[] = [];
  private nextId = 1;

  /** `aspect` is the picture's width divided by its height. */
  update(found: Landmark[][], now: number, aspect: number): Pointer[] {
    const waiting = this.hands.filter((hand) => now - hand.seen <= LOST_MS);
    const current: Hand[] = [];
    for (const points of found) {
      const wrist = points[WRIST]!;
      const away = (hand: Hand) => Math.hypot(hand.wrist.x - wrist.x, hand.wrist.y - wrist.y);
      const nearest = waiting.reduce<Hand | null>(
        (best, hand) => (!best || away(hand) < away(best) ? hand : best),
        null,
      );
      const known = nearest && away(nearest) < SAME_HAND ? nearest : null;
      if (known) waiting.splice(waiting.indexOf(known), 1);
      current.push(this.follow(known, points, now, aspect));
    }
    this.hands = [...current, ...waiting];
    return this.hands.map((hand) => hand.pointer);
  }

  private follow(known: Hand | null, points: Landmark[], now: number, aspect: number): Hand {
    const gap = (a: number, b: number) => {
      const [p, q] = [points[a]!, points[b]!];
      return Math.hypot((p.x - q.x) * aspect, p.y - q.y, (p.z - q.z) * aspect);
    };
    const palm = Math.max(gap(WRIST, INDEX_KNUCKLE), gap(INDEX_KNUCKLE, LITTLE_KNUCKLE), 1e-6);
    const pinch = gap(THUMB_TIP, INDEX_TIP) / palm;
    const hand = known ?? {
      pointer: { id: this.nextId++, x: 0, y: 0, pinching: false },
      wrist: points[WRIST]!,
      seen: now,
      x: new Steady(),
      y: new Steady(),
    };
    const seconds = (now - hand.seen) / 1000;
    const [thumb, index] = [points[THUMB_TIP]!, points[INDEX_TIP]!];
    // The picture is turned into a mirror, so moving right goes right.
    const x = 1 - (thumb.x + index.x) / 2;
    const y = (thumb.y + index.y) / 2;
    hand.pointer = {
      id: hand.pointer.id,
      x: hand.x.next(spread(x, REACH.left, REACH.right), seconds),
      y: hand.y.next(spread(y, REACH.top, REACH.bottom), seconds),
      pinching: pinch < (hand.pointer.pinching ? RELEASE_ABOVE : PINCH_BELOW),
    };
    hand.wrist = points[WRIST]!;
    hand.seen = now;
    return hand;
  }
}

function spread(value: number, from: number, to: number): number {
  return Math.min(1, Math.max(0, (value - from) / (to - from)));
}
