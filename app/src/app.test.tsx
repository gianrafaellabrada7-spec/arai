import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ApprovalCard, Composer, MessageView } from "./Chat";
import { ConfirmButton } from "./ConfirmButton";
import { reach } from "./Orb";
import { PHRASES, wordMistakes } from "./hearing";
import type { Approval, AssistantState, Message, Overview, VoiceStatus } from "./types";
import { type Assistant, AssistantContext, voiceState, withDelta, withMessage } from "./useAssistant";
import { MicrophoneStatus } from "./VoiceControls";

afterEach(cleanup);

const reply = (text: string): Message => ({ id: "r", conversation_id: "c", role: "assistant", text });

function fakeAssistant(overrides: Partial<Assistant> = {}): Assistant {
  return {
    core: { call: vi.fn(() => Promise.resolve()) },
    connected: true,
    busy: false,
    conversationId: null,
    attempt: (work: Promise<unknown>) => work.then(() => true, () => false),
    ...overrides,
  } as unknown as Assistant;
}

test("a streamed reply is replaced by its saved version, not repeated", () => {
  let list = withDelta([], reply("Hel"));
  list = withDelta(list, reply("lo"));
  expect(list).toEqual([reply("Hello")]);
  list = withMessage(list, { ...reply("Hello."), status: "complete" });
  expect(list.map((m) => m.text)).toEqual(["Hello."]);
});

test("replies never load remote pictures or run HTML", () => {
  const { container } = render(
    <MessageView message={reply("![x](https://evil.example/a.png) <img src=x onerror=alert(1)> [go](javascript:alert(1))")} />,
  );
  expect(container.querySelector("img")).toBeNull();
  expect(container.querySelector("a")?.getAttribute("href") ?? "").not.toContain("javascript");
});

const approval: Approval = {
  id: "a1",
  level: "changes",
  title: "Create a folder",
  detail: "C:\\Projects\\BANTAY",
  reason: "",
  always_label: "Create files and folders in C:\\Projects",
};

test("an approval shows exactly what will happen and sends the answer", async () => {
  const assistant = fakeAssistant();
  render(
    <AssistantContext value={assistant}>
      <ApprovalCard approval={approval} />
    </AssistantContext>,
  );
  screen.getByText("C:\\Projects\\BANTAY");
  await userEvent.click(screen.getByText("Allow once"));
  expect(assistant.core.call).toHaveBeenCalledWith("approvals.answer", { id: "a1", answer: "once" });
});

test("a risky action has no way to allow it from now on", () => {
  render(
    <AssistantContext value={fakeAssistant()}>
      <ApprovalCard approval={{ ...approval, level: "risky", always_label: null }} />
    </AssistantContext>,
  );
  expect(screen.queryByText(/Always allow/)).toBeNull();
});

test("a message that fails to send is given back", async () => {
  const send = vi.fn(() => Promise.reject(new Error("no")));
  render(
    <AssistantContext value={fakeAssistant({ send })}>
      <Composer />
    </AssistantContext>,
  );
  const box = screen.getByLabelText<HTMLTextAreaElement>("Message ARAI");
  await userEvent.type(box, "hello{Enter}");
  expect(send).toHaveBeenCalledWith("hello");
  await vi.waitFor(() => expect(box.value).toBe("hello"));
});

test("deleting for good takes two clicks", async () => {
  const onConfirm = vi.fn();
  render(<ConfirmButton label="Delete" confirm="Delete for good" onConfirm={onConfirm} />);
  await userEvent.click(screen.getByText("Delete"));
  expect(onConfirm).not.toHaveBeenCalled();
  await userEvent.click(screen.getByText("Delete for good"));
  expect(onConfirm).toHaveBeenCalledOnce();
});

test("word mistakes ignore case and punctuation, and count each wrong word once", () => {
  expect(wordMistakes("Stop muna, may tatawag.", "stop muna may tatawag")).toBe(0);
  expect(wordMistakes("Can you check my code?", "Can you check the code")).toBe(1);
  expect(wordMistakes("one two three", "one three")).toBe(1);
  expect(wordMistakes("one two", "")).toBe(2);
  expect(new Set(PHRASES).size).toBe(50);
});

test("listening shows even while an earlier reply is on screen", () => {
  const voice = { phase: "listening" } as VoiceStatus;
  expect(voiceState(voice)?.state).toBe("listening");
  expect(voiceState({ ...voice, phase: "ready" })).toBeNull();
});

test("the microphone is only called on when it is really open", () => {
  const overview = { settings: { voice_enabled: true, wake_word: true } } as Overview;
  const show = (voice: Partial<VoiceStatus>) => {
    cleanup();
    const value = fakeAssistant({ overview, voice: { phase: "ready", ...voice } as VoiceStatus });
    render(<AssistantContext value={value}><MicrophoneStatus /></AssistantContext>);
  };
  show({ mic_wanted: true, mic_open: false });
  expect(screen.queryByText(/^On/)).toBeNull();
  show({ mic_wanted: true, mic_open: true });
  screen.getByText(/On, waiting/);
  screen.getByText("Turn off");
  show({ mic_wanted: true, mic_open: true, conversing: true, phase: "answering" });
  screen.getByText(/On, in a conversation/);
});

test("every state moves the visual within its bounds", () => {
  const states: AssistantState[] = ["idle", "listening", "processing", "replying", "executing", "error"];
  for (const state of states) {
    for (let t = 0; t < 20; t += 0.7) {
      const value = reach(state, (t * 0.37) % 1, t);
      expect(value).toBeGreaterThanOrEqual(0);
      expect(value).toBeLessThanOrEqual(1);
    }
  }
});
