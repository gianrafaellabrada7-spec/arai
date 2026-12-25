import { type ReactNode, useEffect, useState } from "react";
import { ConfirmButton } from "./ConfirmButton";
import { useLook } from "./look";
import { Orb } from "./Orb";
import type { Appearance } from "./types";
import { useAssistant } from "./useAssistant";

const NAMES: Record<string, string> = { arai: "ARAI" };
const COLORS = [
  ["accent", "Accent"],
  ["second", "Second accent"],
  ["background", "Background"],
] as const;
const BACKDROPS = [
  ["plain", "Plain"],
  ["glow", "Glow"],
  ["grid", "Grid"],
  ["stars", "Stars"],
  ["picture", "Your picture"],
] as const;
const VISUALS = [
  ["array", "Array"],
  ["dots", "Dots"],
  ["wave", "Wave"],
] as const;
const FONTS = [
  ["standard", "Standard"],
  ["technical", "Technical"],
  ["code", "Code"],
  ["book", "Book"],
] as const;

const CORNERS = [
  ["square", "Square"],
  ["soft", "Soft"],
  ["round", "Round"],
] as const;
const SIDES = [
  ["left", "Left"],
  ["right", "Right"],
] as const;
const WIDTHS = [
  ["normal", "Normal"],
  ["wide", "Wide"],
] as const;

function Slider(props: { label: string; value: number; min: number; max: number; step: number; unit?: string; onChange: (value: number) => void }) {
  const { label, value, min, max, step, unit, onChange } = props;
  return (
    <label className="field">
      <span>
        {label}: {unit ? `${value} ${unit}` : `${Math.round(value * 100)}%`}
      </span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}

function Option({ on, onPick, children }: { on: boolean; onPick: () => void; children: ReactNode }) {
  return (
    <button className="option" aria-pressed={on} onClick={onPick}>
      {children}
    </button>
  );
}

/** A row of choices for one part of the look. */
function Choices<T extends string>(props: {
  label: string;
  value: T;
  options: readonly (readonly [T, string])[];
  onPick: (value: T) => void;
}) {
  return (
    <div className="field">
      <span>{props.label}</span>
      <div className="options" role="group" aria-label={props.label}>
        {props.options.map(([name, label]) => (
          <Option key={name} on={props.value === name} onPick={() => props.onPick(name)}>
            {label}
          </Option>
        ))}
      </div>
    </div>
  );
}

function SavedLooks() {
  const { core, attempt, overview } = useAssistant();
  const { use, sendNow } = useLook();
  const [name, setName] = useState("");
  const names = Object.keys(overview?.settings.saved_looks ?? {});
  const save = async () => {
    await sendNow();
    if (await attempt(core.call("appearance.save", { name }))) setName("");
  };
  const replacing = names.some((known) => known.toLowerCase() === name.trim().toLowerCase());
  return (
    <>
      <h3>Your saved looks</h3>
      {names.length > 0 && (
        <ul className="list">
          {names.map((known) => (
            <li key={known}>
              <p>{known}</p>
              <button onClick={() => use(known)} aria-label={`Use ${known}`}>
                Use
              </button>
              <ConfirmButton label="Remove" confirm="Remove for good" onConfirm={() => void attempt(core.call("appearance.forget", { name: known }))} />
            </li>
          ))}
        </ul>
      )}
      <form
        className="row"
        onSubmit={(event) => {
          event.preventDefault();
          void save();
        }}
      >
        <input aria-label="Name for this look" placeholder="Name for this look" maxLength={40} value={name} onChange={(e) => setName(e.target.value)} />
        <button disabled={!name.trim()}>{replacing ? "Replace that look" : "Save this look"}</button>
      </form>
    </>
  );
}

export function AppearancePage() {
  const { core, attempt } = useAssistant();
  const { look, change, reset, choose } = useLook();
  const [themes, setThemes] = useState<Record<string, [string, string, string]>>({});
  useEffect(() => {
    void attempt(core.call<typeof themes>("appearance.themes").then(setThemes));
  }, [core, attempt]);
  const set = <K extends keyof Appearance>(key: K) => (value: Appearance[K]) => change({ [key]: value });

  return (
    <section className="page appearance">
      <h2>Appearance</h2>
      <p className="lead">
        Changes show at once in both windows. You can also ask ARAI, for example “make the background dark purple”.
      </p>

      <h3>Theme</h3>
      <div className="options" role="group" aria-label="Theme">
        {Object.entries(themes).map(([name, [accent, second, background]]) => (
          <Option
            key={name}
            on={look.accent === accent && look.second === second && look.background === background}
            onPick={() => change({ accent, second, background })}
          >
            <span className="swatch" style={{ background }}>
              <i style={{ background: accent }} />
              <i style={{ background: second }} />
            </span>
            {NAMES[name] ?? name[0]!.toUpperCase() + name.slice(1)}
          </Option>
        ))}
      </div>

      <h3>Your own colors</h3>
      <div className="colors">
        {COLORS.map(([key, label]) => (
          <label key={key} className="field">
            <span>{label}</span>
            <input type="color" value={look[key]} onChange={(e) => change({ [key]: e.target.value })} />
          </label>
        ))}
      </div>
      <small>If a color would make words hard to read, ARAI uses a slightly lighter or darker shade of it for them.</small>

      <h3>Background</h3>
      <div className="options" role="group" aria-label="Background">
        {BACKDROPS.map(([name, label]) => (
          <Option
            key={name}
            on={look.backdrop === name}
            onPick={() => (name === "picture" && !look.picture ? void choose() : change({ backdrop: name }))}
          >
            {label}
          </Option>
        ))}
      </div>
      {look.backdrop === "picture" && (
        <div className="panel">
          <div className="row">
            <p>ARAI keeps its own copy, on this PC only.</p>
            <button onClick={() => void choose()}>Choose another picture</button>
          </div>
          <Slider label="Dim the picture" value={look.picture_dim} min={0} max={0.9} step={0.05} onChange={set("picture_dim")} />
          <Slider label="Blur" unit="px" value={look.picture_blur} min={0} max={30} step={1} onChange={set("picture_blur")} />
        </div>
      )}
      <Slider label="See-through panels" value={look.see_through} min={0} max={0.8} step={0.05} onChange={set("see_through")} />
      <small>
        This shows over a picture and in the floating window. Panels stay solid enough to read, so bright pictures need
        some dimming before more shows through.
      </small>

      <h3>Central visual</h3>
      <div className="options" role="group" aria-label="Central visual">
        {VISUALS.map(([name, label]) => (
          <Option key={name} on={look.visual === name} onPick={() => change({ visual: name })}>
            <Orb state="replying" visual={name} size={84} decorative />
            {label}
          </Option>
        ))}
      </div>

      <Slider label="Size of the visual" value={look.visual_size} min={0.6} max={1.4} step={0.05} onChange={set("visual_size")} />

      <h3>Layout</h3>
      <Choices label="Corners" value={look.corners} options={CORNERS} onPick={set("corners")} />
      <Choices label="Sidebar" value={look.sidebar} options={SIDES} onPick={set("sidebar")} />
      <Choices label="Chat width" value={look.chat_width} options={WIDTHS} onPick={set("chat_width")} />

      <h3>Text and motion</h3>
      <label className="field">
        <span>Font</span>
        <select value={look.font} onChange={(e) => change({ font: e.target.value as Appearance["font"] })}>
          {FONTS.map(([name, label]) => (
            <option key={name} value={name}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <Slider label="Text size" value={look.text_size} min={0.85} max={1.4} step={0.05} onChange={set("text_size")} />
      <label className="check">
        <input type="checkbox" checked={look.motion} onChange={(e) => change({ motion: e.target.checked })} />
        <span>
          <strong>Animations</strong>
          Off keeps everything still. The central visual still changes shape with what ARAI is doing.
        </span>
      </label>

      <SavedLooks />

      <button onClick={reset}>Back to the original look</button>
    </section>
  );
}
