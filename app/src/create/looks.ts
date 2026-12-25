/** Works out the colors of the hands and the space from what the user chose and the theme. */
import { contrast, hex, mix, type Palette, rgb } from "../theme";
import type { Appearance } from "../types";
import type { SpaceColors } from "./view";

export function handColors(look: Appearance, { vars }: Palette): [first: string, second: string] {
  const first = look.hand_color || vars["--accent"]!;
  return [first, look.hand_color_2 || first];
}

export function spaceColors(look: Appearance, { vars }: Palette): SpaceColors {
  const own = look.space_backdrop !== "app";
  const night = (own && look.space_background) || vars["--night"]!;
  const [back, accent] = [rgb(night), rgb(vars["--accent"]!)];
  const bright = contrast([255, 255, 255], back) >= contrast([0, 0, 0], back);
  // The accent tints the floor, unless it would vanish into this background.
  const tinted = mix(back, accent, 0.25);
  const plain = mix(back, bright ? [255, 255, 255] : [0, 0, 0], 0.25);
  const floor = own ? hex(contrast(tinted, back) > 1.15 ? tinted : plain) : vars["--floor"]!;
  return {
    night,
    floor: look.space_floor_color || floor,
    marked: own ? (bright ? "#ffffff" : "#000000") : vars["--text"]!,
    clear: !own && look.backdrop !== "plain",
    backdrop: own ? (look.space_backdrop as "plain" | "fade" | "stars") : "plain",
    ground: look.space_floor,
  };
}
