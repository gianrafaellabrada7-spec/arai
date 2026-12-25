/** Turns a form into something three.js can draw, inside a box of one by one by one. */
import * as THREE from "three";
import { mergeGeometries, toCreasedNormals } from "three/addons/utils/BufferGeometryUtils.js";
import { type Corner, type Outline, outlineOf, roomInside, USUAL_SIDES } from "./forms";
import type { Form, SpaceObject, Vec3 } from "./types";

const RAD = Math.PI / 180;
const ROUND = 48;

export interface Look3D {
  surface: THREE.BufferGeometry;
  /** The lines drawn along its edges. */
  lines: THREE.BufferGeometry;
}

/** Fit a shape into the unit box, so its size is its size in centimetres. */
function unit(...parts: THREE.BufferGeometry[]): void {
  parts[0]!.computeBoundingBox();
  const box = parts[0]!.boundingBox!.clone();
  const size = box.getSize(new THREE.Vector3());
  const middle = box.getCenter(new THREE.Vector3());
  for (const part of parts) {
    part.translate(-middle.x, -middle.y, -middle.z).scale(1 / size.x, 1 / size.y, 1 / size.z);
  }
}

/** Soft where it bends a little, sharp at real edges. */
function creased(geometry: THREE.BufferGeometry, degrees: number): THREE.BufferGeometry {
  // three.js treats places within a hundredth as one, which is coarse for something one unit wide.
  geometry.scale(100, 100, 100);
  const made = toCreasedNormals(geometry, degrees * RAD).scale(0.01, 0.01, 0.01);
  if (made !== geometry) geometry.dispose();
  return made;
}

/** Make it narrower and turn it, from its near end to its far end or from its bottom to its top. */
function bend(geometry: THREE.BufferGeometry, top: number, axis: "y" | "z" = "y", twist = 0): void {
  const places = geometry.getAttribute("position");
  const at = new THREE.Vector3();
  for (let i = 0; i < places.count; i++) {
    at.fromBufferAttribute(places, i);
    const along = at[axis] + 0.5;
    const width = Math.max(1e-4, 1 + (top - 1) * along);
    const [c, s] = [Math.cos(twist * RAD * along) * width, Math.sin(twist * RAD * along) * width];
    if (axis === "y") places.setXYZ(i, at.x * width, at.y, at.z * width);
    else places.setXYZ(i, at.x * c - at.y * s, at.y * c + at.x * s, at.z);
  }
}

function finer(corners: Corner[]): Corner[] {
  return corners.flatMap(([x, y], i) => {
    const [nextX, nextY] = corners[(i + 1) % corners.length]!;
    const pieces = Math.ceil(Math.hypot(nextX - x, nextY - y) / 0.08);
    return Array.from({ length: pieces }, (_, k): Corner => [x + ((nextX - x) * k) / pieces, y + ((nextY - y) * k) / pieces]);
  });
}

function pushedOut({ corners, drawn, aspect }: Outline, { hole, top, twist }: Form): Look3D {
  // Long flat sides can't follow a twist, so they are cut into short ones.
  const outer = twist ? finer(corners) : corners;
  const flat = new THREE.Shape(outer.map(([x, y]) => new THREE.Vector2(x, y)));
  const radius = Math.min((hole / 2) * aspect, roomInside(corners, aspect) * 0.96);
  if (radius > 0) {
    const around = Array.from({ length: ROUND }, (_, i) => {
      const angle = (i / ROUND) * 2 * Math.PI;
      return new THREE.Vector2((Math.cos(angle) * radius) / aspect, Math.sin(angle) * radius);
    });
    flat.holes.push(new THREE.Path(around));
  }
  const steps = twist ? Math.min(64, 8 + Math.ceil(Math.abs(twist) / 10)) : 1;
  let surface: THREE.BufferGeometry = new THREE.ExtrudeGeometry(flat, { depth: 1, steps, bevelEnabled: false });
  surface.translate(0, 0, -0.5);
  if (top !== 1 || twist) bend(surface, top, "z", twist);
  if (drawn === "top") surface.rotateX(-Math.PI / 2);
  if (twist) unit(surface);
  surface = creased(surface, 35);
  return { surface, lines: new THREE.EdgesGeometry(surface, 20) };
}

/** Spin half a silhouette around the upright axis. */
function spun({ corners }: Outline): Look3D {
  // Clockwise corners would turn the surface inside out.
  const area = corners.reduce((sum, [x, y], i) => {
    const [nextX, nextY] = corners[(i + 1) % corners.length]!;
    return sum + x * nextY - nextX * y;
  }, 0);
  const ordered = area < 0 ? corners.toReversed() : corners;
  const loop = [...ordered, ordered[0]!];
  // The side that runs along the axis itself has no surface.
  const profile = loop.map(([x, y]) => new THREE.Vector2(Math.max(0, x), y));
  const lathe = new THREE.LatheGeometry(profile, ROUND);
  return { surface: creased(lathe, 35), lines: spunLines(ordered) };
}

/** Twelve lines from bottom to top, and a circle wherever the silhouette has a corner. */
function spunLines(corners: Corner[]): THREE.BufferGeometry {
  const places: number[] = [];
  const on = ([x, y]: Corner, turn: number) => places.push(Math.sin(turn) * x, y, Math.cos(turn) * x);
  corners.forEach((corner, i) => {
    const before = corners.at(i - 1)!;
    const after = corners[(i + 1) % corners.length]!;
    if (corner[0] > 1e-6 || after[0] > 1e-6) {
      for (let line = 0; line < 12; line++) {
        on(corner, (line / 12) * 2 * Math.PI);
        on(after, (line / 12) * 2 * Math.PI);
      }
    }
    const [into, out] = [
      Math.atan2(corner[1] - before[1], corner[0] - before[0]),
      Math.atan2(after[1] - corner[1], after[0] - corner[0]),
    ];
    if (corner[0] < 1e-6 || Math.cos(out - into) > Math.cos(20 * RAD)) return;
    for (let step = 0; step < ROUND; step++) {
      on(corner, (step / ROUND) * 2 * Math.PI);
      on(corner, ((step + 1) / ROUND) * 2 * Math.PI);
    }
  });
  const lines = new THREE.BufferGeometry();
  lines.setAttribute("position", new THREE.Float32BufferAttribute(places, 3));
  return lines;
}

class Helix extends THREE.Curve<THREE.Vector3> {
  override getPoint(t: number, target = new THREE.Vector3()): THREE.Vector3 {
    const turn = t * 6 * 2 * Math.PI;
    return target.set(Math.cos(turn), t * 3.4, Math.sin(turn));
  }
}

/** A solid with flat faces, or a surface whose lines come from a coarser copy of itself. */
function other({ shape, sides }: Form): Look3D {
  const count = sides ?? USUAL_SIDES[shape] ?? 0;
  const make = (fine: boolean): THREE.BufferGeometry => {
    switch (shape) {
      case "pyramid":
        return new THREE.ConeGeometry(0.5, 1, count).rotateY(Math.PI / count);
      case "diamond": {
        const cut = [[0, 0], [1, 0.8], [1, 0.86], [0.6, 1.3], [0, 1.3]].map(([x, y]) => new THREE.Vector2(x, y));
        return new THREE.LatheGeometry(cut, count).rotateY(Math.PI / count);
      }
      case "octahedron":
        return new THREE.OctahedronGeometry(0.5);
      case "dodecahedron":
        return new THREE.DodecahedronGeometry(0.5);
      case "icosahedron":
        return new THREE.IcosahedronGeometry(0.5);
      case "spring":
        return new THREE.TubeGeometry(new Helix(), fine ? 260 : 130, 0.17, fine ? 12 : 4);
      case "knot":
        return new THREE.TorusKnotGeometry(1, 0.32, fine ? 160 : 80, fine ? 16 : 6);
      default: // The ring.
        return new THREE.TorusGeometry(0.4, 0.1, fine ? 20 : 8, fine ? 64 : 32).rotateX(Math.PI / 2);
    }
  };
  const surface = make(true);
  const smooth = shape === "spring" || shape === "knot" || shape === "ring";
  if (!smooth) {
    unit(surface);
    const lines = new THREE.EdgesGeometry(surface, 5);
    return { surface: creased(surface, 8), lines };
  }
  const coarse = make(false);
  const lines = new THREE.EdgesGeometry(coarse, 1);
  coarse.dispose();
  unit(surface, lines);
  return { surface, lines };
}

export function look3D(form: Form & { size?: Vec3 }): Look3D {
  // A twisted pyramid is a prism that ends in a point, which can be cut as finely as a twist needs.
  if (form.shape === "pyramid" && form.twist) return look3D({ ...form, shape: "prism", top: 0 });
  const outline = outlineOf(form);
  // Its own corners don't say how wide it is, and a hole has to know that to be round.
  if (outline && form.shape === "custom" && form.size) {
    outline.aspect = form.size[0] / form.size[outline.drawn === "top" ? 2 : 1];
  }
  if (outline && outline.drawn !== "spin") return pushedOut(outline, form);
  const made = outline ? spun(outline) : other(form);
  if (form.top !== 1) {
    for (const geometry of [made.surface, made.lines]) bend(geometry, form.top);
    made.surface = creased(made.surface, 35);
  }
  return made;
}

function painted(geometry: THREE.BufferGeometry, color: THREE.Color): THREE.BufferGeometry {
  const plain = geometry.index ? geometry.toNonIndexed() : geometry;
  plain.deleteAttribute("uv");
  const { count } = plain.getAttribute("position");
  const colors = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) color.toArray(colors, i * 3);
  return plain.setAttribute("color", new THREE.BufferAttribute(colors, 3));
}

/** All the parts of a model as one piece, each in its own color. */
export function model3D({ parts, frame, color }: SpaceObject): Look3D {
  const placed = parts.map((part) => {
    const { surface, lines } = look3D(part);
    const place = new THREE.Matrix4().compose(
      new THREE.Vector3(...part.position),
      new THREE.Quaternion().setFromEuler(
        new THREE.Euler(part.rotation[0] * RAD, part.rotation[1] * RAD, part.rotation[2] * RAD),
      ),
      new THREE.Vector3(...part.size),
    );
    const paint = new THREE.Color(part.color || color);
    return [surface, lines].map((geometry) => painted(geometry.applyMatrix4(place), paint));
  });
  const shrink = frame!.map((side) => 1 / side) as [number, number, number];
  const [surface, lines] = [0, 1].map((i) => mergeGeometries(placed.map((pair) => pair[i]!)).scale(...shrink));
  placed.flat().forEach((geometry) => geometry.dispose());
  return { surface: surface!, lines: lines! };
}

/** Two objects with the same key look the same, apart from size and finish. */
export function lookKey(object: SpaceObject): string {
  const { shape, sides, top, twist, hole, outline, drawn, parts, frame, color, size } = object;
  // A hole in a drawn shape stays round when the shape is stretched.
  const stretched = shape === "custom" && hole ? size : null;
  return JSON.stringify([shape, sides, top, twist, hole, outline, drawn, parts, frame, parts.length ? color : "", stretched]);
}
