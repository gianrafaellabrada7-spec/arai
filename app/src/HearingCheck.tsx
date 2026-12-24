import { useEffect, useState } from "react";
import { PHRASES, wordMistakes, words } from "./hearing";
import { useAssistant } from "./useAssistant";

interface Result {
  phrase: string;
  heard: string;
  mistakes: number;
}

/** Say known phrases and see how much ARAI gets right. Nothing here is sent to the brain. */
export function HearingCheck({ onClose }: { onClose: () => void }) {
  const { core, attempt, voice } = useAssistant();
  const [results, setResults] = useState<Result[]>([]);
  const phrase = PHRASES[results.length];

  useEffect(
    () =>
      core.on("voice.written", ({ text }) =>
        setResults((now) => {
          const said = PHRASES[now.length];
          return text && said ? [...now, { phrase: said, heard: text, mistakes: wordMistakes(said, text) }] : now;
        }),
      ),
    [core],
  );

  const total = results.reduce((sum, r) => sum + words(r.phrase).length, 0);
  const wrong = results.reduce((sum, r) => sum + r.mistakes, 0);
  const right = total ? Math.max(0, Math.round((1 - wrong / total) * 100)) : 0;
  const listen = async () => {
    // A press and a release: ARAI listens until you stop.
    if (await attempt(core.call("voice.press", { check: true }))) await attempt(core.call("voice.release"));
  };
  const phase = voice?.phase;
  return (
    <div className="panel">
      {phrase ? (
        <>
          <p>
            Say this, the way you normally talk ({results.length + 1} of {PHRASES.length}):
          </p>
          <p className="phrase">{phrase}</p>
        </>
      ) : (
        <p>That's all of them.</p>
      )}
      {results.length > 0 && (
        <p>
          <strong>{right}% of words right</strong> in {results.length} {results.length === 1 ? "phrase" : "phrases"}
        </p>
      )}
      <div className="row">
        {phrase && (
          <button className="primary" disabled={phase !== "ready"} onClick={() => void listen()}>
            {phase === "listening" ? "Listening" : phase === "transcribing" ? "Writing it down" : "Say it"}
          </button>
        )}
        {results.length > 0 && <button onClick={() => setResults((now) => now.slice(0, -1))}>Redo the last one</button>}
        <button onClick={onClose}>Close</button>
      </div>
      <ul className="list">
        {results
          .filter((r) => r.mistakes > 0)
          .reverse()
          .map((r) => (
            <li key={r.phrase}>
              <p>
                {r.phrase}
                <small>Heard: {r.heard}</small>
              </p>
            </li>
          ))}
      </ul>
    </div>
  );
}
