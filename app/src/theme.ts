/** Turns the colours the user picks into a full set that stays readable, whatever they are. */
import type { Appearance } from "./types";

export type Rgb = readonly [number, number, number];

export const ORIGINAL: Appearance = {
  accent: "#22d8f5",
  second: "#2f7dff",
  background: "#050a14",
  backdrop: "plain",
  picture: "",
  picture_dim: 0.35,
  picture_blur: 0,
  see_through: 0.25,
  visual: "array",
  visual_size: 1,
  corners: "soft",
  sidebar: "left",
  chat_width: "normal",
  font: "standard",
  text_size: 1,
  motion: true,
  hand_color: "",
  hand_color_2: "",
  hand_marker: "ring",
  hand_size: 1,
  space_backdrop: "app",
  space_background: "",
  space_floor: "grid",
  space_floor_color: "",
};

const ROUNDNESS: Record<Appearance["corners"], string> = { square: "0", soft: "1", round: "2" };

const FONTS: Record<Appearance["font"], [text: string, display: string]> = {
  standard: [
    '"Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif',
    'Bahnschrift, "DIN Alternate", "Segoe UI", system-ui, sans-serif',
  ],
  technical: ['Bahnschrift, "DIN Alternate", system-ui, sans-serif', 'Bahnschrift, "DIN Alternate", system-ui, sans-serif'],
  code: ['"Cascadia Mono", Consolas, monospace', '"Cascadia Mono", Consolas, monospace'],
  book: ['Georgia, "Times New Roman", serif', 'Georgia, "Times New Roman", serif'],
};

const WHITE: Rgb = [255, 255, 255];
const BLACK: Rgb = [0, 0, 0];
/** The least contrast for text, from the WCAG accessibility guidelines. */
export const READABLE = 4.5;
/** A little more on solid surfaces, so some of the background may show through them. */
const COMFORTABLE = 5.5;

export function rgb(hex: string): Rgb {
  const value = parseInt(hex.slice(1), 16);
  return [value >> 16, (value >> 8) & 255, value & 255];
}

export function hex(color: Rgb): string {
  return `#${color.map((part) => Math.round(part).toString(16).padStart(2, "0")).join("")}`;
}

/** `share` of `top` over `base`. */
export function mix(base: Rgb, top: Rgb, share: number): Rgb {
  return [0, 1, 2].map((i) => base[i]! + (top[i]! - base[i]!) * share) as unknown as Rgb;
}

export function luminance(color: Rgb): number {
  const [r, g, b] = color.map((part) => {
    const c = part / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a: Rgb, b: Rgb): number {
  const [low, high] = [luminance(a), luminance(b)].sort((x, y) => x - y) as [number, number];
  return (high + 0.05) / (low + 0.05);
}

/** The colour itself, or the nearest step toward `pole` that can be read on every surface. */
function readable(color: Rgb, pole: Rgb, surfaces: Rgb[], ratio: number): Rgb {
  for (let share = 0; share < 1; share += 0.04) {
    const tried = mix(color, pole, share);
    if (surfaces.every((surface) => contrast(tried, surface) >= ratio)) return tried;
  }
  return pole;
}

export interface Palette {
  dark: boolean;
  /** CSS variables, all but the last few as #rrggbb. */
  vars: Record<string, string>;
}

/** `pixels` are the darkest and brightest places in the user's picture, when it is shown. */
export function palette(look: Appearance, pixels: Rgb[] = []): Palette {
  const night = rgb(look.background);
  const dark = contrast(WHITE, night) >= contrast(BLACK, night);
  const [pole, far] = dark ? [WHITE, BLACK] : [BLACK, WHITE];
  const [accent, second] = [rgb(look.accent), rgb(look.second)];
  // Middling backgrounds leave little room, so panels move away from the text colour there.
  const roomy = contrast(pole, night) >= 12;
  const tint = roomy ? mix(second, pole, 0.1) : far;
  const [hull, raised] = roomy
    ? [mix(night, tint, 0.06), mix(night, tint, 0.12)]
    : [mix(night, tint, 0.3), mix(night, tint, 0.45)];
  /** A soft light in the background, fainter where it would swallow words. */
  const light = (color: Rgb): Rgb => {
    const glowing = mix(night, color, 0.12);
    return contrast(pole, glowing) >= COMFORTABLE ? glowing : night;
  };
  const [glow, secondGlow] = [light(accent), light(second)];
  const surfaces = [night, hull, raised, glow, secondGlow];
  const onSurfaces = (color: Rgb, ratio = COMFORTABLE) => readable(color, pole, surfaces, ratio);

  const text = onSurfaces(mix(pole, second, 0.14), 7);
  const colors: Record<string, Rgb> = {
    text,
    quiet: onSurfaces(mix(text, night, 0.38)),
    accent: onSurfaces(accent),
    amber: onSurfaces([255, 180, 84]),
    red: onSurfaces([255, 122, 122]),
    camera: onSurfaces([255, 138, 92]),
  };
  const warm = mix(night, colors.amber!, 0.14);
  const solid: Record<string, Rgb> = {
    ...colors,
    night,
    hull,
    "hull-raised": raised,
    line: mix(night, mix(second, pole, 0.12), roomy ? 0.26 : 0.4),
    second: onSurfaces(second, 3),
    "on-accent": contrast(WHITE, colors.accent!) > contrast(BLACK, colors.accent!) ? WHITE : [3, 12, 18],
    notice: contrast(text, warm) >= READABLE ? warm : hull,
    floor: mix(night, accent, 0.25),
    glow,
    "glow-second": secondGlow,
  };

  /** How solid a panel must be for everything on it to be readable over these pixels. */
  const solidity = (panel: Rgb, behind: Rgb[]): number => {
    const fits = (share: number) =>
      behind.every((pixel) =>
        Object.values(colors).every((color) => contrast(color, mix(pixel, panel, share)) >= READABLE),
      );
    let share = 1 - look.see_through;
    while (share < 1 && !fits(share)) share += 0.01;
    return Math.min(1, share);
  };
  const veiled = pixels.map((pixel) => mix(pixel, night, look.picture_dim));
  const glass = (color: Rgb, share: number) => `rgb(${color.map(Math.round).join(" ")} / ${share.toFixed(2)})`;

  const [font, display] = FONTS[look.font];
  return {
    dark,
    vars: {
      ...Object.fromEntries(Object.entries(solid).map(([name, color]) => [`--${name}`, hex(color)])),
      "--panel": pixels.length > 0 ? glass(hull, solidity(hull, veiled)) : hex(hull),
      // Behind the floating window can be anything at all.
      "--float": glass(night, solidity(night, [BLACK, WHITE])),
      "--roundness": ROUNDNESS[look.corners],
      "--font": font,
      "--display": display,
    },
  };
}
