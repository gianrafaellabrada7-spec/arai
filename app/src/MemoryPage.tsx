import { useEffect, useState } from "react";
import { ConfirmButton } from "./ConfirmButton";
import type { Memory } from "./types";
import { useAssistant } from "./useAssistant";

function MemoryRow({ memory }: { memory: Memory }) {
  const { core, attempt } = useAssistant();
  const [draft, setDraft] = useState<string | null>(null);
  const save = async () => {
    if (await attempt(core.call("memory.update", { id: memory.id, text: draft }))) setDraft(null);
  };
  if (draft !== null) {
    return (
      <li className="editing">
        <textarea aria-label="Edit memory" value={draft} onChange={(e) => setDraft(e.target.value)} />
        <button onClick={() => setDraft(null)}>Cancel</button>
        <button className="primary" disabled={!draft.trim()} onClick={() => void save()}>
          Save
        </button>
      </li>
    );
  }
  return (
    <li>
      <p>{memory.text}</p>
      <button onClick={() => setDraft(memory.text)}>Edit</button>
      <ConfirmButton
        label="Delete"
        confirm="Delete for good"
        onConfirm={() => void attempt(core.call("memory.delete", { id: memory.id }))}
      />
    </li>
  );
}

export function MemoryPage() {
  const { core, attempt } = useAssistant();
  const [memories, setMemories] = useState<Memory[]>([]);
  const [filter, setFilter] = useState("");
  const [text, setText] = useState("");

  useEffect(() => {
    const load = () => void attempt(core.call<Memory[]>("memory.list").then(setMemories));
    load();
    return core.on("memory.changed", load);
  }, [core, attempt]);

  const shown = memories.filter((m) => m.text.toLowerCase().includes(filter.trim().toLowerCase()));
  return (
    <section className="page">
      <h2>Memory</h2>
      <p className="lead">ARAI only remembers what you add here or approve in a chat.</p>
      <form
        className="row"
        onSubmit={async (event) => {
          event.preventDefault();
          if (await attempt(core.call("memory.add", { text }))) setText("");
        }}
      >
        <input
          aria-label="New memory"
          placeholder="Something ARAI should remember"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button className="primary" disabled={!text.trim()}>
          Remember
        </button>
      </form>
      {memories.length > 5 && (
        <input
          type="search"
          aria-label="Search memory"
          placeholder="Search memory"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      )}
      <ul className="list">
        {shown.map((memory) => (
          <MemoryRow key={memory.id} memory={memory} />
        ))}
      </ul>
      {memories.length === 0 && <p className="nothing">Nothing saved yet.</p>}
    </section>
  );
}
