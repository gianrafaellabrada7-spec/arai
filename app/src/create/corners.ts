/** Handles on an object's corners, which a hand or the mouse can pull to give it another shape. */
import * as THREE from "three";
import { type Corner, outlineOf, withCornerAfter } from "./forms";
import type { Drawn, Form, Point, SpaceObject, Vec3 } from "./types";

interface EditorStage {
  ray: (at: Point) => THREE.Ray;
  camera: THREE.PerspectiveCamera;
  tryOn: (id: number, form: Form) => void;
  draw: () => void;
  onReshaped: (id: number, outline: Corner[], drawn: Drawn) => void;
  onCorner: (index: number | null) => void;
}

/** Whether the corners of an object can be pulled at all. */
export function hasCorners(object: Form): boolean {
  return outlineOf(object) !== null;
}

function round(): THREE.Texture {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 64;
  const context = canvas.getContext("2d")!;
  context.fillStyle = "#ffffff";
  context.beginPath();
  context.arc(32, 32, 30, 0, 2 * Math.PI);
  context.fill();
  return new THREE.CanvasTexture(canvas);
}

/** Dots that keep their size on screen, and show through what is in front of them. */
function dots(size: number, map: THREE.Texture): THREE.Points<THREE.BufferGeometry, THREE.PointsMaterial> {
  const look = new THREE.PointsMaterial({
    size, map, sizeAttenuation: false, depthTest: false, transparent: true, fog: false, vertexColors: true,
  });
  const points = new THREE.Points(new THREE.BufferGeometry(), look);
  points.frustumCulled = false;
  points.renderOrder = 10;
  points.visible = false;
  return points;
}

export class CornerEditor {
  id: number | null = null;
  /** Corners settle on whole steps of this many cm. 0 leaves them free. */
  step = 0;
  private object: SpaceObject | null = null;
  private mesh: THREE.Mesh | null = null;
  private corners: Corner[] = [];
  private drawn: Drawn = "front";
  private held: number | null = null;
  private chosen: number | null = null;
  /** Nothing is sent for a corner that was only touched. */
  private pulled = false;
  private map = round();
  private big = dots(15, this.map);
  private small = dots(9, this.map);
  private bright = new THREE.Color("#ffffff");

  constructor(scene: THREE.Scene, private stage: EditorStage) {
    scene.add(this.big, this.small);
  }

  dispose(): void {
    for (const points of [this.big, this.small]) {
      points.removeFromParent();
      points.geometry.dispose();
      points.material.dispose();
    }
    this.map.dispose();
  }

  color(color: string): void {
    this.bright.set(color);
  }

  start(object: SpaceObject | undefined, mesh: THREE.Mesh | undefined, above: boolean): void {
    const before = this.id;
    this.id = null;
    this.held = null;
    this.choose(null);
    // Straighten what was twisted or tapered only for editing.
    if (before !== null && this.object) this.stage.tryOn(before, this.object);
    const outline = object && outlineOf(object);
    if (object && mesh && outline) {
      this.id = object.id;
      this.drawn = object.shape === "box" && !object.hole && above ? "top" : outline.drawn;
      this.show(object, mesh);
    } else this.object = this.mesh = null;
    this.big.visible = this.small.visible = this.id !== null;
    this.stage.draw();
  }

  /** Follow what Core has, except while a corner is being pulled. */
  show(object: SpaceObject | undefined, mesh: THREE.Mesh | undefined): void {
    const outline = object && outlineOf(object);
    if (!object || !mesh || !outline) return this.start(undefined, undefined, false);
    if (this.held !== null) return;
    this.object = object;
    this.mesh = mesh;
    if (object.shape !== "box") this.drawn = outline.drawn;
    this.corners = outline.corners;
    if (this.chosen !== null && this.chosen >= this.corners.length) this.choose(null);
    // Corners stand where they are drawn, so its taper and twist wait until editing is over.
    this.preview();
  }

  busyWith(id: number): boolean {
    return this.id === id && this.held !== null;
  }

  private preview(): void {
    const { object } = this;
    if (!object) return;
    this.stage.tryOn(object.id, {
      ...object, shape: "custom", outline: this.corners, drawn: this.drawn, top: 1, twist: 0,
    });
  }

  private choose(index: number | null): void {
    if (index === this.chosen) return;
    this.chosen = index;
    this.stage.onCorner(index);
  }

  /** The place of a corner inside the object's own box. */
  private inside([across, up]: Corner): THREE.Vector3 {
    if (this.drawn === "top") return new THREE.Vector3(across, 0.5, -up);
    return new THREE.Vector3(across, up, this.drawn === "spin" ? 0 : 0.5);
  }

  /** The handle nearest to a place on screen: a corner, or the middle of a side. */
  private near(at: Point, reach: number): { index: number; between: boolean } | null {
    if (!this.mesh) return null;
    const { camera } = this.stage;
    this.mesh.updateMatrixWorld();
    camera.updateMatrixWorld();
    const distance = (corner: Corner) => {
      const on = this.inside(corner).applyMatrix4(this.mesh!.matrixWorld).project(camera);
      if (on.z > 1) return Infinity;
      return Math.hypot(((on.x + 1) / 2 - at.x) * camera.aspect, (1 - on.y) / 2 - at.y);
    };
    let found: { index: number; between: boolean } | null = null;
    let nearest = reach;
    this.corners.forEach((corner, index) => {
      const away = distance(corner);
      if (away < nearest) [found, nearest] = [{ index, between: false }, away];
    });
    if (found) return found; // A corner wins from the middle of a side next to it.
    this.corners.forEach((_, index) => {
      if (!this.hasMiddle(index)) return;
      const away = distance(withCornerAfter(this.corners, index)[index + 1]!);
      if (away < nearest) [found, nearest] = [{ index, between: true }, away];
    });
    return found;
  }

  /** A side along the axis of a spun shape isn't part of its surface. */
  private hasMiddle(index: number): boolean {
    const next = this.corners[(index + 1) % this.corners.length]!;
    return this.corners.length < 160 && !(this.drawn === "spin" && this.corners[index]![0] < 1e-6 && next[0] < 1e-6);
  }

  take(at: Point, reach: number): boolean {
    if (this.id === null || this.held !== null) return false;
    const found = this.near(at, reach);
    if (!found) return false;
    if (found.between) this.corners = withCornerAfter(this.corners, found.index);
    this.held = found.between ? found.index + 1 : found.index;
    this.pulled = false;
    this.choose(this.held);
    this.stage.draw();
    return true;
  }

  pull(to: Point): void {
    if (this.held === null || !this.mesh) return;
    const ray = this.stage.ray(to).clone().applyMatrix4(this.mesh.matrixWorld.clone().invert());
    const face = this.inside([0, 0]);
    const normal = this.drawn === "top" ? new THREE.Vector3(0, 1, 0) : new THREE.Vector3(0, 0, 1);
    const on = ray.intersectPlane(new THREE.Plane().setFromNormalAndCoplanarPoint(normal, face), new THREE.Vector3());
    if (!on) return;
    const [wide, high] = this.sizes();
    const settle = (value: number, size: number) => {
      const cm = Math.min(1000, Math.max(-1000, value * size));
      return (this.step ? Math.round(cm / this.step) * this.step : cm) / size;
    };
    let corner: Corner = [settle(on.x, wide), settle(this.drawn === "top" ? -on.z : on.y, high)];
    if (this.drawn === "spin") corner = [Math.max(0, corner[0]), corner[1]];
    this.corners = this.corners.with(this.held, corner);
    this.pulled = true;
    this.preview();
    this.stage.draw();
  }

  /** Let go. A corner dropped on the one next to it disappears into it. */
  drop(): void {
    const { held } = this;
    if (held === null) return;
    this.held = null;
    if (!this.pulled) return this.reset();
    const [wide, high] = this.sizes();
    const [x, y] = this.corners[held]!;
    const count = this.corners.length;
    const joined = [held - 1, held + 1].some((i) => {
      const [nextX, nextY] = this.corners[(i + count) % count]!;
      return Math.hypot((nextX - x) * wide, (nextY - y) * high) < 0.04 * Math.max(wide, high);
    });
    if (joined && count > 3) this.removeCorner();
    else this.send();
  }

  /** Take away the corner that was touched last. */
  removeCorner(): void {
    if (this.chosen === null || this.corners.length <= 3) return;
    this.corners = this.corners.toSpliced(this.chosen, 1);
    this.choose(null);
    this.preview();
    this.send();
    this.stage.draw();
  }

  private reset(): void {
    if (this.object && this.mesh) this.show(this.object, this.mesh);
    this.stage.draw();
  }

  private sizes(): [number, number] {
    const [width, height, depth] = this.object!.size as Vec3;
    return [width, this.drawn === "top" ? depth : height];
  }

  private send(): void {
    const [wide, high] = this.sizes();
    const outline = this.corners.map(([x, y]): Corner => [x * wide, y * high]);
    // The first corner again says that the outline is closed.
    this.stage.onReshaped(this.id!, [...outline, outline[0]!], this.drawn);
  }

  /** Keep the handles on the object, wherever it is now. */
  follow(): void {
    if (this.id === null || !this.mesh) return;
    const { matrixWorld } = this.mesh;
    const middles = this.corners
      .map((_, i) => (this.hasMiddle(i) ? withCornerAfter(this.corners, i)[i + 1]! : null))
      .filter((corner) => corner !== null);
    const quiet = this.bright.clone().multiplyScalar(0.7);
    const strong = new THREE.Color("#ff9d2e");
    for (const [points, places] of [[this.big, this.corners], [this.small, middles]] as const) {
      const at = places.flatMap((corner) => this.inside(corner).applyMatrix4(matrixWorld).toArray());
      const colors = places.flatMap((_, i) =>
        (points === this.small ? quiet : i === this.chosen ? strong : this.bright).toArray(),
      );
      points.geometry.dispose();
      points.geometry = new THREE.BufferGeometry()
        .setAttribute("position", new THREE.Float32BufferAttribute(at, 3))
        .setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
    }
  }
}
