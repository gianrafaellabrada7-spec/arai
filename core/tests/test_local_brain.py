import json

import httpx
import pytest

from arai.brain.base import BrainError, Turn
from arai.brain.local import LocalBrain


def brain(assistant, replies):
    seen = []

    def handle(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "gemma4:12b"}]})
        seen.append(json.loads(request.content))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int):
            return httpx.Response(reply, json={"error": "x"})
        return httpx.Response(200, text="\n".join(json.dumps({"message": m}) for m in reply))

    made = LocalBrain(
        tools=assistant.tools,
        url="http://127.0.0.1:11434",
        model="gemma4:12b",
        user_name="",
        transport=httpx.MockTransport(handle),
    )
    return made, seen


async def read(made, text="hi"):
    return "".join([piece async for piece in made.reply(Turn("c", text, "r"))])


async def test_tools_go_through_the_same_registry(assistant):
    assistant.memory.add("The club launches in second year")
    call = {"function": {"name": "search_memory", "arguments": {"query": "club"}}}
    made, seen = brain(
        assistant,
        [[{"content": "Checking."}, {"content": "", "tool_calls": [call]}], [{"content": "Yes."}]],
    )
    assert await read(made) == "Checking.\n\nYes."
    assert "second year" in seen[1]["messages"][-1]["content"]
    assert assistant.log.all()[0]["tool"] == "search_memory"
    assert (await made.status())["ready"]


@pytest.mark.parametrize(
    ("reply", "words"),
    [(httpx.ConnectError("no"), "Start Ollama"), (404, "ollama pull gemma4:12b"), (500, "failed")],
)
async def test_failures_are_explained(assistant, reply, words):
    made, _ = brain(assistant, [reply])
    with pytest.raises(BrainError, match=words):
        await read(made)
