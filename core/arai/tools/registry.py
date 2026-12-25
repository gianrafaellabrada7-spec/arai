"""Tools any brain can call. Each call is prepared, checked by the gate, then run."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from ..permissions.gate import Action, PermissionGate


@dataclass(frozen=True)
class Seen:
    """What a tool looked at: words about it, and the picture as a JPEG."""

    text: str
    picture: bytes


@dataclass(frozen=True)
class Prepared:
    """An action and the exact work it stands for, fixed before the user is asked."""

    action: Action
    run: Callable[[], Awaitable[str | Seen]]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    prepare: Callable[[dict[str, Any]], Prepared]


@dataclass(frozen=True)
class ToolResult:
    text: str
    ok: bool
    picture: bytes | None = None


class ToolRegistry:
    def __init__(self, gate: PermissionGate, on_running: Callable[[str], None]):
        self.gate = gate
        self.on_running = on_running
        self.tools: dict[str, Tool] = {}

    def add(self, *tools: Tool) -> None:
        for tool in tools:
            if tool.name in self.tools:
                raise ValueError(f"Two tools are named {tool.name}.")
            self.tools[tool.name] = tool

    def _missing(self, tool: Tool, arguments: dict[str, Any]) -> str | None:
        for name in tool.parameters["required"]:
            if not isinstance(arguments.get(name), str):
                return name
        return None

    async def call(self, name: str, arguments: dict[str, Any]) -> ToolResult:
        tool = self.tools.get(name)
        if tool is None:
            return ToolResult(f"There is no tool named {name}.", False)
        if missing := self._missing(tool, arguments):
            return ToolResult(f"{name} needs '{missing}' as text.", False)
        try:
            prepared = tool.prepare(arguments)
        except (ValueError, OSError) as error:
            return ToolResult(str(error), False)

        decision = await self.gate.check(prepared.action)
        if not decision.allowed:
            return ToolResult(decision.reason, False)
        log = self.gate.log
        self.on_running(prepared.action.title)
        try:
            result = await prepared.run()
        except (ValueError, OSError) as error:
            log.update(decision.entry_id, outcome="failed", note=str(error))
            return ToolResult(f"That failed: {error}", False)
        except asyncio.CancelledError:
            log.update(decision.entry_id, outcome="unknown", note="Stopped while running.")
            raise
        log.update(decision.entry_id, outcome="done")
        if isinstance(result, Seen):
            return ToolResult(result.text, True, result.picture)
        return ToolResult(result, True)
