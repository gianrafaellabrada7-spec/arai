import { expect, test } from "vitest";
import { contrast, mix, ORIGINAL, palette, READABLE, type Rgb, rgb } from "./theme";
import type { Appearance } from "./types";

const WORDS = ["--text", "--quiet", "--accent", "--amber", "--red", "--camera"];
const SURFACES = ["--night", "--hull", "--hull-raised", "--glow"];
const STEPS = ["00", "33", "66", "80", "99", "cc", "ff"];
const COLORS = STEPS.flatMap((r) => STEPS.flatMap((g) => STEPS.map((b) => `#${r}${g}${b}`)));

const make = (changes: Partial<Appearance>, pixels?: Rgb[]) => palette({ ...ORIGINAL, ...changes }, pixels).vars;

function glass(value: string): [Rgb, number] {
  const [r, g, b, share] = value.match(/[\d.]+/g)!.map(Number) as [number, number, number, number];
  return [[r, g, b], share];
}

test("words, warnings and the microphone and camera lights can be read on any color", () => {
  for (const background of COLORS) {
    for (const accent of [background, "#22d8f5", "#000000", "#ffffff", "#808080"]) {
      const vars = make({ background, accent, second: accent });
      for (const word of WORDS) {
        for (const surface of SURFACES) {
          const got = contrast(rgb(vars[word]!), rgb(vars[surface]!));
          expect(got, `${word} on ${surface}, ${background} with ${accent}`).toBeGreaterThanOrEqual(READABLE);
        }
      }
      expect(contrast(rgb(vars["--on-accent"]!), rgb(vars["--accent"]!))).toBeGreaterThanOrEqual(READABLE);
      expect(contrast(rgb(vars["--text"]!), rgb(vars["--notice"]!))).toBeGreaterThanOrEqual(READABLE);
    }
  }
});

test("panels are only as see-through as the picture behind them allows", () => {
  const pixels: Rgb[] = [[0, 0, 0], [255, 255, 255]];
  for (const background of ["#050a14", "#eef3f9", "#777777", "#a06bff"]) {
    for (const picture_dim of [0, 0.35, 0.9]) {
      const vars = make({ background, see_through: 0.8, picture_dim }, pixels);
      for (const [name, behind] of [["--panel", pixels.map((p) => mix(p, rgb(background), picture_dim))], ["--float", pixels]] as const) {
        const [panel, share] = glass(vars[name]!);
        for (const pixel of behind) {
          for (const word of WORDS) {
            expect(contrast(rgb(vars[word]!), mix(pixel, panel, share)), `${word} on ${name}, ${background}`).toBeGreaterThan(READABLE - 0.1);
          }
        }
      }
    }
  }
  const calm = make({ see_through: 0.5 }, [[4, 8, 16], [20, 30, 40]]);
  expect(glass(calm["--panel"]!)[1]).toBe(0.5);
});

test("the original look keeps its own colors", () => {
  const vars = make({});
  expect([vars["--night"], vars["--accent"], vars["--second"]]).toEqual(["#050a14", "#22d8f5", "#2f7dff"]);
});
