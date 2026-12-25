import * as THREE from "three";
import { expect, test } from "vitest";
import { type Corner, outlineOf, roomInside, withCornerAfter } from "./forms";
import { look3D, lookKey, model3D } from "./geometry";
import { type Form, MORE_SHAPES, type Part, SHAPES, type SpaceObject } from "./types";

const plain: Form = { shape: "box", sides: null, top: 1, twist: 0, hole: 0, outline: [], drawn: "front" };
const EVERY = [...SHAPES, ...Object.values(MORE_SHAPES).flat()];

function measure(geometry: THREE.BufferGeometry): { size: number[]; middle: number[] } {
  geometry.computeBoundingBox();
  const box = geometry.boundingBox!;
  return { size: box.getSize(new THREE.Vector3()).toArray(), middle: box.getCenter(new THREE.Vector3()).toArray() };
}

/** Volume, which is only right when the surface is closed and faces outward. */
function volume(geometry: THREE.BufferGeometry): number {
  const flat = geometry.index ? geometry.toNonIndexed() : geometry;
  const at = flat.getAttribute("position");
  const [a, b, c] = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  let sum = 0;
  for (let i = 0; i < at.count; i += 3) {
    a.fromBufferAttribute(at, i);
    b.fromBufferAttribute(at, i + 1);
    c.fromBufferAttribute(at, i + 2);
    sum += a.dot(b.cross(c)) / 6;
  }
  return sum;
}

test.each(EVERY)("a %s fills its own box and is closed", (shape) => {
  const { surface, lines } = look3D({ ...plain, shape });
  const { size, middle } = measure(surface);
  for (const side of size) expect(side).toBeCloseTo(1, 1);
  for (const place of middle) expect(place).toBeCloseTo(0, 1);
  expect(volume(surface)).toBeGreaterThan(0.05);
  expect(volume(surface)).toBeLessThanOrEqual(1.0001);
  expect(lines.getAttribute("position").count).toBeGreaterThan(0);
  expect([...surface.getAttribute("normal").array].every(Number.isFinite)).toBe(true);
});

test("more sides, a smaller top, a twist and a hole change how much there is of it", () => {
  const of = (form: Partial<Form>) => volume(look3D({ ...plain, ...form }).surface);
  expect(of({})).toBeCloseTo(1);
  expect(of({ shape: "prism", sides: 6 })).toBeCloseTo(0.75, 2);
  expect(of({ top: 0 })).toBeCloseTo(1 / 3, 2);
  expect(of({ hole: 0.5 })).toBeCloseTo(1 - Math.PI / 16, 2);
  expect(measure(look3D({ ...plain, twist: 45 }).surface).size[0]).toBeCloseTo(1);
});

test("a hole never reaches the edge, and is left out where the middle is outside", () => {
  const square: Corner[] = [[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]];
  expect(roomInside(square, 1)).toBeCloseTo(0.5);
  expect(roomInside(square, 0.5)).toBeCloseTo(0.25);
  expect(roomInside(outlineOf({ ...plain, shape: "arch" })!.corners, 1)).toBe(0);
});

test("a box is changed from the front, and from the top once it is tapered", () => {
  expect(outlineOf(plain)!.drawn).toBe("front");
  expect(outlineOf({ ...plain, top: 0.5 })!.drawn).toBe("top");
  expect(outlineOf({ ...plain, shape: "knot" })).toBeNull();
  expect(withCornerAfter([[0, 0], [2, 0], [0, 2]], 2)).toEqual([[0, 0], [2, 0], [0, 2], [0, 1]]);
});

test("your own outline can be spun either way round", () => {
  const vase: Corner[] = [[0, -0.5], [0.5, -0.5], [0.2, 0.5], [0, 0.5]];
  for (const outline of [vase, vase.toReversed()]) {
    const { surface } = look3D({ ...plain, shape: "custom", drawn: "spin", outline });
    expect(volume(surface)).toBeGreaterThan(0.3);
  }
});

test("a model puts every part in place, in its own color", () => {
  const part = (changes: Partial<Part>): Part => ({
    ...plain, position: [0, 0, 0], size: [10, 10, 10], rotation: [0, 0, 0], color: "", ...changes,
  });
  const model: SpaceObject = {
    ...plain, shape: "model", id: 1, name: "Two", position: [0, 0, 0], size: [40, 10, 10], rotation: [0, 0, 0],
    color: "#ff0000", style: "solid", frame: [40, 10, 10],
    parts: [part({ position: [-15, 0, 0] }), part({ position: [15, 0, 0], color: "#0000ff", shape: "sphere" })],
  };
  const { surface, lines } = model3D(model);
  expect(measure(surface).size).toEqual([1, 1, 1].map((side) => expect.closeTo(side, 2)));
  const colors = surface.getAttribute("color").array;
  expect([...colors.slice(0, 3)]).toEqual([1, 0, 0]);
  expect([...colors.slice(-3)]).toEqual([0, 0, 1]);
  expect(lines.getAttribute("color")).toBeDefined();
  expect(lookKey(model)).not.toBe(lookKey({ ...model, color: "#00ff00" }));
});
