import { useEffect, useState } from "react";
import { ConfirmButton } from "./ConfirmButton";
import type { Activity } from "./types";
import { useAssistant } from "./useAssistant";

export function ActivityPage() {
  const { core, attempt } = useAssistant();
  const [entries, setEntries] = useState<Activity[]>([]);

  useEffect(() => {
    void attempt(core.call<Activity[]>("activity.list").then(setEntries));
    return core.on("activity.changed", (entry: Activity) =>
      setEntries((now) =>
        now.some((e) => e.id === entry.id) ? now.map((e) => (e.id === entry.id ? entry : e)) : [entry, ...now],
      ),
    );
  }, [core, attempt]);

  const clear = async () => {
    if (await attempt(core.call("activity.clear"))) setEntries([]);
  };
  return (
    <section className="page">
      <h2>Activity</h2>
      <p className="lead">Everything ARAI did, asked to do, or was stopped from doing.</p>
      {entries.length > 0 && (
        <ConfirmButton label="Clear activity" confirm="Clear it all for good" onConfirm={() => void clear()} />
      )}
      <ul className="list activity">
        {entries.map((entry) => (
          <li key={entry.id} className={entry.level}>
            <time dateTime={entry.created_at}>
              {new Date(entry.created_at).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}
            </time>
            <div>
              <strong>{entry.title}</strong>
              <pre>{entry.detail}</pre>
              {entry.note && <small>{entry.note}</small>}
            </div>
            <span>
              {entry.decision}, {entry.outcome}
            </span>
          </li>
        ))}
      </ul>
      {entries.length === 0 && <p className="nothing">Nothing yet.</p>}
    </section>
  );
}
