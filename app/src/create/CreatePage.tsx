import { type CSSProperties, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Composer, MessageView } from "../Chat";
import { ConfirmButton } from "../ConfirmButton";
import { useLook } from "../look";
import { stateLabel } from "../Orb";
import { useAssistant } from "../useAssistant";
import "./create.css";
import { hasCorners } from "./corners";
import { type Landmark, type Pointer, USUAL_FEEL } from "./gestures";
import { HandSettings } from "./HandSettings";
import { handColors, spaceColors } from "./looks";
import { LookSettings } from "./LookSettings";
import { type Doing, Manipulator, snapPosition, snapSize } from "./manipulate";
import {
  LARGEST,
  MORE_SHAPES,
  type Placement,
  type Shape,
  SHAPES,
  SMALLEST,
  type SpaceObject,
  type SpaceState,
  STYLES,
  tidy,
  type Vec3,
} from "./types";
import { useHands } from "./useHands";
import { type MouseTool, SpaceView } from "./view";

const TOOLS: Record<MouseTool, string> = { translate: "Move", scale: "Stretch", rotate: "Turn" };
const SIDES = ["Width", "Height", "Depth"] as const;
const PLACES = ["Across", "Up", "Forward"] as const;
/** What the sides of a shape are called, where they aren't sides. */
const COUNTED: Partial<Record<Shape, string>> = { star: "Points", gear: "Teeth", stairs: "Steps" };
/** Shapes that a hole can go through, and that show it when they are twisted. */
const FLAT = new Set<Shape>(["box", "prism", "wedge", "arch", "stairs", ...MORE_SHAPES.Flat, "custom"]);
const TURNS = ["Tip", "Spin", "Roll"] as const;
/** How long to look for hands before saying that none can be seen. */
const UNSEEN_MS = 3000;

const capital = (word: string) => word[0]!.toUpperCase() + word.slice(1);
const DOING: Record<Doing, string> = {
  idle: "Pinch an object, or close your fist on it, to take hold",
  move: "Moving. Pinch with your other hand to stretch",
  corner: "Pulling a corner",
  stretch: "Stretching",
  turn: "Turning the view",
  zoom: "Zooming",
};

/** Only the parts of a placement that really changed. */
export function placementChanges(before: Placement, after: Placement): Partial<Placement> {
  const changes: Partial<Placement> = {};
  for (const key of ["position", "size", "rotation"] as const) {
    const value = tidy(after[key]);
    if (value.some((number, i) => Math.abs(number - before[key][i]!) >= 0.05)) changes[key] = value;
  }
  return changes;
}

/** A number that is sent when you finish typing it, not at every key. */
function Measure({ label, value, onChange, least = SMALLEST, most = LARGEST }: {
  label: string;
  value: number;
  onChange: (value: number) => void;
  least?: number;
  most?: number;
}) {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  const finish = () => {
    const number = Number(text);
    if (text.trim() && number >= least && number <= most) {
      if (number !== value) onChange(number);
    } else setText(String(value));
  };
  return (
    <label className="field">
      {label}
      <input
        inputMode="decimal"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onBlur={finish}
        onKeyDown={(event) => event.key === "Enter" && finish()}
      />
    </label>
  );
}

function ShapeOptions() {
  return (
    <>
      <optgroup label="Common">
        {SHAPES.map((shape) => (
          <option key={shape} value={shape}>
            {capital(shape)}
          </option>
        ))}
      </optgroup>
      <MoreShapes />
    </>
  );
}

function MoreShapes() {
  return Object.entries(MORE_SHAPES).map(([kind, shapes]) => (
    <optgroup key={kind} label={kind}>
      {shapes.map((shape) => (
        <option key={shape} value={shape}>
          {shape === "prism" ? "Hexagon" : capital(shape)}
        </option>
      ))}
    </optgroup>
  ));
}

export interface CornerEditing {
  on: boolean;
  /** Whether a corner was touched, so it could be removed. */
  chosen: boolean;
  toggle: () => void;
  remove: () => void;
}

/** Turn it into another shape, or change how this one is made. */
function Reshape({ object, change, corners }: {
  object: SpaceObject;
  change: (changes: Partial<SpaceObject>) => void;
  corners: CornerEditing;
}) {
  const { shape, sides, top, twist, hole, drawn } = object;
  const count = shape === "box" ? 4 : sides;
  const pointed = shape === "pyramid" || shape === "cone";
  const flat = FLAT.has(shape) && !(shape === "custom" && drawn === "spin");
  if (shape === "model") return <p>Built from {object.parts.length} parts. Ask ARAI to change one of them.</p>;
  return (
    <details open>
      <summary>Shape</summary>
      <label className="field">
        Kind
        <select
          aria-label="Kind"
          value={shape}
          onChange={(event) => change({ shape: event.target.value as Shape })}
        >
          {shape === "custom" && <option value="custom">Your own</option>}
          <ShapeOptions />
        </select>
      </label>
      <div className="sides">
        {count !== null && (
          <Measure
            label={COUNTED[shape] ?? "Sides"}
            value={count}
            least={shape === "stairs" ? 2 : 3}
            most={32}
            onChange={(value) => change({ sides: Math.round(value) })}
          />
        )}
        <Measure
          label="Top %"
          value={pointed ? 0 : Math.round(top * 100)}
          least={0}
          most={100}
          onChange={(value) => change({ top: value / 100 })}
        />
        {(flat || shape === "pyramid") && (
          <Measure label="Twist °" value={twist} least={-1080} most={1080} onChange={(value) => change({ twist: value })} />
        )}
        {flat && (
          <Measure
            label="Hole %"
            value={Math.round(hole * 100)}
            least={0}
            most={95}
            onChange={(value) => change({ hole: value / 100 })}
          />
        )}
      </div>
      {hasCorners(object) && (
        <div className="row">
          <button aria-pressed={corners.on} onClick={corners.toggle}>
            {corners.on ? "Done" : "Edit corners"}
          </button>
          {corners.on && (
            <button disabled={!corners.chosen} onClick={corners.remove}>
              Remove corner
            </button>
          )}
        </div>
      )}
      {corners.on && <p>Pull a dot to move that corner. Pull a small dot to add one.</p>}
    </details>
  );
}

function Inspector({ object, change, duplicate, remove, corners }: {
  object: SpaceObject;
  corners: CornerEditing;
  change: (changes: Partial<SpaceObject>) => void;
  duplicate: () => void;
  remove: () => void;
}) {
  const [name, setName] = useState(object.name);
  const [color, setColor] = useState(object.color);
  const picker = useRef<HTMLInputElement>(null);
  useEffect(() => setName(object.name), [object.name]);
  useEffect(() => setColor(object.color), [object.color]);
  // React reports every colour passed over. The browser's own event comes once, at the end.
  const latest = useRef(change);
  latest.current = change;
  useEffect(() => {
    const input = picker.current!;
    const chosen = () => latest.current({ color: input.value });
    input.addEventListener("change", chosen);
    return () => input.removeEventListener("change", chosen);
  }, []);
  const half = object.size[1] / 2;
  const resting: Vec3 = [object.position[0], object.position[1] - half, object.position[2]];
  const rename = () => {
    if (name.trim() && name.trim() !== object.name) change({ name: name.trim() });
    else setName(object.name);
  };
  return (
    <section className="inspector" aria-label="Selected object">
      <label className="field">
        Name
        <input
          value={name}
          maxLength={60}
          onChange={(event) => setName(event.target.value)}
          onBlur={rename}
          onKeyDown={(event) => event.key === "Enter" && rename()}
        />
      </label>
      <p>Size in cm</p>
      <div className="sides">
        {SIDES.map((label, side) => (
          <Measure
            key={label}
            label={label}
            value={object.size[side]!}
            onChange={(value) => change({ size: object.size.map((old, i) => (i === side ? value : old)) as Vec3 })}
          />
        ))}
      </div>
      <Reshape object={object} change={change} corners={corners} />
      <label className="field">
        Look
        <select value={object.style} onChange={(event) => change({ style: event.target.value as SpaceObject["style"] })}>
          {STYLES.map((style) => (
            <option key={style} value={style}>
              {capital(style)}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        Colour
        <input ref={picker} type="color" value={color} onChange={(event) => setColor(event.target.value)} />
      </label>
      <details>
        <summary>Place and turn</summary>
        <p>Place in cm</p>
        <div className="sides">
          {PLACES.map((label, axis) => (
            <Measure
              key={label}
              label={label}
              least={-1000}
              value={tidy(resting)[axis]!}
              onChange={(value) => {
                const [x, bottom, z] = resting.map((old, i) => (i === axis ? value : old)) as Vec3;
                change({ position: [x, bottom + half, z] });
              }}
            />
          ))}
        </div>
        <p>Turn in degrees</p>
        <div className="sides">
          {TURNS.map((label, axis) => (
            <Measure
              key={label}
              label={label}
              least={-360}
              most={360}
              value={tidy(object.rotation)[axis]!}
              onChange={(value) =>
                change({ rotation: object.rotation.map((old, i) => (i === axis ? value : old)) as Vec3 })
              }
            />
          ))}
        </div>
      </details>
      <div className="row">
        <button onClick={duplicate}>Duplicate</button>
        <button className="danger" onClick={remove}>
          Remove
        </button>
      </div>
    </section>
  );
}

interface CreatePageProps {
  /** "Start" or "stop following my hands", said instead of pressed. */
  handsRequest: "start" | "stop" | null;
  onHandsAnswered: () => void;
}

export default function CreatePage({ handsRequest, onHandsAnswered }: CreatePageProps) {
  const { core, attempt, connected, messages, state, detail, overview } = useAssistant();
  const [space, setSpace] = useState<SpaceState | null>(null);
  const [tool, setTool] = useState<MouseTool>("translate");
  const [doing, setDoing] = useState<Doing>("idle");
  const [editing, setEditing] = useState(false);
  const [corner, setCorner] = useState(false);
  const [failure, setFailure] = useState("");
  const [unseen, setUnseen] = useState(false);
  const lastSeen = useRef(0);
  const canvas = useRef<HTMLCanvasElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const drawing = useRef<HTMLCanvasElement>(null);
  const cursors = useRef<HTMLDivElement>(null);
  const bigHands = useRef<HTMLCanvasElement>(null);
  const readout = useRef<HTMLParagraphElement>(null);
  const view = useRef<SpaceView | null>(null);
  const hands = useRef<Manipulator | null>(null);
  const latest = useRef<SpaceState | null>(null);
  const feel = useRef(USUAL_FEEL);
  feel.current = overview?.settings ?? USUAL_FEEL;
  const step = useRef(0);
  step.current = overview?.settings.snap_cm ?? 0;

  const run = useCallback(
    (method: string, params: Record<string, unknown> = {}) => attempt(core.call(method, params)),
    [core, attempt],
  );

  useEffect(() => {
    const show = () => latest.current && view.current?.show(latest.current.objects, latest.current.selected);
    const moved = async (id: number, before: Placement, after: Placement) => {
      const changes = placementChanges(before, after);
      if (Object.keys(changes).length > 0) await run("create.update", { id, changes });
      if (readout.current) readout.current.textContent = "";
      show(); // Whatever Core settled on, also when the change was refused.
    };
    let made: SpaceView;
    try {
      made = new SpaceView(canvas.current!, {
        onSelect: (id) => void run("create.select", { id }),
        onPreview: (id, { size }) => {
          const name = latest.current?.objects.find((object) => object.id === id)?.name ?? "";
          if (readout.current) readout.current.textContent = `${name}  ${tidy(size).join(" × ")} cm`;
        },
        onReshaped: async (id, outline, drawn) => {
          await run("create.reshape", { id, outline, drawn });
          show(); // Whatever Core settled on, also when the outline was refused.
        },
        onCorner: (index) => setCorner(index !== null),
        onMoved: (id, before, after) => {
          // The mouse handles move freely, and settle on whole steps when let go.
          const { position, size } = placementChanges(before, after);
          let settled = size ? snapSize(before, after, step.current) : after;
          if (position && !size) settled = snapPosition(settled, step.current);
          void moved(id, before, settled);
        },
      });
    } catch {
      setFailure("3D drawing isn't available on this PC. Updating the graphics driver usually fixes that.");
      return;
    }
    view.current = made;
    hands.current = new Manipulator(
      made,
      (id) => {
        made.hold(id);
        void run("create.select", { id });
      },
      (id, before, after) => {
        made.hold(null);
        void moved(id, before, after);
      },
      () => step.current,
    );
    let first = true;
    const receive = (fresh: SpaceState) => {
      latest.current = fresh;
      setSpace(fresh);
      show();
      const lost = fresh.by === "arai" && fresh.selected !== null && !made.canSee(fresh.selected);
      if (lost || (first && fresh.objects.length > 0)) made.showEverything();
      first = false;
    };
    const load = () => void attempt(core.call<SpaceState>("create.state").then(receive));
    const stops = [core.on("create.changed", receive), core.on("ready", load)];
    load();
    return () => {
      stops.forEach((stop) => stop());
      hands.current?.release();
      hands.current = null;
      view.current = null;
      made.dispose();
    };
  }, [core, attempt, run]);

  const { look, palette, change: changeLook } = useLook();
  const paint = useRef({ colors: ["", ""] as [string, string], look });
  paint.current = { colors: handColors(look, palette), look };
  const firstColor = useRef("");
  firstColor.current = paint.current.colors[0];

  const follow = useCallback((pointers: Pointer[], found: Landmark[][], drawer: typeof import("./hands") | null) => {
    const manipulator = hands.current;
    if (!manipulator || !view.current) return;
    if (pointers.length === 0) manipulator.release();
    else manipulator.update(pointers);
    setDoing(manipulator.doing);
    if (pointers.length > 0) lastSeen.current = performance.now();
    setUnseen(performance.now() - lastSeen.current > UNSEEN_MS);
    const free = manipulator.doing === "idle" ? pointers[0] : undefined;
    view.current.hover(free ? view.current.pick(free) : null);
    const marks = cursors.current?.children ?? [];
    // The hand seen first keeps the first color, whatever order they are found in.
    const oldest = Math.min(...pointers.map((pointer) => pointer.id));
    const colorOf = (pointer: Pointer) => paint.current.colors[pointer.id === oldest ? 0 : 1];
    for (let i = 0; i < marks.length; i++) {
      const mark = marks[i] as HTMLElement;
      const pointer = pointers[i];
      mark.hidden = !pointer;
      if (!pointer) continue;
      mark.style.left = `${pointer.x * 100}%`;
      mark.style.top = `${pointer.y * 100}%`;
      mark.classList.toggle("pinching", pointer.pinching);
      mark.style.color = colorOf(pointer);
    }
    const sheet = bigHands.current;
    if (!sheet) return;
    const { hand_marker, hand_size } = paint.current.look;
    const shown = hand_marker === "hand" ? found : [];
    const picture = video.current;
    if (drawer) drawer.drawBigHands(sheet, pointers, shown, colorOf, hand_size, (picture?.videoWidth || 16) / (picture?.videoHeight || 9));
    else sheet.getContext("2d")?.clearRect(0, 0, sheet.width, sheet.height);
  }, []);
  const { status, problem, start, stop } = useHands(video, drawing, follow, feel, firstColor);
  useEffect(() => {
    lastSeen.current = performance.now();
    setUnseen(false);
  }, [status]);

  useEffect(() => {
    if (!handsRequest) return;
    if (handsRequest === "start") void start();
    else stop();
    onHandsAnswered(); // Each request counts once, so coming back here never opens the camera.
  }, [handsRequest, onHandsAnswered, start, stop]);

  useEffect(() => view.current?.setMouseTool(tool), [tool]);
  const colors = useMemo(() => spaceColors(look, palette), [look, palette]);
  useEffect(() => view.current?.setColors(colors), [colors]);
  useEffect(() => view.current?.showHandles(status !== "on"), [status]);

  const selected = space?.objects.find((object) => object.id === space.selected);
  const selectedId = selected?.id;
  useEffect(() => setEditing(false), [selectedId]);
  useEffect(() => view.current?.editCorners(editing && selectedId !== undefined ? selectedId : null), [editing, selectedId]);
  const snap = overview?.settings.snap_cm ?? 0;
  useEffect(() => view.current?.setStep(snap), [snap]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.target as HTMLElement).closest?.("input, textarea, select")) return;
      const key = event.key.toLowerCase();
      if (event.ctrlKey && key === "z") void run(event.shiftKey ? "create.redo" : "create.undo");
      else if (event.ctrlKey && key === "y") void run("create.redo");
      else if (key === "escape" && editing) setEditing(false);
      else if (key === "delete" && editing) view.current?.removeCorner();
      else if (key === "delete" && selectedId !== undefined) void run("create.remove", { id: selectedId });
      else return;
      event.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [run, selectedId, editing]);

  const reply = messages.at(-1);
  return (
    <div className="create">
      <div className="space" style={{ "--on-space": colors.marked, "--hand-size": look.hand_size } as CSSProperties}>
        <canvas ref={canvas} aria-label="3D space" />
        <canvas ref={bigHands} className="big-hands" aria-hidden="true" />
        <div className="cursors" data-marker={look.hand_marker} ref={cursors} aria-hidden="true">
          <i hidden />
          <i hidden />
        </div>
        <p className="readout" ref={readout} />
        {failure && <p className="empty-space problem">{failure}</p>}
        {!failure && space?.objects.length === 0 && (
          <p className="empty-space">Ask ARAI for something, such as “create a box 20 cm wide”, or add a shape.</p>
        )}

        <div className="tools">
          <div className="group" role="group" aria-label="Add a shape">
            {SHAPES.map((shape) => (
              <button key={shape} disabled={!connected} onClick={() => void run("create.add", { shape })}>
                {capital(shape)}
              </button>
            ))}
            <select
              aria-label="More shapes"
              value=""
              disabled={!connected}
              onChange={(event) => void run("create.add", { shape: event.target.value as Shape })}
            >
              <option value="" hidden>
                More
              </option>
              <MoreShapes />
            </select>
          </div>
          <div className="group" role="group" aria-label="What dragging the handles does">
            {(Object.keys(TOOLS) as MouseTool[]).map((name) => (
              <button key={name} aria-pressed={tool === name} onClick={() => setTool(name)}>
                {TOOLS[name]}
              </button>
            ))}
          </div>
          <div className="group">
            <button disabled={!space?.can_undo} onClick={() => void run("create.undo")}>
              Undo
            </button>
            <button disabled={!space?.can_redo} onClick={() => void run("create.redo")}>
              Redo
            </button>
            <button onClick={() => view.current?.showEverything()}>See everything</button>
            {space && space.objects.length > 0 && (
              <ConfirmButton label="Clear" confirm="Remove everything" onConfirm={() => void run("create.clear")} />
            )}
          </div>
        </div>

        {selected && (
          <Inspector
            key={selected.id}
            object={selected}
            change={(changes) => void run("create.update", { id: selected.id, changes })}
            duplicate={() => void run("create.duplicate", { id: selected.id })}
            remove={() => void run("create.remove", { id: selected.id })}
            corners={{
              on: editing,
              chosen: corner,
              toggle: () => setEditing(!editing),
              remove: () => view.current?.removeCorner(),
            }}
          />
        )}

        <section className={`hands ${status}`} aria-label="Hand control">
          <div className="picture" hidden={status !== "on"}>
            <video
              ref={video}
              muted
              playsInline
              onLoadedMetadata={({ currentTarget: { parentElement, videoWidth, videoHeight } }) => {
                parentElement!.style.aspectRatio = `${videoWidth} / ${videoHeight}`;
              }}
            />
            <canvas ref={drawing} width={320} height={240} />
          </div>
          {status === "on" && !unseen && <p aria-live="polite">{DOING[doing]}</p>}
          {status === "on" && unseen && (
            <p className="problem" aria-live="polite">
              I can't see your hands. Show a whole hand to the camera, about an arm's length away. A light in front of
              you helps more than one behind you.
            </p>
          )}
          {status === "on" && !unseen && doing === "idle" && (
            <ul>
              <li>One hand moves an object</li>
              <li>Two hands stretch it: sideways, up, or diagonally for every side</li>
              <li>Pinch empty space to turn the view, or with both hands to zoom</li>
            </ul>
          )}
          {problem && <p className="problem">{problem}</p>}
          {overview && status !== "starting" && (
            <>
              <HandSettings
                settings={overview.settings}
                save={(changes) => void run("settings.update", { changes })}
              />
              <LookSettings look={look} palette={palette} change={changeLook} />
            </>
          )}
          {status === "off" ? (
            <button className="primary" disabled={!connected || Boolean(failure)} onClick={() => void start()}>
              Use my hands
            </button>
          ) : (
            <button onClick={() => stop()}>{status === "starting" ? "Starting. Cancel" : "Stop using hands"}</button>
          )}
        </section>
      </div>
      <div className="talk-bar">
        {reply?.role === "assistant" ? <MessageView message={reply} /> : <p>{stateLabel(state, detail)}</p>}
        <Composer />
      </div>
    </div>
  );
}
