import { useCallback, useEffect, useState } from "react";
import { chooseFolder } from "./shell";
import type { BrainName, Grant, Overview, Settings } from "./types";
import { useAssistant } from "./useAssistant";
import { VisionSettings } from "./VisionControls";
import { VoiceSettings } from "./VoiceSettings";

const MODELS = [
  ["claude-opus-5-6", "Opus 5.6: most capable, uses your limits fastest"],
  ["claude-sonnet-5-6", "Sonnet 5.6: quicker and lighter on your limits"],
  ["claude-haiku-5-5", "Haiku 5.5: fastest, for simple questions"],
] as const;

const BRAINS: [BrainName, string, string][] = [
  ["claude_plan", "Claude, on your plan", "Shares the usage limits of your Claude subscription."],
  ["claude_api", "Claude, with an API key", "Billed per use, up to the monthly cap you set."],
  ["local", "Local model", "Free and private, on your graphics card. Weaker at hard tasks."],
];

/** A text setting that saves when you leave the box or press Enter. */
function TextSetting(props: { label: string; value: string; onSave: (value: string) => void; type?: string }) {
  const [draft, setDraft] = useState(props.value);
  useEffect(() => setDraft(props.value), [props.value]);
  return (
    <label className="field">
      <span>{props.label}</span>
      <input
        type={props.type ?? "text"}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={() => draft !== props.value && props.onSave(draft)}
        onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
      />
    </label>
  );
}

function ClaudeAccount() {
  const { core, attempt } = useAssistant();
  const [status, setStatus] = useState<{ signed_in: boolean; plan: string | null; error: string | null } | null>(null);
  const check = useCallback(() => {
    setStatus(null);
    void attempt(core.call<any>("claude.status").then(setStatus));
  }, [core, attempt]);
  useEffect(check, [check]);

  let text = "Checking your Claude sign-in...";
  if (status) {
    if (status.error) text = status.error;
    else if (!status.signed_in) text = "Claude isn't signed in on this PC.";
    else text = status.plan ? `Signed in to Claude (${status.plan} plan).` : "Signed in to Claude.";
  }
  return (
    <div className="panel">
      <p>{text}</p>
      <div className="row">
        <button className={status?.signed_in ? "" : "primary"} onClick={() => void attempt(core.call("claude.sign_in"))}>
          {status?.signed_in ? "Sign in again" : "Sign in to Claude"}
        </button>
        <button onClick={check}>Check again</button>
      </div>
      <small>Claude's own window opens and finishes the sign-in. ARAI never sees your password.</small>
    </div>
  );
}

function ApiKey({ overview, refresh }: { overview: Overview; refresh: () => void }) {
  const { core, attempt } = useAssistant();
  const [key, setKey] = useState("");
  const run = async (work: Promise<unknown>) => {
    if (await attempt(work)) {
      setKey("");
      refresh();
    }
  };
  return (
    <div className="panel">
      {overview.has_api_key ? (
        <div className="row">
          <p>A key is saved in Windows Credential Manager.</p>
          <button className="danger" onClick={() => void run(core.call("api_key.delete"))}>
            Remove key
          </button>
        </div>
      ) : (
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            void run(core.call("api_key.set", { key }));
          }}
        >
          <input type="password" aria-label="Claude API key" placeholder="sk-ant-api..." autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} />
          <button className="primary" disabled={!key.trim()}>
            Save key
          </button>
        </form>
      )}
      <small>Estimated spending this month: ${overview.api_spent_usd.toFixed(2)}</small>
    </div>
  );
}

function LocalModel({ model }: { model: string }) {
  const { core, attempt } = useAssistant();
  const [status, setStatus] = useState<{ running: boolean; ready: boolean } | null>(null);
  const check = useCallback(() => {
    void attempt(core.call<any>("local.status").then(setStatus));
  }, [core, attempt]);
  useEffect(check, [check, model]);
  let text = "Checking...";
  if (status?.ready) text = "Ready to use.";
  else if (status?.running) text = `Ollama is running, but this model isn't downloaded. Run: ollama pull ${model}`;
  else if (status) text = "Ollama isn't running. Install it from ollama.com, or start it.";
  return (
    <div className="row">
      <p>{text}</p>
      <button onClick={check}>Check again</button>
    </div>
  );
}

function Permissions() {
  const { core, attempt } = useAssistant();
  const [grants, setGrants] = useState<Grant[]>([]);
  useEffect(() => {
    const load = () => void attempt(core.call<Grant[]>("grants.list").then(setGrants));
    load();
    return core.on("grants.changed", load);
  }, [core, attempt]);
  const add = async () => {
    const path = await chooseFolder();
    if (path) await attempt(core.call("grants.allow_folder", { path }));
  };
  return (
    <>
      <h3>Folders and other permissions</h3>
      <p className="lead">
        ARAI does these without asking. Add the folders it may search, read and open files from. A folder includes
        everything inside it, so choose narrow ones.
      </p>
      <ul className="list">
        {grants.map((grant) => (
          <li key={grant.key}>
            <p>{grant.label}</p>
            <button onClick={() => void attempt(core.call("grants.remove", { key: grant.key }))}>Remove</button>
          </li>
        ))}
      </ul>
      {grants.length === 0 && <p className="nothing">None. ARAI asks every time.</p>}
      <button onClick={() => void add()}>Add a folder</button>
    </>
  );
}

export function SettingsPage({ overview: initial }: { overview: Overview }) {
  const { core, attempt } = useAssistant();
  const [overview, setOverview] = useState(initial);
  useEffect(() => setOverview(initial), [initial]);
  const refresh = useCallback(() => {
    void attempt(core.call<Overview>("overview").then(setOverview));
  }, [core, attempt]);
  useEffect(refresh, [refresh]);
  const settings = overview.settings;
  const save = (changes: Partial<Settings>) => void attempt(core.call("settings.update", { changes }));

  return (
    <section className="page settings">
      <h2>Settings</h2>
      <h3>Brain</h3>
      <fieldset>
        <legend className="sr-only">Which brain ARAI uses</legend>
        {BRAINS.map(([name, title, about]) => (
          <label key={name} className="choice">
            <input type="radio" name="brain" checked={settings.brain === name} onChange={() => save({ brain: name })} />
            <span>
              <strong>{title}</strong>
              {about}
            </span>
          </label>
        ))}
      </fieldset>
      {settings.brain === "claude_plan" && <ClaudeAccount />}
      {settings.brain === "claude_api" && (
        <>
          <ApiKey overview={overview} refresh={refresh} />
          <TextSetting
            label="Monthly cap in US dollars"
            type="number"
            value={String(settings.api_monthly_cap_usd)}
            onSave={(value) => save({ api_monthly_cap_usd: Number(value) })}
          />
        </>
      )}
      {settings.brain !== "local" && (
        <>
          <label className="field">
            <span>Claude model</span>
            <select value={settings.claude_model} onChange={(e) => save({ claude_model: e.target.value })}>
              {MODELS.map(([id, text]) => (
                <option key={id} value={id}>
                  {text}
                </option>
              ))}
            </select>
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={settings.fall_back_to_local}
              onChange={(e) => save({ fall_back_to_local: e.target.checked })}
            />
            Use the local model if Claude can't be reached
          </label>
        </>
      )}
      <TextSetting label="Local model (Ollama name)" value={settings.local_model} onSave={(v) => save({ local_model: v })} />
      <LocalModel model={settings.local_model} />

      <VoiceSettings settings={settings} save={save} />
      <VisionSettings settings={settings} save={save} />

      <h3>You</h3>
      <TextSetting label="What should ARAI call you?" value={settings.user_name} onSave={(v) => save({ user_name: v })} />

      <Permissions />

      <h3>About</h3>
      <p className="lead">
        ARAI {overview.version}. Your chats, memories and log are stored in {overview.data_dir}
      </p>
      <p className="lead">Ctrl+Shift+Space shows the compact window. Ctrl+Shift+F12 stops whatever ARAI is doing and turns
        the microphone and camera off.</p>
    </section>
  );
}
