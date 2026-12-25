"""These run the real Claude program from the Agent SDK against a stand-in server."""

import asyncio
import json
import os

import pytest
from PIL import Image

from arai.brain.claude import ClaudeBrain
from arai.tools.vision import vision_tools
from arai.vision.screen import as_jpeg

from .fake_claude_api import FakeClaude, say, use
from .helpers import next_request


@pytest.fixture
def claude(monkeypatch, tmp_path):
    for name in list(os.environ):
        if name.startswith(("ANTHROPIC_", "CLAUDE")):
            monkeypatch.delenv(name)
    fake = FakeClaude()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config"))
    monkeypatch.setenv("CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC", "1")
    monkeypatch.setenv("CLAUDE_CODE_MAX_RETRIES", "0")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield fake
    fake.close()


@pytest.fixture
def ready(assistant, claude, no_real_secrets):
    no_real_secrets["key"] = "sk-ant-api-test"
    assistant.settings.update({"brain": "claude_api", "fall_back_to_local": False})
    return assistant


async def ask(assistant, text, chat=None):
    chat = assistant.send(text, chat)["conversation_id"]
    await asyncio.wait_for(assistant._turn, 60)
    return chat, assistant.history.messages(chat)[-1]


# Added by Claude Code itself; it does nothing, and the hook refuses it anyway.
PLACEHOLDER = "DeferredToolPlaceholder"


def newest_input(request):
    """Everything sent since the model last spoke."""
    newest = []
    for message in reversed(request["messages"]):
        if message["role"] == "assistant":
            break
        newest.append(message["content"])
    return json.dumps(newest)


async def test_reply_streams_and_cost_is_counted(ready, claude, events):
    claude.replies = [[say("Kumusta, araphel")]]
    _, reply = await ask(ready, "hi")
    assert (reply["text"], reply["status"]) == ("Kumusta, araphel", "complete")
    assert len(events.named("message.delta")) == 2
    assert 0 < ready.usage.this_month() < 1


async def test_preparing_sends_nothing_and_the_reply_uses_it(ready, claude, monkeypatch):
    connections = []
    connect = ClaudeBrain._connect

    async def count(self):
        connections.append(1)
        await connect(self)

    monkeypatch.setattr(ClaudeBrain, "_connect", count)
    await ready.prepare_brain()
    assert connections == [1] and not claude.requests
    claude.replies = [[say("ok")]]
    _, reply = await ask(ready, "hi")
    assert reply["text"] == "ok" and connections == [1]


async def test_only_arai_tools_and_web_tools_are_offered(ready, claude):
    claude.replies = [[say("ok")]]
    await ask(ready, "hi")
    names = {tool["name"] for tool in claude.requests[0]["tools"]}
    own = {f"mcp__arai__{name}" for name in ready.tools.tools}
    assert own <= names and names <= own | {"WebSearch", "WebFetch", PLACEHOLDER}
    assert "You are ARAI" in json.dumps(claude.requests[0]["system"])


async def test_tool_waits_for_approval_then_runs(ready, claude, tmp_path):
    target = tmp_path / "Astronomy Club"
    claude.replies = [
        [say("On it."), use("mcp__arai__create_folder", path=str(target))],
        [say("Done.")],
    ]
    task = asyncio.create_task(ask(ready, "make the folder"))
    request = await next_request(ready, 30)
    assert request["detail"] == str(target) and not target.exists()
    ready.gate.answer(request["id"], "once")
    _, reply = await task
    assert target.is_dir() and reply["text"] == "On it.\n\nDone."
    assert "Created" in newest_input(claude.requests[1])


async def test_a_picture_reaches_the_model(ready, claude):
    picture = as_jpeg(Image.new("RGB", (64, 48), "teal"))

    async def take():
        return picture

    ready.screen.look = take
    ready.tools.tools.clear()
    ready.tools.add(*vision_tools(ready.camera, ready.screen, ready._show_picture))
    ready.gate.add_grant("look:screen", "Look at the screen")
    claude.replies = [[use("mcp__arai__look_at_screen")], [say("Teal.")]]
    _, reply = await ask(ready, "what color is my screen?")
    assert reply["text"] == "Teal."
    assert '"type": "image"' in newest_input(claude.requests[1])


async def test_spoken_questions_use_the_quicker_model(ready, claude):
    for spoken in (True, False):
        ready.send("hi", None, spoken=spoken)
        await asyncio.wait_for(ready._turn, 60)
    models = [request["model"] for request in claude.requests]
    assert models[0].startswith("claude-sonnet-5-6") and models[-1].startswith("claude-opus-5-6")


async def test_refusal_reaches_the_model(ready, claude, tmp_path):
    target = tmp_path / "no"
    claude.replies = [
        [use("mcp__arai__create_folder", path=str(target))],
        [say("Understood.")],
    ]
    task = asyncio.create_task(ask(ready, "make it"))
    request = await next_request(ready, 30)
    ready.gate.answer(request["id"], "denied")
    await task
    assert not target.exists() and "said no" in newest_input(claude.requests[1])


async def test_web_page_needs_approval(ready, claude):
    claude.replies = [
        [use("WebFetch", url="https://example.com/?q=secret", prompt="read")],
        [say("Skipped it.")],
    ]
    task = asyncio.create_task(ask(ready, "open it"))
    request = await next_request(ready, 30)
    assert request["detail"] == "https://example.com/?q=secret"
    ready.gate.answer(request["id"], "denied")
    _, reply = await task
    assert reply["text"] == "Skipped it."
    assert ready.log.all()[0]["outcome"] == "not run"


async def test_unlisted_tool_cannot_run(ready, claude, tmp_path):
    marker = tmp_path / "marker"
    claude.replies = [[use("Bash", command=f"touch '{marker}'")], [say("No.")]]
    await ask(ready, "run it")
    assert not marker.exists()


async def test_file_mention_is_not_read_around_the_gate(ready, claude, tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP-SECRET-CONTENT")
    claude.replies = [[say("ok")]]
    await ask(ready, f"@{secret} what is this?")
    assert "TOP-SECRET-CONTENT" not in json.dumps(claude.requests)


async def test_no_transcript_is_left_on_disk(ready, claude, tmp_path):
    claude.replies = [[say("ok")]]
    await ask(ready, "a very unusual phrase zxqv")
    await ready.drop_brain()
    config = tmp_path / "claude-config"
    kept = [p for p in config.rglob("*") if p.is_file() and b"zxqv" in p.read_bytes()]
    assert kept == []


async def test_stop_ends_reply_and_next_turn_works(ready, claude):
    claude.delay = 0.1
    claude.replies = [[say("word " * 300)]]
    chat = ready.send("long one", None)["conversation_id"]
    async with asyncio.timeout(30):
        while ready.state["state"] != "replying":
            await asyncio.sleep(0.02)
        await ready.stop()
    assert ready.history.messages(chat)[-1]["status"] == "stopped"
    claude.delay = 0
    claude.replies = [[say("fine")]]
    _, reply = await ask(ready, "again", chat)
    assert reply["text"] == "fine"


async def test_session_is_reused_and_history_is_replayed_after_restart(ready, claude, tmp_path):
    # Plan sessions have no budget, so build that kind of brain with the test key.
    ready.make_brain = lambda _: ClaudeBrain(
        tools=ready.tools,
        work_dir=tmp_path / "work",
        model="claude-opus-5-6",
        user_name="",
        api_key="sk-ant-api-test",
    )
    claude.replies = [[say("one")], [say("two")], [say("three")]]
    chat, _ = await ask(ready, "first")
    client = ready._brain._client
    await ask(ready, "second", chat)
    assert ready._brain._client is client
    assert "earlier_conversation" not in newest_input(claude.requests[1])
    await ready.drop_brain()
    await ask(ready, "third", chat)
    replayed = newest_input(claude.requests[2])
    assert "User: first" in replayed and "ARAI: two" in replayed


@pytest.mark.parametrize(
    ("error", "words"),
    [
        ((401, "authentication_error"), "signed in"),
        ((429, "rate_limit_error"), "usage limit"),
        ((529, "overloaded_error"), "trouble right now"),
    ],
)
async def test_failures_are_explained(ready, claude, error, words):
    claude.error = error
    _, reply = await ask(ready, "hi")
    assert reply["status"] == "failed" and words in reply["text"]


async def test_monthly_cap_stops_requests(ready, claude):
    ready.usage.record(20.0)
    _, reply = await ask(ready, "hi")
    assert "monthly API cap" in reply["text"] and claude.requests == []
