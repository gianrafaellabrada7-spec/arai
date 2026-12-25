"""A model running on this PC through Ollama. Nothing leaves the computer."""

import base64
import json
from collections.abc import AsyncIterator

import httpx

from ..tools.registry import ToolRegistry
from .base import BrainError, Turn
from .prompt import context_block, recent_history, system_prompt

MAX_ROUNDS = 8
CONTEXT_TOKENS = 16_384


class LocalBrain:
    def __init__(
        self,
        *,
        tools: ToolRegistry,
        url: str,
        model: str,
        user_name: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.tools = tools
        self.model = model
        self.user_name = user_name
        # The first answer waits for the model to load; trust_env=False skips any proxy.
        self.http = httpx.AsyncClient(
            base_url=url,
            timeout=httpx.Timeout(300, connect=5),
            trust_env=False,
            transport=transport,
        )
        self._stopped = False

    async def status(self) -> dict:
        try:
            response = await self.http.get("/api/tags", timeout=5)
            response.raise_for_status()
        except httpx.HTTPError:
            return {"running": False, "models": [], "ready": False}
        models = [entry["name"] for entry in response.json()["models"]]
        wanted = self.model if ":" in self.model else f"{self.model}:latest"
        return {"running": True, "models": models, "ready": wanted in models}

    def _tool_specs(self) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                },
            }
            for tool in self.tools.tools.values()
        ]

    async def reply(self, turn: Turn) -> AsyncIterator[str]:
        self._stopped = False
        messages: list[dict] = [
            {"role": "system", "content": system_prompt(self.user_name)},
            *({"role": m["role"], "content": m["text"]} for m in recent_history(turn.history)),
            {"role": "user", "content": f"{context_block(turn)}\n\n{turn.text}"},
        ]
        wrote = False
        for _ in range(MAX_ROUNDS):
            answer: dict = {"role": "assistant", "content": "", "tool_calls": []}
            async for piece in self._stream(messages):
                if self._stopped:
                    return
                if text := piece.get("content"):
                    if wrote and not answer["content"]:
                        yield "\n\n"
                    wrote = True
                    answer["content"] += text
                    yield text
                answer["tool_calls"] += piece.get("tool_calls") or []
            if not answer["tool_calls"]:
                return
            messages.append(answer)
            for call in answer["tool_calls"]:
                function = call["function"]
                result = await self.tools.call(function["name"], function.get("arguments") or {})
                if self._stopped:
                    return
                messages.append(
                    {"role": "tool", "tool_name": function["name"], "content": result.text}
                )
                if result.picture:
                    # Ollama only takes pictures from the user's side of the chat.
                    data = base64.b64encode(result.picture).decode()
                    messages.append(
                        {
                            "role": "user",
                            "content": "<context>\nThe picture\n</context>",
                            "images": [data],
                        }
                    )
        raise BrainError("The local model kept using tools without finishing, so I stopped it.")

    async def _stream(self, messages: list[dict]) -> AsyncIterator[dict]:
        body = {
            "model": self.model,
            "messages": messages,
            "tools": self._tool_specs(),
            "stream": True,
            "options": {"num_ctx": CONTEXT_TOKENS},
            "keep_alive": "5m",
        }
        try:
            async with self.http.stream("POST", "/api/chat", json=body) as response:
                if response.status_code == 404:
                    raise BrainError(
                        f"The local model {self.model} isn't downloaded. "
                        f"Run: ollama pull {self.model}",
                        "not_ready",
                    )
                if response.is_error:
                    detail = (await response.aread()).decode(errors="replace")[:300]
                    raise BrainError(f"The local model failed: {detail}")
                async for line in response.aiter_lines():
                    if line:
                        piece = json.loads(line)
                        if "error" in piece:
                            raise BrainError(f"The local model failed: {piece['error']}")
                        yield piece.get("message", {})
        except httpx.ConnectError as error:
            raise BrainError(
                "The local model isn't running. Start Ollama and try again.", "not_ready"
            ) from error
        except httpx.HTTPError as error:
            raise BrainError(f"The local model stopped responding: {error}") from error

    async def prepare(self) -> None:
        pass  # Loading the model early would hold graphics memory for nothing.

    async def stop(self) -> None:
        self._stopped = True

    async def close(self) -> None:
        await self.http.aclose()
