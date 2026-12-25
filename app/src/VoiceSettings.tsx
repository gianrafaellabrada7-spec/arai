import { useState } from "react";
import { ConfirmButton } from "./ConfirmButton";
import { useDevices } from "./devices";
import { HearingCheck } from "./HearingCheck";
import type { Settings } from "./types";
import { useAssistant } from "./useAssistant";

const NATURAL = [
  ["st_m2", "Atlas: deep and calm"],
  ["st_m3", "Marcus: polished and sure"],
  ["st_m5", "Elio: warm and soft"],
  ["st_m4", "Theo: gentle and young"],
  ["st_m1", "Dante: lively"],
  ["st_f1", "Vera: calm and low"],
  ["st_f5", "Lena: kind and gentle"],
  ["st_f3", "Nora: clear, like a newsreader"],
  ["st_f4", "Iris: crisp and confident"],
  ["st_f2", "Mia: bright and cheerful"],
] as const;

const BRITISH_AND_AMERICAN = [
  ["bm_george", "George, British"],
  ["bm_fable", "Fable, British"],
  ["bm_lewis", "Lewis, British"],
  ["bm_daniel", "Daniel, British"],
  ["bf_emma", "Emma, British"],
  ["bf_isabella", "Isabella, British"],
  ["am_michael", "Michael, American"],
  ["am_fenrir", "Fenrir, American"],
  ["af_heart", "Heart, American"],
  ["af_bella", "Bella, American"],
] as const;

function Download() {
  const { core, attempt, voice } = useAssistant();
  if (!voice) return null;
  if (voice.installing) {
    const done = voice.installed_mb >= voice.total_mb;
    return (
      <div className="panel">
        <progress max={voice.total_mb} value={voice.installed_mb} aria-label="Voice download" />
        <div className="row">
          <p>
            {voice.installed_mb} of {voice.total_mb} MB{done ? ", finishing" : ""}
          </p>
          <button onClick={() => void attempt(core.call("voice.cancel_install"))}>Pause</button>
        </div>
      </div>
    );
  }
  return (
    <div className="panel">
      <p>
        ARAI understands and speaks on this PC, so your voice never leaves it. This needs a one-time download of{" "}
        {voice.total_mb} MB, and about 3 GB of memory while voice is on.
      </p>
      <div className="row">
        <button className="primary" onClick={() => void attempt(core.call("voice.install"))}>
          {voice.installed_mb > 0 ? "Continue the download" : "Download voice"}
        </button>
      </div>
    </div>
  );
}

/** Shows where the wait goes, so it is clear what to change. */
function LastAnswer() {
  const { voice } = useAssistant();
  const { understand, think, speak } = voice?.last_timing ?? {};
  if (understand === undefined || think === undefined || speak === undefined) return null;
  return (
    <p className="lead">
      Your last spoken answer started after {(understand + think + speak).toFixed(1)} s: {understand.toFixed(1)} s to
      write down what you said, {think.toFixed(1)} s for the brain, and {speak.toFixed(1)} s to make the voice.
    </p>
  );
}

export function VoiceSettings({ settings, save }: { settings: Settings; save: (changes: Partial<Settings>) => void }) {
  const { core, attempt, voice } = useAssistant();
  const [checking, setChecking] = useState(false);
  const microphones = useDevices("audioinput", voice?.mic_open ?? false);
  if (!voice) return null;
  return (
    <>
      <h3>Voice</h3>
      {voice.problem && <p className="problem">{voice.problem}</p>}
      {!voice.installed ? (
        <Download />
      ) : (
        <>
          <label className="check">
            <input
              type="checkbox"
              checked={settings.voice_enabled}
              disabled={voice.phase === "loading"}
              onChange={(e) => save({ voice_enabled: e.target.checked })}
            />
            <span>
              <strong>{voice.phase === "loading" ? "Starting voice..." : "Use voice"}</strong>
              Hold Ctrl+Alt+A and talk, or tap it and ARAI listens until you stop.
            </span>
          </label>
          {settings.voice_enabled && (
            <>
              <label className="check">
                <input type="checkbox" checked={settings.wake_word} onChange={(e) => save({ wake_word: e.target.checked })} />
                <span>
                  <strong>Answer to “Hey ARAI”</strong>
                  Keeps the microphone open. What it hears stays on this PC and is thrown away, unless you say the name.
                </span>
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={settings.keep_talking}
                  onChange={(e) => save({ keep_talking: e.target.checked })}
                />
                <span>
                  <strong>Keep the conversation going</strong>
                  ARAI listens again after every reply, so you press Talk only once. End it by saying “goodbye”, pressing
                  End, or after 5 quiet minutes. Until then ARAI answers whatever it hears, other people included.
                </span>
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={settings.voice_interrupt}
                  onChange={(e) => save({ voice_interrupt: e.target.checked })}
                />
                <span>
                  <strong>Stop talking when I speak</strong>
                  Opens the microphone while ARAI speaks. Turn this off if ARAI interrupts itself.
                </span>
              </label>
              <label className="field">
                <span>I speak</span>
                <select
                  value={settings.voice_language}
                  onChange={(e) => save({ voice_language: e.target.value as Settings["voice_language"] })}
                >
                  <option value="tl">English, Filipino or Taglish</option>
                  <option value="en">Only English</option>
                </select>
              </label>
              {microphones.length > 0 && (
                <label className="field">
                  <span>Microphone</span>
                  <select value={settings.microphone_id} onChange={(e) => save({ microphone_id: e.target.value })}>
                    <option value="">Windows default</option>
                    {microphones
                      .filter((m) => m.deviceId !== "default")
                      .map((m) => (
                        <option key={m.deviceId} value={m.deviceId}>
                          {m.label}
                        </option>
                      ))}
                  </select>
                </label>
              )}
              {settings.brain !== "local" && (
                <label className="field">
                  <span>Claude model for spoken questions</span>
                  <select value={settings.spoken_model} onChange={(e) => save({ spoken_model: e.target.value })}>
                    <option value="claude-haiku-5-5">Haiku 5.5: fastest</option>
                    <option value="claude-sonnet-5-6">Sonnet 5.6: quick</option>
                    <option value="">The same as for typing</option>
                  </select>
                </label>
              )}
              <LastAnswer />
              <label className="field">
                <span>ARAI's voice</span>
                <select value={settings.voice_name} onChange={(e) => save({ voice_name: e.target.value })}>
                  {(
                    [
                      ["More natural", NATURAL],
                      ["British and American", BRITISH_AND_AMERICAN],
                    ] as const
                  ).map(([group, voices]) => (
                    <optgroup key={group} label={group}>
                      {voices.map(([id, name]) => (
                        <option key={id} value={id}>
                          {name}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Speaking speed: {settings.voice_speed.toFixed(1)}×</span>
                <input
                  type="range"
                  min="0.7"
                  max="1.4"
                  step="0.1"
                  value={settings.voice_speed}
                  onChange={(e) => save({ voice_speed: Number(e.target.value) })}
                />
              </label>
              <div className="row">
                <button disabled={voice.phase !== "ready"} onClick={() => void attempt(core.call("voice.preview"))}>
                  Hear this voice
                </button>
                {!checking && <button onClick={() => setChecking(true)}>Check how well ARAI hears you</button>}
              </div>
              {checking && <HearingCheck onClose={() => setChecking(false)} />}
            </>
          )}
          {!settings.voice_enabled && (
            <ConfirmButton
              label="Delete the voice files"
              confirm="Delete, and download again later"
              onConfirm={() => void attempt(core.call("voice.remove"))}
            />
          )}
        </>
      )}
    </>
  );
}
