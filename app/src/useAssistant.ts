/** Live state shared by both windows. */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { CoreConnection } from "./core";
import { coreAddress, needAttention, onShellEvent } from "./shell";
import type { Approval, AssistantState, Conversation, Message, Overview } from "./types";

export interface Assistant {
  core: CoreConnection;
  connected: boolean;
  problem: string;
  overview: Overview | null;
  state: AssistantState;
  detail: string;
  approvals: Approval[];
  conversations: Conversation[];
  conversationId: string | null;
  messages: Message[];
  notice: string;
  busy: boolean;
  dismissNotice: () => void;
  openConversation: (id: string | null) => Promise<void>;
  send: (text: string) => Promise<void>;
  /** Run a request and show its error, if any. Returns whether it worked. */
  attempt: (work: Promise<unknown>) => Promise<boolean>;
  stop: () => void;
}

export const AssistantContext = createContext<Assistant | null>(null);

export function useAssistant(): Assistant {
  const assistant = useContext(AssistantContext);
  if (!assistant) throw new Error("useAssistant needs an AssistantContext above it.");
  return assistant;
}

/** Add a message, or replace the partly written one with the same id. */
export function withMessage(messages: Message[], message: Message): Message[] {
  const known = messages.some((m) => m.id === message.id);
  return known ? messages.map((m) => (m.id === message.id ? message : m)) : [...messages, message];
}

export function withDelta(messages: Message[], delta: Message): Message[] {
  const current = messages.find((m) => m.id === delta.id);
  const text = (current?.text ?? "") + delta.text;
  return withMessage(messages, { ...delta, role: "assistant", text });
}

export function useAssistantConnection(find = coreAddress): Assistant {
  const core = useMemo(() => new CoreConnection(find), [find]);
  const [connected, setConnected] = useState(false);
  const [problem, setProblem] = useState("");
  const [overview, setOverview] = useState<Overview | null>(null);
  const [status, setStatus] = useState<Overview["state"]>({ state: "idle", detail: "" });
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  // The chat and its messages change together, so a late event can't land in the wrong chat.
  const [chat, setChat] = useState<{ id: string | null; messages: Message[] }>({
    id: null,
    messages: [],
  });
  const [notice, setNotice] = useState("");

  const attempt = useCallback(async (work: Promise<unknown>) => {
    try {
      await work;
      return true;
    } catch (error) {
      setNotice((error as Error).message);
      return false;
    }
  }, []);

  useEffect(() => {
    const loadConversations = () =>
      attempt(core.call<Conversation[]>("conversations.list").then(setConversations));
    const loadOverview = () =>
      core.call<Overview>("overview").then((fresh) => {
        setOverview(fresh);
        setStatus(fresh.state);
        setApprovals(fresh.approvals);
        return fresh;
      });
    const update = (change: (messages: Message[]) => Message[], id: string) =>
      setChat((now) => (now.id === id ? { id, messages: change(now.messages) } : now));

    const stops = [
      core.on("ready", () => {
        setConnected(true);
        setProblem("");
        void attempt(loadOverview());
        void loadConversations();
      }),
      core.on("lost", ({ reason }) => {
        setConnected(false);
        setProblem(reason);
        setApprovals([]);
      }),
      core.on("state.changed", setStatus),
      core.on("message.added", (m: Message) =>
        update((list) => withMessage(list, m), m.conversation_id),
      ),
      core.on("message.delta", (m: Message) =>
        update((list) => withDelta(list, m), m.conversation_id),
      ),
      core.on("conversations.changed", loadConversations),
      core.on("settings.changed", () => void attempt(loadOverview())),
      core.on("notice", ({ text }) => setNotice(text)),
      core.on("approval.requested", (request: Approval) => {
        setApprovals((list) => [...list.filter((a) => a.id !== request.id), request]);
        needAttention();
      }),
      core.on("approval.resolved", ({ id }) =>
        setApprovals((list) => list.filter((a) => a.id !== id)),
      ),
      onShellEvent("stop-everything", () => void attempt(core.call("chat.stop"))),
    ];
    core.open();
    return () => {
      stops.forEach((stop) => stop());
      core.close();
    };
  }, [core, attempt]);

  const openConversation = useCallback(
    async (id: string | null) => {
      if (id === null) {
        setChat({ id: null, messages: [] });
        return;
      }
      await attempt(
        (async () => {
          const messages = await core.call<Message[]>("conversations.messages", { id });
          const { active } = await core.call<Overview>("overview");
          setChat({
            id,
            messages: active?.conversation_id === id ? withMessage(messages, active) : messages,
          });
        })(),
      );
    },
    [core, attempt],
  );

  const send = useCallback(
    async (text: string) => {
      const sent = await core.call<{ conversation_id: string }>("chat.send", {
        text,
        conversation_id: chat.id,
      });
      if (sent.conversation_id !== chat.id) await openConversation(sent.conversation_id);
    },
    [core, chat.id, openConversation],
  );

  const starting = { state: "processing", detail: "Starting" } as const;
  const waiting = { state: "processing", detail: "Waiting for your answer" } as const;
  const live = approvals.length > 0 ? waiting : status;
  const shown = connected ? live : problem ? { state: "error" as const, detail: "" } : starting;

  return {
    core,
    connected,
    problem,
    overview,
    state: shown.state,
    detail: shown.detail,
    approvals,
    conversations,
    conversationId: chat.id,
    messages: chat.messages,
    notice,
    busy: connected && ["processing", "replying", "executing"].includes(status.state),
    dismissNotice: () => setNotice(""),
    openConversation,
    send,
    attempt,
    stop: () => void attempt(core.call("chat.stop")),
  };
}
