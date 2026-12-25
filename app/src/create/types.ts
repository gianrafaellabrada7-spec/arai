/** The Create space as ARAI Core keeps it. Sizes and positions are in centimetres. */
export type Vec3 = [number, number, number];
export const SHAPES = ["box", "sphere", "cylinder", "cone", "pyramid", "ring"] as const;
/** The less common ones, by kind. */
export const MORE_SHAPES = {
  Solid: ["prism", "wedge", "tube", "dome", "capsule", "drop", "arch", "stairs"],
  Faceted: ["diamond", "octahedron", "dodecahedron", "icosahedron"],
  Flat: ["star", "heart", "arrow", "plus", "moon", "bolt", "gear"],
  Curled: ["spring", "knot"],
} as const;
export type Shape = (typeof SHAPES)[number] | (typeof MORE_SHAPES)[keyof typeof MORE_SHAPES][number] | "custom" | "model";
export type Style = "hologram" | "solid" | "wireframe" | "glass" | "metal" | "glow";

export const STYLES: Style[] = ["hologram", "solid", "wireframe", "glass", "metal", "glow"];
export const SMALLEST = 0.1;
export const LARGEST = 1000;

/** Where an outline is seen from, or whether it is spun around the upright axis. */
export type Drawn = "front" | "top" | "spin";

export interface Form {
  shape: Shape;
  sides: number | null;
  /** Size of the far end compared with the near one. */
  top: number;
  twist: number;
  hole: number;
  outline: [number, number][];
  drawn: Drawn;
}

export interface Part extends Form {
  position: Vec3;
  size: Vec3;
  rotation: Vec3;
  color: string;
}

export interface SpaceObject extends Form {
  id: number;
  name: string;
  position: Vec3;
  size: Vec3;
  rotation: Vec3;
  color: string;
  style: Style;
  parts: Part[];
  frame: Vec3 | null;
}

export type Placement = Pick<SpaceObject, "position" | "size" | "rotation">;

export interface SpaceState {
  objects: SpaceObject[];
  selected: number | null;
  can_undo: boolean;
  can_redo: boolean;
  by: "user" | "arai";
}

/** A place on the 3D view, from 0 to 1, starting at the top left. */
export interface Point {
  x: number;
  y: number;
}

export function clampSize(value: number): number {
  return Math.min(LARGEST, Math.max(SMALLEST, Math.abs(value)));
}

export function tidy(values: Vec3): Vec3 {
  return values.map((value) => Math.round(value * 10) / 10) as Vec3;
}
