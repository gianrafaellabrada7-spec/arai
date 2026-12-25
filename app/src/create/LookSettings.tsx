/** How hands and the space around the objects look. ARAI can change these too, when asked. */
import type { Palette } from "../theme";
import type { Appearance } from "../types";
import { handColors, spaceColors } from "./looks";

interface LookSettingsProps {
  look: Appearance;
  palette: Palette;
  change: (changes: Partial<Appearance>) => void;
}

const MARKERS: [Appearance["hand_marker"], string][] = [
  ["ring", "Ring"],
  ["dot", "Dot"],
  ["cross", "Cross"],
  ["hand", "Whole hand"],
];
const BACKDROPS: [Appearance["space_backdrop"], string][] = [
  ["app", "Same as the app"],
  ["plain", "Plain color"],
  ["fade", "Fade into the floor"],
  ["stars", "Stars"],
];
const FLOORS: [Appearance["space_floor"], string][] = [
  ["grid", "Grid"],
  ["dots", "Dots"],
  ["solid", "Solid"],
  ["none", "None"],
];

function Pick<T extends string>({ label, value, options, onPick }: {
  label: string;
  value: T;
  options: [T, string][];
  onPick: (value: T) => void;
}) {
  return (
    <label className="field">
      {label}
      <select aria-label={label} value={value} onChange={(event) => onPick(event.target.value as T)}>
        {options.map(([name, text]) => (
          <option key={name} value={name}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

/** A color of its own, which can go back to following the theme. */
function OwnColor({ label, own, shown, onPick }: {
  label: string;
  own: string;
  shown: string;
  onPick: (color: string) => void;
}) {
  return (
    <div className="field">
      {label}
      <div className="own-color">
        <input type="color" aria-label={label} value={own || shown} onChange={(event) => onPick(event.target.value)} />
        {own && (
          <button onClick={() => onPick("")} aria-label={`${label}: go back to automatic`}>
            Auto
          </button>
        )}
      </div>
    </div>
  );
}

export function LookSettings({ look, palette, change }: LookSettingsProps) {
  const [first, second] = handColors(look, palette);
  const space = spaceColors(look, palette);
  return (
    <>
      <details>
        <summary>Hand look</summary>
        <OwnColor label="Hand color" own={look.hand_color} shown={first} onPick={(hand_color) => change({ hand_color })} />
        <OwnColor
          label="Second hand color"
          own={look.hand_color_2}
          shown={second}
          onPick={(hand_color_2) => change({ hand_color_2 })}
        />
        <Pick label="Marker" value={look.hand_marker} options={MARKERS} onPick={(hand_marker) => change({ hand_marker })} />
        <label className="field">
          Marker size: {Math.round(look.hand_size * 100)}%
          <input
            type="range"
            min={0.5}
            max={2.5}
            step={0.1}
            value={look.hand_size}
            onChange={(event) => change({ hand_size: Number(event.target.value) })}
          />
        </label>
      </details>
      <details>
        <summary>Space look</summary>
        <Pick
          label="Behind the objects"
          value={look.space_backdrop}
          options={BACKDROPS}
          onPick={(space_backdrop) => change({ space_backdrop })}
        />
        <OwnColor
          label="Background color"
          own={look.space_background}
          shown={space.night}
          onPick={(space_background) =>
            // A color of its own needs a background of its own to show on.
            change({ space_background, ...(look.space_backdrop === "app" && space_background ? { space_backdrop: "plain" } : {}) })
          }
        />
        <Pick label="Floor" value={look.space_floor} options={FLOORS} onPick={(space_floor) => change({ space_floor })} />
        <OwnColor
          label="Floor color"
          own={look.space_floor_color}
          shown={space.floor}
          onPick={(space_floor_color) => change({ space_floor_color })}
        />
      </details>
    </>
  );
}
