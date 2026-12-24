import { useEffect, useState } from "react";
import { ConfirmButton } from "./ConfirmButton";
import { HearingCheck } from "./HearingCheck";
import type { Settings } from "./types";
import { useAssistant } from "./useAssistant";

const VOICES = [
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

/** Windows only names the microphones after one has been allowed. */
function useMicrophones(open: boolean): MediaDeviceInfo[] {
  const [found, setFound] = useState<MediaDeviceInfo[]>([]);
  useEffect(() => {
    const devices = navigator.mediaDevices;
    if (!devices) return;
    const look = () =>
      void devices.enumerateDevices().then((all) =>
        setFound(all.filter((d) => d.kind === "audioinput" && d.deviceId && d.deviceId !== "communications" && d.label)),
      );
    look();
    devices.addEventListener("devicechange", look);
    return () => devices.removeEventListener("devicechange", look);
  }, [open]);
  return found;
}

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
        {voice.total_mb} MB, and about 2 GB of memory while voice is on.
      </p>
      <div className="row">
        <button className="primary" onClick={() => void attempt(core.call("voice.install"))}>
          {voice.installed_mb > 0 ? "Continue the download" : "Download voice"}
        </button>
      </div>
    </div>
  );
}

export function VoiceSettings({ settings, save }: { settings: Settings; save: (changes: Partial<Settings>) => void }) {
  const { core, attempt, voice } = useAssistant();
  const [checking, setChecking] = useState(false);
  const microphones = useMicrophones(voice?.mic_open ?? false);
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
              <label className="field">
                <span>ARAI's voice</span>
                <select value={settings.voice_name} onChange={(e) => save({ voice_name: e.target.value })}>
                  {VOICES.map(([id, name]) => (
                    <option key={id} value={id}>
                      {name}
                    </option>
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
