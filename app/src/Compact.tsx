import { Approvals, Composer, Messages, Notice } from "./Chat";
import { Orb, stateLabel } from "./Orb";
import { hideCompact, showDashboard } from "./shell";
import { useAssistant } from "./useAssistant";

export function Compact() {
  const { state, detail, openConversation, voice } = useAssistant();
  return (
    <main className="compact">
      <header data-tauri-drag-region>
        <Orb state={state} detail={detail} size={44} />
        <strong data-tauri-drag-region>{stateLabel(state, detail)}</strong>
        {voice?.mic_open && <span className="mic-dot" role="img" aria-label="Microphone on" title="Microphone on" />}
        <button onClick={() => void openConversation(null)}>New</button>
        <button onClick={showDashboard}>Open</button>
        <button onClick={hideCompact} aria-label="Hide compact window">
          Hide
        </button>
      </header>
      <Notice />
      <Messages />
      <Approvals />
      <Composer />
    </main>
  );
}
