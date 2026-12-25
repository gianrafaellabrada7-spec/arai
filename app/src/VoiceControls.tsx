import { useRef } from "react";
import { useAssistant } from "./useAssistant";

/** Hold to talk, or press briefly and ARAI listens until you stop. */
export function TalkButton() {
  const { core, attempt, voice, overview, connected } = useAssistant();
  const down = useRef(false);
  if (!overview?.settings.voice_enabled || !voice) return null;

  const press = () => {
    if (down.current) return;
    down.current = true;
    void attempt(core.call("voice.press"));
  };
  const release = () => {
    if (!down.current) return;
    down.current = false;
    void attempt(core.call("voice.release"));
  };
  const listening = voice.phase === "listening";
  const talk = (
    <button
      type="button"
      className={`talk ${listening ? "listening" : ""}`}
      disabled={!connected || voice.phase === "loading" || voice.phase === "off"}
      title="Hold to talk, or press once and speak"
      onPointerDown={(event) => {
        if (event.button !== 0) return;
        event.currentTarget.setPointerCapture(event.pointerId);
        press();
      }}
      onPointerUp={release}
      onPointerCancel={release}
      onKeyDown={(event) => {
        if (event.key === " " || event.key === "Enter") {
          event.preventDefault();
          press();
        }
      }}
      onKeyUp={(event) => (event.key === " " || event.key === "Enter") && release()}
      onBlur={release}
    >
      {listening ? "Listening" : "Talk"}
    </button>
  );
  if (!voice.conversing) return talk;
  return (
    <>
      {talk}
      <button type="button" title="End the conversation" onClick={() => void attempt(core.call("voice.end"))}>
        End
      </button>
    </>
  );
}

/** Says whether the microphone is really open, and closes it. */
export function MicrophoneStatus() {
  const { core, attempt, voice, overview } = useAssistant();
  if (!voice || !overview?.settings.voice_enabled) return <span>Off</span>;
  const mute = (on: boolean) => void attempt(core.call("voice.mute", { on }));
  if (voice.mic_open) {
    return (
      <span className="mic open">
        {voice.conversing
          ? "On, in a conversation"
          : voice.phase === "listening"
            ? "On, listening to you"
            : "On, waiting for “Hey ARAI”"}
        <button onClick={() => mute(true)}>Turn off</button>
      </span>
    );
  }
  if (voice.phase === "loading") return <span>Starting voice</span>;
  if (voice.muted && overview.settings.wake_word) {
    return (
      <span className="mic">
        Off
        <button onClick={() => mute(false)}>Turn on</button>
      </span>
    );
  }
  return <span>Off until you talk</span>;
}
