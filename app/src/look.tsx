/** Applies ARAI's look to this window, and lets the Appearance page change it. */
import { createContext, type ReactNode, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { choosePicture } from "./shell";
import { luminance, ORIGINAL, type Palette, palette, type Rgb } from "./theme";
import type { Appearance } from "./types";
import { useAssistant } from "./useAssistant";

const REMEMBERED = "arai-look";
const SEND_AFTER_MS = 200;

export interface LookControls {
  look: Appearance;
  palette: Palette;
  /** The user's picture, once it is loaded and wanted. */
  picture: string;
  change: (changes: Partial<Appearance>) => void;
  reset: () => void;
  choose: () => Promise<void>;
  /** Go to a saved look. */
  use: (name: string) => void;
  /** Finish sending changes. Do this before saving the look. */
  sendNow: () => Promise<void>;
}

const LookContext = createContext<LookControls>({
  look: ORIGINAL,
  palette: palette(ORIGINAL),
  picture: "",
  change: () => {},
  reset: () => {},
  choose: async () => {},
  use: () => {},
  sendNow: async () => {},
});

export const useLook = () => useContext(LookContext);

/** The last look, so the window doesn't open in other colours while ARAI Core starts. */
function remembered(): Appearance {
  try {
    const look = { ...ORIGINAL, ...JSON.parse(localStorage.getItem(REMEMBERED) ?? "{}") };
    palette(look);
    return look;
  } catch {
    return ORIGINAL;
  }
}

/** The darkest and brightest parts of a picture, from a small copy of it. */
async function extremes(url: string): Promise<Rgb[]> {
  const image = new Image();
  image.src = url;
  await image.decode();
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 64;
  const context = canvas.getContext("2d", { willReadFrequently: true })!;
  context.imageSmoothingQuality = "high";
  context.drawImage(image, 0, 0, 64, 64);
  const { data } = context.getImageData(0, 0, 64, 64);
  const pixels: Rgb[] = [];
  for (let i = 0; i < data.length; i += 4) pixels.push([data[i]!, data[i + 1]!, data[i + 2]!]);
  pixels.sort((a, b) => luminance(a) - luminance(b));
  return [pixels[0]!, pixels.at(-1)!];
}

export function LookProvider({ children }: { children: ReactNode }) {
  const { core, attempt, overview, connected } = useAssistant();
  const [saved, setSaved] = useState(remembered);
  // What was changed here and Core hasn't confirmed yet, so dragging a slider shows at once.
  const [draft, setDraft] = useState<Partial<Appearance>>({});
  const unsent = useRef<Partial<Appearance>>({});
  const timer = useRef(0);
  const [loaded, setLoaded] = useState<{ name: string; url: string; pixels: Rgb[] } | null>(null);

  const fromCore = overview?.settings.appearance;
  useEffect(() => {
    if (fromCore) setSaved(fromCore);
  }, [fromCore]);
  const look = useMemo(() => ({ ...saved, ...draft }), [saved, draft]);

  const sendNow = useCallback(async () => {
    window.clearTimeout(timer.current);
    const changes = unsent.current;
    unsent.current = {};
    if (Object.keys(changes).length > 0) {
      await attempt(core.call<Appearance>("appearance.change", { changes }).then(setSaved));
    }
    setDraft(unsent.current);
  }, [core, attempt]);
  const change = useCallback(
    (changes: Partial<Appearance>) => {
      unsent.current = { ...unsent.current, ...changes };
      setDraft((now) => ({ ...now, ...changes }));
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => void sendNow(), SEND_AFTER_MS);
    },
    [sendNow],
  );
  const reset = useCallback(() => {
    void sendNow().then(() => attempt(core.call<Appearance>("appearance.reset").then(setSaved)));
  }, [core, attempt, sendNow]);
  const use = useCallback(
    (name: string) => {
      void sendNow().then(() => attempt(core.call<Appearance>("appearance.use", { name }).then(setSaved)));
    },
    [core, attempt, sendNow],
  );
  const choose = useCallback(async () => {
    await sendNow();
    await attempt(
      (async () => {
        const path = await choosePicture();
        if (path) setSaved(await core.call<Appearance>("appearance.choose_picture", { path }));
      })(),
    );
  }, [core, attempt, sendNow]);

  const wanted = look.backdrop === "picture" ? look.picture : "";
  useEffect(() => {
    if (!wanted || !connected || loaded?.name === wanted) return;
    let current = true;
    void attempt(
      (async () => {
        const data = await core.call<string>("appearance.picture");
        if (!data) return;
        const url = `data:image/jpeg;base64,${data}`;
        const pixels = await extremes(url);
        if (current) setLoaded({ name: wanted, url, pixels });
      })(),
    );
    return () => {
      current = false;
    };
  }, [wanted, connected, loaded, core, attempt]);

  const shown = wanted && loaded?.name === wanted ? loaded : null;
  const colors = useMemo(() => palette(look, shown?.pixels), [look, shown]);

  useLayoutEffect(() => {
    const { style, dataset } = document.documentElement;
    for (const [name, value] of Object.entries(colors.vars)) style.setProperty(name, value);
    style.setProperty("--zoom", String(look.text_size));
    style.colorScheme = colors.dark ? "dark" : "light";
    dataset.backdrop = look.backdrop === "picture" && !shown ? "plain" : look.backdrop;
    dataset.sidebar = look.sidebar;
    dataset.chat = look.chat_width;
    dataset.motion = look.motion ? "on" : "off";
  }, [colors, look, shown]);
  useEffect(() => {
    try {
      localStorage.setItem(REMEMBERED, JSON.stringify(saved));
    } catch {
      // Only the first moment after opening depends on this.
    }
  }, [saved]);

  const controls = { look, palette: colors, picture: shown?.url ?? "", change, reset, choose, use, sendNow };
  return <LookContext value={controls}>{children}</LookContext>;
}
