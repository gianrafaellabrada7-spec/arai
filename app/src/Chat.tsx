import { Fragment, type KeyboardEvent, useEffect, useRef, useState } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { openLink } from "./shell";
import type { Approval, Message, Picture } from "./types";
import { useAssistant } from "./useAssistant";
import { TalkButton } from "./VoiceControls";

const markdownParts: Components = {
  a: ({ href, children }) => (
    <a
      href={href}
      title={href}
      onClick={(event) => {
        event.preventDefault();
        if (href) openLink(href);
      }}
    >
      {children}
    </a>
  ),
  // Loading a remote picture would tell its server something, so only its description is shown.
  img: ({ alt }) => <span>[Picture: {alt || "no description"}]</span>,
};

export function MessageView({ message }: { message: Message }) {
  return (
    <article className={`message ${message.role} ${message.status ?? "writing"}`}>
      <span className="sr-only">{message.role === "user" ? "You" : "ARAI"}</span>
      {message.role === "user" ? (
        <p className="plain">{message.text}</p>
      ) : (
        <Markdown remarkPlugins={[remarkGfm]} components={markdownParts}>
          {message.text}
        </Markdown>
      )}
      {message.status === "stopped" && message.text !== "Stopped." && <small>You stopped this reply.</small>}
      {message.brain === "local" && <small>Answered by the local model</small>}
    </article>
  );
}

function PictureView({ picture }: { picture: Picture }) {
  return (
    <figure className="seen">
      <img src={`data:image/jpeg;base64,${picture.jpeg}`} alt={`What ARAI saw on your ${picture.source}`} />
      <figcaption>What ARAI saw. It goes away with your next message.</figcaption>
    </figure>
  );
}

export function Messages() {
  const { messages, picture } = useAssistant();
  const list = useRef<HTMLDivElement>(null);
  const following = useRef(true);

  useEffect(() => {
    const element = list.current;
    if (element && following.current) element.scrollTop = element.scrollHeight;
  }, [messages, picture]);

  // The picture belongs with the question, above the answer being written.
  const last = messages.at(-1);
  const answer = picture && last?.role === "assistant" ? last : null;
  return (
    <div
      className="messages"
      ref={list}
      onScroll={({ currentTarget: e }) => {
        following.current = e.scrollHeight - e.scrollTop - e.clientHeight < 60;
      }}
    >
      {messages.map((message) => (
        <Fragment key={message.id}>
          {message === answer && picture && <PictureView picture={picture} />}
          <MessageView message={message} />
        </Fragment>
      ))}
      {!answer && picture && <PictureView picture={picture} />}
    </div>
  );
}

export function ApprovalCard({ approval }: { approval: Approval }) {
  const { core, attempt } = useAssistant();
  const [answered, setAnswered] = useState(false);
  const answer = async (choice: "once" | "always" | "denied") => {
    setAnswered(true);
    if (!(await attempt(core.call("approvals.answer", { id: approval.id, answer: choice })))) {
      setAnswered(false);
    }
  };
  return (
    <section className={`approval ${approval.level}`} role="alertdialog" aria-label={approval.title}>
      <h3>{approval.title}?</h3>
      <pre>{approval.detail}</pre>
      {approval.reason && <p>{approval.reason}</p>}
      <div className="actions">
        <button disabled={answered} onClick={() => void answer("denied")}>
          Don't allow
        </button>
        <button className="primary" disabled={answered} onClick={() => void answer("once")}>
          Allow once
        </button>
      </div>
      {approval.always_label && (
        <button className="quiet" disabled={answered} onClick={() => void answer("always")}>
          Always allow: {approval.always_label}
        </button>
      )}
    </section>
  );
}

export function Approvals() {
  const { approvals } = useAssistant();
  if (approvals.length === 0) return null;
  return (
    <div className="approvals">
      {approvals.map((approval) => (
        <ApprovalCard key={approval.id} approval={approval} />
      ))}
    </div>
  );
}

export function Notice() {
  const { notice, dismissNotice, connected, problem } = useAssistant();
  const text = connected ? notice : problem;
  if (!text) return null;
  return (
    <div className="notice" role="status">
      <span>{text}</span>
      {connected && <button onClick={dismissNotice}>Dismiss</button>}
    </div>
  );
}

export function Composer() {
  const { send, stop, busy, connected, attempt, conversationId, voice } = useAssistant();
  const [text, setText] = useState("");
  const box = useRef<HTMLTextAreaElement>(null);

  useEffect(() => box.current?.focus(), [conversationId]);

  const submit = async () => {
    const message = text.trim();
    if (!message || busy || !connected) return;
    setText("");
    // If it didn't go through, give the words back unless something new was typed.
    if (!(await attempt(send(message)))) setText((now) => now || message);
  };
  const onKey = (event: KeyboardEvent) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submit();
    }
  };

  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      <textarea
        ref={box}
        rows={1}
        value={text}
        aria-label="Message ARAI"
        placeholder="Message ARAI"
        onChange={(event) => setText(event.target.value)}
        onKeyDown={onKey}
      />
      <TalkButton />
      {busy || voice?.phase === "speaking" ? (
        <button type="button" className="stop" onClick={stop}>
          Stop
        </button>
      ) : (
        <button type="submit" className="primary" disabled={!connected || !text.trim()}>
          Send
        </button>
      )}
    </form>
  );
}
