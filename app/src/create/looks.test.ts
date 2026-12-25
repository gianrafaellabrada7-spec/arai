import { expect, test } from "vitest";
import { contrast, ORIGINAL, palette, READABLE, rgb } from "../theme";
import type { Appearance } from "../types";
import { handColors, spaceColors } from "./looks";

const hands = (look: Appearance) => handColors(look, palette(look));
const space = (look: Appearance) => spaceColors(look, palette(look));

test("hands follow the theme until they get colors of their own", () => {
  const themed = { ...ORIGINAL, accent: "#ff9a3d" };
  expect(hands(themed)).toEqual(["#ff9a3d", "#ff9a3d"]);
  expect(hands({ ...themed, hand_color: "#00ff00" })).toEqual(["#00ff00", "#00ff00"]);
  expect(hands({ ...themed, hand_color_2: "#00ff00" })).toEqual(["#ff9a3d", "#00ff00"]);
});

test("the space follows the app until it gets a background of its own", () => {
  const look = { ...ORIGINAL, space_background: "#ffffff" };
  expect(space(look).night).toBe(ORIGINAL.background);
  expect(space({ ...look, space_backdrop: "stars" })).toMatchObject({ night: "#ffffff", backdrop: "stars", clear: false });
  // The app's own stars or picture show through only when the space has no background itself.
  expect(space({ ...ORIGINAL, backdrop: "picture" }).clear).toBe(true);
  expect(space({ ...ORIGINAL, backdrop: "picture", space_backdrop: "plain" }).clear).toBe(false);
});

test("words on the space can be read, and an automatic floor can be seen, on any background", () => {
  for (const step of ["00", "44", "77", "88", "bb", "ff"]) {
    for (const space_background of [`#${step}${step}${step}`, `#${step}20ff`, `#ff${step}20`, `#22d8${step}`]) {
      const { night, floor, marked } = space({ ...ORIGINAL, space_backdrop: "plain", space_background });
      expect(contrast(rgb(marked), rgb(night)), space_background).toBeGreaterThanOrEqual(READABLE);
      expect(contrast(rgb(floor), rgb(night)), space_background).toBeGreaterThan(1.05);
    }
  }
});
