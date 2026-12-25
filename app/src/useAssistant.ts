/** Live state shared by both windows. */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { runAudio } from "./audio";
import { runCamera } from "./camera";
import { CoreConnection } from "./core";
import { coreAddress, leaveOutOfPictures, needAttention, onShellEvent, windowName } from "./shell";
import type { Approval, AssistantState, CameraStatus, Conversation, Message, Overview, Picture, VoiceStatus } from "./types";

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
  voice: VoiceStatus | null;
  camera: CameraStatus;
  picture: Picture | null;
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

/** What voice is doing, when that says more than what the brain is doing. */
export function voiceState(voice: VoiceStatus | null): Overview["state"] | null {
  switch (voice?.phase) {
    case "listening":
      return { state: "listening", detail: "" };
    case "transcribing":
      return { state: "processing", detail: "" };
    case "speaking":
      return { state: "replying", detail: "Speaking" };
    default:
      return null;
  }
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
  const [voice, setVoice] = useState<VoiceStatus | null>(null);
  const [camera, setCamera] = useState<CameraStatus>({ open: false, uses: [] });
  const [picture, setPicture] = useState<Picture | null>(null);
  const microphoneId = useRef("");
  const cameraId = useRef("");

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
        microphoneId.current = fresh.settings.microphone_id;
        cameraId.current = fresh.settings.camera_id;
        setStatus(fresh.state);
        setApprovals(fresh.approvals);
        setVoice(fresh.voice);
        setCamera(fresh.camera);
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
      core.on("voice.changed", setVoice),
      core.on("camera.changed", setCamera),
      core.on("voice.heard", ({ conversation_id }) => void loadChat.current(conversation_id)),
      core.on("message.added", (m: Message) => {
        if (m.role === "user") setPicture(null);
        update((list) => withMessage(list, m), m.conversation_id);
      }),
      core.on("picture.taken", setPicture),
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
      ...(windowName() === "dashboard"
        ? [
            runAudio(core, () => microphoneId.current, (work) => void work.catch(() => {})),
            runCamera(core, () => cameraId.current),
            onShellEvent("talk-down", () => void attempt(core.call("voice.press"))),
            onShellEvent("talk-up", () => void attempt(core.call("voice.release"))),
            core.on("voice.changed", ({ phase }: VoiceStatus) => {
              // "Hey ARAI" can come while both windows are hidden, and listening must be visible.
              if (phase === "listening") needAttention();
            }),
            core.on("screen.look", async ({ on }) => {
              await leaveOutOfPictures(on);
              if (on) await core.call("screen.windows_aside");
            }),
            core.on("camera.changed", ({ open }: CameraStatus) => {
              if (open) needAttention();
            }),
          ]
        : []),
      onShellEvent("stop-everything", () => void attempt(core.call("stop_everything"))),
    ];
    core.open();
    return () => {
      stops.forEach((stop) => stop());
      core.close();
    };
  }, [core, attempt]);

  const loadConversation = useCallback(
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

  // Events are subscribed once, and reach the newest version through this.
  const loadChat = useRef(loadConversation);
  loadChat.current = loadConversation;

  const openConversation = useCallback(
    async (id: string | null) => {
      await loadConversation(id);
      // What you say next belongs to the chat you are looking at.
      await attempt(core.call("voice.conversation", { conversation_id: id }));
    },
    [core, attempt, loadConversation],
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
  const live = approvals.length > 0 ? waiting : (voiceState(voice) ?? status);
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
    voice,
    camera,
    picture: picture?.conversation_id === chat.id ? picture : null,
    busy: connected && ["processing", "replying", "executing"].includes(status.state),
    dismissNotice: () => setNotice(""),
    openConversation,
    send,
    attempt,
    stop: () => void attempt(core.call("chat.stop")),
  };
}
