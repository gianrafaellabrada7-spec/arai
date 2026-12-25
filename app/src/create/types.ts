/** The Create space as ARAI Core keeps it. Sizes and positions are in centimetres. */
export type Vec3 = [number, number, number];
export type Shape = "box" | "sphere" | "cylinder" | "cone" | "pyramid" | "ring" | "wedge" | "tube" | "dome" | "star" | "heart";
export type Style = "hologram" | "solid" | "wireframe" | "glass" | "metal" | "glow";

export const SHAPES: Shape[] = ["box", "sphere", "cylinder", "cone", "pyramid", "ring"];
export const MORE_SHAPES: Shape[] = ["wedge", "tube", "dome", "star", "heart"];
export const STYLES: Style[] = ["hologram", "solid", "wireframe", "glass", "metal", "glow"];
export const SMALLEST = 0.1;
export const LARGEST = 1000;

export interface SpaceObject {
  id: number;
  name: string;
  shape: Shape;
  position: Vec3;
  size: Vec3;
  rotation: Vec3;
  color: string;
  style: Style;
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
