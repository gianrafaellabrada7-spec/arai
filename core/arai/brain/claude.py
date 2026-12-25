"""Claude, through the Claude Agent SDK, on the user's own plan or their API key."""

import asyncio
import base64
import contextlib
import logging
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ClaudeSDKError,
    CLINotFoundError,
    HookMatcher,
    RateLimitEvent,
    ResultMessage,
    SdkMcpTool,
    StreamEvent,
    create_sdk_mcp_server,
)

from ..permissions.gate import APPROVAL_TIMEOUT_SECONDS, Action, Level
from ..tools.registry import ToolRegistry
from .base import BrainError, Turn
from .prompt import system_prompt, turn_text

log = logging.getLogger(__name__)

WEB_TOOLS = ["WebSearch", "WebFetch"]
OWN_TOOL_PREFIX = "mcp__arai__"
STOP_TIMEOUT_SECONDS = 10

FAILURES = {
    "authentication_failed": ("Claude isn't signed in. Open Settings and sign in.", "signed_out"),
    "billing_error": ("Claude refused this because of a billing problem.", "billing"),
    "rate_limit": ("Your Claude usage limit has been reached for now.", "limit"),
    "server_error": ("Claude is having trouble right now. Try again in a moment.", "offline"),
}


class ClaudeBrain:
    def __init__(
        self,
        *,
        tools: ToolRegistry,
        work_dir: Path,
        model: str,
        user_name: str,
        spoken_model: str = "",
        api_key: str | None = None,
        budget_left: Callable[[], float] | None = None,
        record_cost: Callable[[float], None] | None = None,
        client_factory: Callable[[ClaudeAgentOptions], Any] = ClaudeSDKClient,
    ):
        self.tools = tools
        self.work_dir = work_dir
        self.model = model
        self.user_name = user_name
        # A quicker model for spoken questions. Empty means the same one.
        self.spoken_model = spoken_model
        self._model_in_use = model
        self.api_key = api_key
        self.budget_left = budget_left
        self.record_cost = record_cost
        self.client_factory = client_factory
        self._client: Any = None
        self._position: tuple[str, str | None] | None = None
        self._session_cost = 0.0
        self._replying = False
        self._connecting = asyncio.Lock()
        self._web_entries: dict[str, int] = {}

    # The model can only reach ARAI's own tools and the two web tools, and both kinds are
    # checked by the gate: ARAI's inside the registry, the web tools in this hook.

    async def _before_tool(self, data: Any, tool_use_id: str | None, _context: Any) -> dict:
        name = data["tool_name"]
        if name.startswith(OWN_TOOL_PREFIX):
            return self._hook_answer(True)
        action = self._web_action(name, data["tool_input"])
        decision = await self.tools.gate.check(action)
        if decision.allowed:
            self._web_entries[tool_use_id or ""] = decision.entry_id
            self.tools.on_running(action.title)
        return self._hook_answer(decision.allowed, decision.reason)

    @staticmethod
    def _web_action(name: str, tool_input: dict) -> Action:
        if name == "WebSearch":
            return Action(name, Level.SAFE, "Search the web", str(tool_input.get("query", "")))
        if name == "WebFetch":
            url = str(tool_input.get("url", ""))
            host = urlsplit(url).hostname or ""
            if not host:
                return Action(name, Level.BLOCKED, "Open a web page", url, reason="Not a web page.")
            return Action(
                name,
                Level.CHANGES,
                "Open a web page",
                url,
                grant_keys=(f"web:{host}",),
                grant_label=f"Open pages on {host}",
                reason="The site will see this exact address.",
            )
        return Action(name, Level.BLOCKED, name, "", reason="ARAI doesn't use this tool.")

    @staticmethod
    def _hook_answer(allowed: bool, reason: str = "") -> dict:
        answer = {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow" if allowed else "deny",
        }
        if reason:
            answer["permissionDecisionReason"] = reason
        return {"hookSpecificOutput": answer}

    async def _after_tool(self, data: Any, tool_use_id: str | None, _context: Any) -> dict:
        entry = self._web_entries.pop(tool_use_id or "", None)
        if entry is not None:
            failed = data["hook_event_name"] == "PostToolUseFailure"
            self.tools.gate.log.update(entry, outcome="failed" if failed else "done")
        return {}

    def _own_tools(self) -> list[SdkMcpTool]:
        def adapt(name: str) -> Callable:
            async def handler(arguments: dict) -> dict:
                result = await self.tools.call(name, arguments)
                content = [{"type": "text", "text": result.text}]
                if result.picture:
                    data = base64.b64encode(result.picture).decode()
                    content.append({"type": "image", "data": data, "mimeType": "image/jpeg"})
                return {"content": content, "is_error": not result.ok}

            return handler

        return [
            SdkMcpTool(tool.name, tool.description, tool.parameters, adapt(tool.name))
            for tool in self.tools.tools.values()
        ]

    def options(self) -> ClaudeAgentOptions:
        self.work_dir.mkdir(parents=True, exist_ok=True)
        hook_timeout = APPROVAL_TIMEOUT_SECONDS + 60
        return ClaudeAgentOptions(
            model=self.model,
            system_prompt=system_prompt(self.user_name),
            tools=WEB_TOOLS,
            allowed_tools=[f"{OWN_TOOL_PREFIX}{name}" for name in self.tools.tools],
            mcp_servers={"arai": create_sdk_mcp_server("arai", tools=self._own_tools())},
            strict_mcp_config=True,
            setting_sources=[],
            permission_mode="default",
            hooks={
                "PreToolUse": [
                    HookMatcher(hooks=[self._before_tool], timeout=hook_timeout, on_failure="block")
                ],
                "PostToolUse": [HookMatcher(hooks=[self._after_tool])],
                "PostToolUseFailure": [HookMatcher(hooks=[self._after_tool])],
            },
            cwd=self.work_dir,
            include_partial_messages=True,
            # Without this, "@C:\\file" typed in chat would be read around the gate.
            verbatim_prompts=True,
            # Chats live only in ARAI's own database, so deleting one really deletes it.
            extra_args={"no-session-persistence": None},
            env={"ANTHROPIC_API_KEY": self.api_key} if self.api_key else {},
            max_budget_usd=self.budget_left() if self.budget_left else None,
            stderr=lambda line: log.debug("claude: %s", line),
        )

    async def _connect(self) -> None:
        client = self.client_factory(self.options())
        try:
            await client.connect()
        except CLINotFoundError as error:
            raise BrainError(
                "Part of ARAI is missing. Reinstall ARAI to fix it.", "not_ready"
            ) from error
        self._client = client
        self._model_in_use = self.model
        self._session_cost = 0.0

    async def prepare(self) -> None:
        async with self._connecting:
            if self._client is None:
                await self._connect()

    async def reply(self, turn: Turn) -> AsyncIterator[str]:
        if self.budget_left and self.budget_left() <= 0:
            raise BrainError(
                "You've reached your monthly API cap. Raise it in Settings to continue.", "billing"
            )
        last_id = turn.history[-1]["id"] if turn.history else None
        # A session capped at an earlier budget can't be topped up, so API turns start fresh.
        fresh = self._position != (turn.conversation_id, last_id) or self.budget_left is not None
        finished = False
        try:
            async with self._connecting:
                if fresh and self._position is not None:
                    await self._disconnect()
                if self._client is None:
                    await self._connect()
                    fresh = True
            self._replying = True
            model = (turn.spoken and self.spoken_model) or self.model
            if model != self._model_in_use:
                await self._client.set_model(model)
                self._model_in_use = model
            await self._client.query(turn_text(turn, include_history=fresh))
            async for text in self._read():
                yield text
            self._position = (turn.conversation_id, turn.reply_id)
            finished = True
        except ClaudeSDKError as error:
            log.warning("Claude session failed: %s", error)
            raise BrainError(
                "The connection to Claude was lost. Check your internet and try again.", "offline"
            ) from error
        finally:
            self._replying = False
            if not finished:
                await self.close()

    async def _read(self) -> AsyncIterator[str]:
        """Text from one turn. Reads to the end, so nothing leaks into the next turn."""
        wrote = False
        failure: str | None = None
        limit_reached = False
        async for message in self._client.receive_response():
            if isinstance(message, StreamEvent) and message.parent_tool_use_id is None:
                event = message.event
                kind = event.get("type")
                if kind == "content_block_start" and wrote:
                    if event["content_block"].get("type") == "text":
                        yield "\n\n"
                elif kind == "content_block_delta" and event["delta"]["type"] == "text_delta":
                    if failure is None:
                        wrote = True
                        yield event["delta"]["text"]
            elif isinstance(message, AssistantMessage) and message.error:
                failure = message.error
            elif isinstance(message, RateLimitEvent):
                limit_reached = message.rate_limit_info.status == "rejected"
            elif isinstance(message, ResultMessage):
                self._count_cost(message)
                stopped = (message.terminal_reason or "").startswith("aborted")
                if message.is_error and not stopped:
                    raise self._explain(message, failure, limit_reached)

    def _count_cost(self, message: ResultMessage) -> None:
        total = message.total_cost_usd or 0.0  # A running total for the whole session.
        if self.record_cost and total > self._session_cost:
            self.record_cost(total - self._session_cost)
            self._session_cost = total

    @staticmethod
    def _explain(message: ResultMessage, failure: str | None, limit: bool) -> BrainError:
        if message.subtype == "error_max_budget_usd":
            return BrainError("This reply reached your monthly API cap and was cut off.", "billing")
        if limit or message.api_error_status == 429:
            failure = "rate_limit"
        elif message.api_error_status == 401:
            failure = "authentication_failed"
        if failure in FAILURES:
            return BrainError(*FAILURES[failure])
        detail = message.result or "; ".join(message.errors or []) or message.subtype
        if message.api_error_status is None and "connect" in detail.lower():
            return BrainError("Claude can't be reached. Check your internet.", "offline")
        return BrainError(f"Claude couldn't answer: {detail}")

    async def stop(self) -> None:
        if self._client is not None and self._replying:
            with contextlib.suppress(ClaudeSDKError, TimeoutError):
                await asyncio.wait_for(self._client.interrupt(), STOP_TIMEOUT_SECONDS)

    async def close(self) -> None:
        async with self._connecting:
            await self._disconnect()

    async def _disconnect(self) -> None:
        client, self._client, self._position = self._client, None, None
        for entry in self._web_entries.values():
            self.tools.gate.log.update(entry, outcome="unknown", note="Stopped while running.")
        self._web_entries.clear()
        if client is not None:
            with contextlib.suppress(ClaudeSDKError):
                await client.disconnect()
