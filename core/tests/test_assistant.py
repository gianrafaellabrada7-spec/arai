import asyncio

import pytest

from arai.assistant import Assistant
from arai.brain.base import BrainError

from .helpers import next_request


class FakeBrain:
    """Plays a scripted reply: text to say, coroutines to run, or an error to raise."""

    def __init__(self, *steps):
        self.steps = steps
        self.turns = []
        self.closed = False
        self.stopped = asyncio.Event()

    async def reply(self, turn):
        self.turns.append(turn)
        for step in self.steps:
            if isinstance(step, str):
                yield step
            elif isinstance(step, Exception):
                raise step
            else:
                await step(self)

    async def stop(self):
        self.stopped.set()

    async def close(self):
        self.closed = True


def use(assistant, **brains):
    assistant.make_brain = lambda name: brains[name]


async def finish(assistant):
    await assistant._turn


async def test_reply_is_streamed_saved_and_survives_restart(assistant, events, tmp_path):
    use(assistant, claude_plan=FakeBrain("Hello", " there"))
    sent = assistant.send("hi", None)
    await finish(assistant)
    assert [d["text"] for d in events.named("message.delta")] == ["Hello", " there"]
    assert [s["state"] for s in events.named("state.changed")] == [
        "processing", "replying", "idle",
    ]  # fmt: skip
    reopened = Assistant(tmp_path / "data", lambda *_: None)
    saved = reopened.history.messages(sent["conversation_id"])
    assert [(m["role"], m["text"], m["status"]) for m in saved] == [
        ("user", "hi", "complete"),
        ("assistant", "Hello there", "complete"),
    ]
    await reopened.close()


async def test_second_turn_gets_history_and_memories(assistant):
    brain = FakeBrain("ok")
    use(assistant, claude_plan=brain)
    assistant.memory.add("BANTAY uses Firebase")
    chat = assistant.send("first", None)["conversation_id"]
    await finish(assistant)
    assistant.send("tell me about bantay", chat)
    await finish(assistant)
    assert [m["text"] for m in brain.turns[1].history] == ["first", "ok"]
    assert brain.turns[1].memories == ["BANTAY uses Firebase"]


async def test_only_one_turn_at_a_time(assistant):
    async def wait(brain):
        await brain.stopped.wait()

    use(assistant, claude_plan=FakeBrain(wait))
    assistant.send("one", None)
    with pytest.raises(ValueError):
        assistant.send("two", None)
    await assistant.stop()


async def test_stop_refuses_waiting_approval(assistant, tmp_path):
    target = tmp_path / "made"

    async def make_folder(_):
        await assistant.tools.call("create_folder", {"path": str(target)})

    use(assistant, claude_plan=FakeBrain("Working", make_folder, "never shown"))
    chat = assistant.send("go", None)["conversation_id"]
    await next_request(assistant)
    await assistant.stop()
    last = assistant.history.messages(chat)[-1]
    assert (last["text"], last["status"]) == ("Working", "stopped")
    assert not target.exists() and assistant.gate.pending() == []


async def test_offline_falls_back_to_local(assistant, events):
    local = FakeBrain("from local")
    use(assistant, claude_plan=FakeBrain(BrainError("No internet.", "offline")), local=local)

    async def ready():
        return {"ready": True}

    assistant.local_status = ready
    chat = assistant.send("hi", None)["conversation_id"]
    await finish(assistant)
    last = assistant.history.messages(chat)[-1]
    assert (last["text"], last["brain"]) == ("from local", "local")
    assert events.named("notice") and local.closed


async def test_no_fallback_after_a_tool_ran(assistant):
    async def remember(_):
        await assistant.tools.call("search_memory", {"query": "x"})

    failing = FakeBrain(remember, BrainError("Lost connection.", "offline"))
    local = FakeBrain("from local")
    use(assistant, claude_plan=failing, local=local)
    chat = assistant.send("hi", None)["conversation_id"]
    await finish(assistant)
    last = assistant.history.messages(chat)[-1]
    assert (last["text"], last["status"]) == ("Lost connection.", "failed")
    assert local.turns == [] and assistant.state["state"] == "error"


async def test_changing_memory_drops_the_model_session(assistant):
    brain = FakeBrain("ok")
    use(assistant, claude_plan=brain)
    item = assistant.memory.add("old fact")
    assistant.send("hi", None)
    await finish(assistant)
    await assistant.change_memory(item["id"], None)
    assert brain.closed and assistant.memory.all() == []


async def test_unexpected_error_is_reported_not_swallowed(assistant):
    use(assistant, claude_plan=FakeBrain(RuntimeError("boom")))
    chat = assistant.send("hi", None)["conversation_id"]
    await finish(assistant)
    last = assistant.history.messages(chat)[-1]
    assert last["status"] == "failed" and "boom" not in last["text"]
