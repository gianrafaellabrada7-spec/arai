/** How hand control feels. ARAI can change these too, when asked. */
import type { Settings } from "../types";

type Name = "hand_grip" | "hand_steadiness" | "hand_reach" | "snap_cm";

const CHOICES: { name: Name; label: string; options: [Settings[Name], string][] }[] = [
  {
    name: "hand_grip",
    label: "Taking hold",
    options: [
      ["easy", "Easy: nearly touching is enough"],
      ["normal", "Normal"],
      ["firm", "Firm: only a tight pinch"],
    ],
  },
  {
    name: "hand_steadiness",
    label: "Following",
    options: [
      ["steady", "Steady: least shaking"],
      ["balanced", "Balanced"],
      ["quick", "Quick: least delay"],
    ],
  },
  {
    name: "hand_reach",
    label: "Hand movement",
    options: [
      ["small", "Small movements are enough"],
      ["normal", "Normal"],
      ["wide", "Wide: more precise"],
    ],
  },
  {
    name: "snap_cm",
    label: "Snap to",
    options: [
      [0, "Off"],
      [1, "Every 1 cm"],
      [5, "Every 5 cm"],
      [10, "Every 10 cm"],
    ],
  },
];

export function HandSettings({ settings, save }: { settings: Settings; save: (changes: Partial<Settings>) => void }) {
  return (
    <details>
      <summary>Hand settings</summary>
      {CHOICES.map(({ name, label, options }) => (
        <label key={name} className="field">
          {label}
          <select
            value={String(settings[name])}
            onChange={(event) => {
              const chosen = options.find(([value]) => String(value) === event.target.value)!;
              save({ [name]: chosen[0] });
            }}
          >
            {options.map(([value, text]) => (
              <option key={value} value={String(value)}>
                {text}
              </option>
            ))}
          </select>
        </label>
      ))}
    </details>
  );
}
