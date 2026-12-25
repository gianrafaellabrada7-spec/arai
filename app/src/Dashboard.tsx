import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { ActivityPage } from "./ActivityPage";
import { AppearancePage } from "./AppearancePage";
import { Backdrop } from "./Backdrop";
import { Approvals, Composer, Messages, Notice } from "./Chat";
import { useLook } from "./look";
import { MemoryPage } from "./MemoryPage";
import { Orb, stateLabel } from "./Orb";
import { SettingsPage } from "./SettingsPage";
import { hideCompact, hideDashboard, showCompact, showDashboard } from "./shell";
import type { BrainName, Conversation } from "./types";
import { useAssistant } from "./useAssistant";
import { MicrophoneStatus } from "./VoiceControls";
import { CameraStatus } from "./VisionControls";

// Loaded when first opened, because 3D is the largest part of the app.
const CreatePage = lazy(() => import("./create/CreatePage"));

const PAGES = ["Chat", "Create", "Memory", "Activity", "Appearance", "Settings"] as const;
type Page = (typeof PAGES)[number];

const BRAINS: Record<BrainName, string> = {
  claude_plan: "Claude, your plan",
  claude_api: "Claude, API key",
  local: "Local model",
};

function ConversationRow({ conversation, onOpen }: { conversation: Conversation; onOpen: () => void }) {
  const { core, attempt, conversationId, openConversation } = useAssistant();
  const [confirming, setConfirming] = useState(false);
  const remove = async () => {
    if (await attempt(core.call("conversations.delete", { id: conversation.id }))) {
      if (conversationId === conversation.id) await openConversation(null);
    }
    setConfirming(false);
  };
  if (confirming) {
    return (
      <li className="confirm">
        <span>Delete this chat?</span>
        <button onClick={() => setConfirming(false)}>Keep</button>
        <button className="danger" onClick={() => void remove()}>
          Delete
        </button>
      </li>
    );
  }
  return (
    <li className={conversationId === conversation.id ? "current" : ""}>
      <button className="title" onClick={onOpen} title={conversation.title}>
        {conversation.title}
      </button>
      <button className="delete" onClick={() => setConfirming(true)} aria-label={`Delete ${conversation.title}`}>
        ×
      </button>
    </li>
  );
}

function ChatPage() {
  const { state, detail, messages } = useAssistant();
  const { look } = useLook();
  const empty = messages.length === 0;
  return (
    <div className={`chat ${empty ? "empty" : ""}`}>
      <div className="presence">
        <Orb state={state} detail={detail} size={(empty ? 260 : 104) * look.visual_size} />
        <p aria-live="polite">{stateLabel(state, detail)}</p>
      </div>
      <Messages />
      <Approvals />
      <Composer />
    </div>
  );
}

export function Dashboard() {
  const { core, conversations, openConversation, overview, approvals } = useAssistant();
  const [page, setPage] = useState<Page>("Chat");
  // What ARAI makes should be seen being made.
  useEffect(() => core.on("create.changed", ({ by }) => by === "arai" && setPage("Create")), [core]);
  const [handsRequest, setHandsRequest] = useState<"start" | "stop" | null>(null);
  const handsAnswered = useCallback(() => setHandsRequest(null), []);
  useEffect(
    () =>
      core.on("app.go", ({ action }: { action: string }) => {
        const wanted = PAGES.find((name) => name.toLowerCase() === action);
        if (wanted || action === "start_hands") {
          setPage(wanted ?? "Create");
          showDashboard();
        }
        if (action === "start_hands") setHandsRequest("start");
        else if (action === "stop_hands") setHandsRequest("stop");
        else if (action === "show_small_window") showCompact();
        else if (action === "hide_small_window") hideCompact();
        else if (action === "hide_dashboard") hideDashboard();
      }),
    [core],
  );
  const openChat = (id: string | null) => {
    setPage("Chat");
    void openConversation(id);
  };
  return (
    <div className="dashboard">
      <Backdrop />
      <aside>
        <h1>ARAI</h1>
        <nav>
          {PAGES.map((name) => (
            <button key={name} aria-current={page === name ? "page" : undefined} onClick={() => setPage(name)}>
              {name}
            </button>
          ))}
        </nav>
        <div className="chats">
          <button className="new" onClick={() => openChat(null)}>
            New chat
          </button>
          <ul>
            {conversations.map((c) => (
              <ConversationRow key={c.id} conversation={c} onOpen={() => openChat(c.id)} />
            ))}
          </ul>
        </div>
        <dl className="status">
          <dt>Brain</dt>
          <dd>{overview ? BRAINS[overview.settings.brain] : "Starting"}</dd>
          <dt>Microphone</dt>
          <dd>
            <MicrophoneStatus />
          </dd>
          <dt>Camera</dt>
          <dd>
            <CameraStatus />
          </dd>
        </dl>
        <button className="quiet" onClick={showCompact}>
          Compact window
        </button>
      </aside>
      <main>
        <Notice />
        {page !== "Chat" && approvals.length > 0 && <Approvals />}
        {page === "Chat" && <ChatPage />}
        {page === "Create" && (
          <Suspense fallback={<p className="lead">Opening the space...</p>}>
            <CreatePage handsRequest={handsRequest} onHandsAnswered={handsAnswered} />
          </Suspense>
        )}
        {page === "Memory" && <MemoryPage />}
        {page === "Activity" && <ActivityPage />}
        {page === "Appearance" && <AppearancePage />}
        {page === "Settings" && overview && <SettingsPage overview={overview} />}
      </main>
    </div>
  );
}
