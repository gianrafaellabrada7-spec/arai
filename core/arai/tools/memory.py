"""Let a brain search memory, and suggest something to remember."""

from collections.abc import Callable

from ..memory.store import MemoryStore
from ..permissions.gate import Action, Level
from .registry import Prepared, Tool


def _text_parameter(name: str, description: str) -> dict:
    return {
        "type": "object",
        "properties": {name: {"type": "string", "description": description}},
        "required": [name],
        "additionalProperties": False,
    }


def memory_tools(memory: MemoryStore, on_change: Callable[[], None]) -> list[Tool]:
    def search(arguments: dict) -> Prepared:
        query = arguments["query"]

        async def run() -> str:
            found = memory.search(query)
            return "\n".join(f"- {item['text']}" for item in found) or "Nothing saved matches."

        return Prepared(Action("search_memory", Level.SAFE, "Search memory", query), run)

    def save(arguments: dict) -> Prepared:
        text = arguments["text"].strip()

        async def run() -> str:
            memory.add(text)
            on_change()
            return "Saved to memory."

        # No grant is offered, so every memory is one the user has seen and accepted.
        return Prepared(Action("save_memory", Level.CHANGES, "Remember this", text), run)

    return [
        Tool("search_memory", "Search what the user asked ARAI to remember.",
             _text_parameter("query", "Words to look for"), search),
        Tool("save_memory",
             "Suggest one short fact to remember for later conversations. The user approves it. "
             "Use it when asked to remember something, or for a clearly lasting preference.",
             _text_parameter("text", "The fact, written so it makes sense on its own"), save),
    ]  # fmt: skip
