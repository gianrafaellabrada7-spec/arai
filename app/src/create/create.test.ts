import { expect, test, vi } from "vitest";
import { placementChanges } from "./CreatePage";
import { type HandFeel, HandPointers, type Landmark, type Pointer, Steady } from "./gestures";
import { Manipulator, resized, snapPosition, snapSize, type Stage } from "./manipulate";
import type { Placement, Point, Vec3 } from "./types";

/** A hand whose finger tips are `gap` palms apart, held at x, y in the unmirrored picture. */
function hand(x: number, y: number, gap: number): Landmark[] {
  const points = Array.from({ length: 21 }, () => ({ x, y, z: 0 }));
  points[0] = { x, y: y + 0.2, z: 0 };
  points[5] = { x, y, z: 0 };
  points[17] = { x: x - 0.1, y: y + 0.02, z: 0 };
  points[4] = { x: x - gap * 0.1, y, z: 0 };
  points[8] = { x: x + gap * 0.1, y, z: 0 };
  return points;
}

test("a pinch needs a clear gap to end", () => {
  const pointers = new HandPointers();
  const pinching = [1, 0.4, 0.2, 0.4, 0.6].map(
    (gap, i) => pointers.update([hand(0.5, 0.5, gap)], i * 33, 1)[0]!.pinching,
  );
  expect(pinching).toEqual([false, false, true, true, false]);
});

test("hands keep their identity when they are found in another order", () => {
  const pointers = new HandPointers();
  const [a, b] = pointers.update([hand(0.3, 0.5, 1), hand(0.7, 0.5, 1)], 0, 1);
  const again = pointers.update([hand(0.69, 0.5, 1), hand(0.31, 0.5, 1)], 33, 1);
  expect(again.map((p) => p.id)).toEqual([b!.id, a!.id]);
  // Mirrored: the hand on the left of the picture is on the right of the view.
  expect(a!.x).toBeGreaterThan(b!.x);
});

test("a hand lost for a moment is kept, and later is gone", () => {
  const pointers = new HandPointers();
  const [seen] = pointers.update([hand(0.5, 0.5, 0.1)], 0, 1);
  expect(pointers.update([], 400, 1)).toEqual([seen]);
  expect(pointers.update([], 600, 1)).toEqual([]);
});

test("a still hand is steadied and a moving one is followed", () => {
  const still = new Steady();
  const values = Array.from({ length: 60 }, (_, i) => still.next(0.5 + (i % 2 ? 0.004 : -0.004), 1 / 30));
  const late = values.slice(30);
  expect(Math.max(...late) - Math.min(...late)).toBeLessThan(0.003);
  const moving = new Steady();
  let last = 0;
  for (let i = 0; i <= 15; i++) last = moving.next(i / 15, 1 / 30);
  expect(last).toBeGreaterThan(0.88);
});

/** One object of 20 cm standing in the middle; the view is 100 cm wide and high. */
function setUp() {
  let place: Placement | null = { position: [0, 10, 0], size: [20, 20, 20], rotation: [0, 0, 0] };
  const stage = {
    pick: ({ x, y }: Point) => (Math.abs(x - 0.5) < 0.1 && Math.abs(y - 0.5) < 0.1 ? 1 : null),
    placement: () => place,
    shift: (_: Vec3, a: Point, b: Point): Vec3 => [(b.x - a.x) * 100, (a.y - b.y) * 100, 0],
    takeCorner: vi.fn(() => false),
    pullCorner: vi.fn(),
    dropCorner: vi.fn(),
    sideAlong: (_: number, { x }: Point) => (x ? 0 : 1) as 0 | 1,
    preview: (_: number, next: Placement) => void (place = next),
    aspect: () => 1,
    turnView: vi.fn(),
    zoomView: vi.fn(),
  } satisfies Stage;
  const hold = vi.fn();
  const release = vi.fn();
  const manipulator = new Manipulator(stage, hold, release);
  const at = (id: number, x: number, y: number, pinching = true): Pointer => ({ id, x, y, pinching });
  return { manipulator, stage, hold, release, at, place: () => place!, vanish: () => void (place = null) };
}

test("one hand takes an object, moves it and lets go", () => {
  const { manipulator, at, hold, release, place } = setUp();
  manipulator.update([at(1, 0.5, 0.5, false)]);
  expect(manipulator.doing).toBe("idle");
  manipulator.update([at(1, 0.5, 0.5)]);
  manipulator.update([at(1, 0.7, 0.4)]);
  expect(hold).toHaveBeenCalledWith(1);
  expect(place().position[0]).toBeCloseTo(20);
  manipulator.update([at(1, 0.7, 0.4, false)]);
  expect(release).toHaveBeenCalledOnce();
  expect(release.mock.calls[0]![1].position).toEqual([0, 10, 0]);
  expect(manipulator.doing).toBe("idle");
});

test("two hands stretch along the line between them", () => {
  const cases: [[number, number], [number, number], Vec3][] = [
    [[0.7, 0.5], [0.9, 0.5], [40, 20, 20]],
    [[0.5, 0.7], [0.5, 0.9], [20, 40, 20]],
    [[0.6, 0.6], [0.7, 0.7], [40, 40, 40]],
  ];
  for (const [second, further, size] of cases) {
    const { manipulator, at, release, place } = setUp();
    manipulator.update([at(1, 0.5, 0.5)]);
    manipulator.update([at(1, 0.5, 0.5), at(2, ...second)]);
    expect(manipulator.doing).toBe("stretch");
    manipulator.update([at(1, 0.5, 0.5), at(2, ...further)]);
    place().size.forEach((value, i) => expect(value).toBeCloseTo(size[i]!));
    // Letting go with one hand keeps the size and goes on moving. Both together are one change.
    manipulator.update([at(1, 0.5, 0.5)]);
    expect(manipulator.doing).toBe("move");
    manipulator.update([]);
    expect(release).toHaveBeenCalledOnce();
    expect(place().size[0]).toBeCloseTo(size[0]);
  }
});

test("empty space turns and zooms the view, and never touches the object", () => {
  const { manipulator, at, stage, release, place } = setUp();
  const before = place();
  manipulator.update([at(1, 0.1, 0.1)]);
  manipulator.update([at(1, 0.2, 0.1)]);
  expect(stage.turnView.mock.lastCall![0]).toBeCloseTo(0.1);
  manipulator.update([at(1, 0.2, 0.1), at(2, 0.4, 0.1)]);
  manipulator.update([at(1, 0.2, 0.1), at(2, 0.6, 0.1)]);
  expect(stage.zoomView.mock.lastCall![0]).toBeCloseTo(2);
  manipulator.release();
  expect(release).not.toHaveBeenCalled();
  expect(place()).toEqual(before);
});

test("an object that disappears while held is simply let go", () => {
  const { manipulator, at, release, vanish } = setUp();
  manipulator.update([at(1, 0.5, 0.5)]);
  vanish();
  manipulator.update([at(1, 0.6, 0.5)]);
  expect(manipulator.doing).toBe("idle");
  expect(release).not.toHaveBeenCalled();
});

test("growing stays on the floor, within limits, and only real changes are sent", () => {
  const start: Placement = { position: [0, 10, 0], size: [20, 20, 20], rotation: [0, 0, 0] };
  expect(resized(start, 3, 1)).toMatchObject({ size: [20, 60, 20], position: [0, 30, 0] });
  expect(resized({ ...start, position: [0, 50, 0] }, 2, null).position).toEqual([0, 50, 0]);
  expect(resized(start, 1e9, 0).size[0]).toBe(1000);
  expect(placementChanges(start, { ...start, position: [0.01, 10, 0] })).toEqual({});
  expect(placementChanges(start, resized(start, 1.234, 0))).toEqual({ size: [24.7, 20, 20] });
});

test("hand settings change what counts as a pinch and how far hands move, straight away", () => {
  const feel: HandFeel = { hand_grip: "firm", hand_steadiness: "balanced", hand_reach: "normal" };
  const look = () => new HandPointers(() => feel).update([hand(0.35, 0.5, 0.3)], 0, 1)[0]!;
  const loose = () => new HandPointers(() => feel).update([hand(0.35, 0.5, 0.3)], 0, 1)[0]!.pinching;
  const usual = look().x;
  feel.hand_reach = "small";
  expect(look().x).toBeGreaterThan(usual);
  feel.hand_reach = "wide";
  expect(look().x).toBeLessThan(usual);
  expect(loose()).toBe(false);
  feel.hand_grip = "easy";
  expect(loose()).toBe(true);
});

test("snapping gives whole steps, measured from the floor, and leaves the other sides alone", () => {
  const start: Placement = { position: [0, 11, 0], size: [20, 22, 7.3], rotation: [0, 0, 0] };
  expect(snapPosition({ ...start, position: [7.4, 18, -2.6] }, 5).position).toEqual([5, 16, -5]);
  const wider = snapSize(start, resized(start, 1.33, 0), 5);
  expect(wider).toMatchObject({ size: [25, 22, 7.3], position: [0, 11, 0] });
  const taller = snapSize(start, resized(start, 1.5, 1), 5);
  expect(taller.position[1] - taller.size[1] / 2).toBeCloseTo(0);
  expect(taller.size[1]).toBe(35);
  expect(snapSize(start, resized(start, 0.01, 0), 5).size[0]).toBe(5);
  expect(snapPosition(start, 0)).toBe(start);
});

test("a pinch on a corner pulls it, and the other hand doesn't interfere", () => {
  const { stage, manipulator, release, at } = setUp();
  stage.takeCorner.mockReturnValue(true);
  manipulator.update([at(1, 0.4, 0.5)]);
  manipulator.update([at(1, 0.45, 0.5), at(2, 0.5, 0.5)]);
  expect(manipulator.doing).toBe("corner");
  expect(stage.pullCorner).toHaveBeenLastCalledWith(expect.objectContaining({ id: 1, x: 0.45 }));
  manipulator.update([at(2, 0.5, 0.5)]);
  expect(stage.dropCorner).toHaveBeenCalledOnce();
  expect(release).not.toHaveBeenCalled();
});
