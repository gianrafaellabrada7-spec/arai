"""The private connection between ARAI Core and its windows.

One WebSocket on this PC only. Each launch uses a new random token, and pages
from any other origin are refused, so a website can't talk to ARAI.
"""

import asyncio
import hmac
import json
import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from ..assistant import Assistant
from ..brain import account
from ..brain.base import BrainError

log = logging.getLogger(__name__)

ORIGINS = ["http://tauri.localhost", "https://tauri.localhost", "tauri://localhost"]
DEVELOPMENT_ORIGIN = "http://localhost:1420"


class Server:
    def __init__(self, data_dir: Path, token: str, *, development: bool = False):
        self.token = token
        self.origins = [*ORIGINS, *([DEVELOPMENT_ORIGIN] if development else [])]
        self.windows: dict[ServerConnection, asyncio.Queue[str]] = {}
        self.assistant = Assistant(data_dir, self.broadcast)
        self.methods = self._methods()

    def broadcast(self, event: str, data: dict) -> None:
        message = json.dumps({"event": event, "data": data})
        for queue in self.windows.values():
            queue.put_nowait(message)

    def _methods(self) -> dict[str, Callable[..., Any | Awaitable[Any]]]:
        a = self.assistant
        gate = a.gate

        def add_memory(text: str) -> dict:
            memory = a.memory.add(text)
            self.broadcast("memory.changed", {})
            return memory

        def rename(id: str, title: str) -> None:
            if not (title := title.strip()[:100]):
                raise ValueError("The title is empty.")
            a.history.rename(id, title)
            self.broadcast("conversations.changed", {})

        async def set_key(key: str) -> None:
            await a.drop_brain()
            account.set_api_key(key)

        async def delete_key() -> None:
            await a.drop_brain()
            account.delete_api_key()

        async def sign_in() -> None:
            await a.drop_brain()
            account.open_sign_in()

        return {
            "overview": a.overview,
            "chat.send": lambda text, conversation_id=None: a.send(text, conversation_id),
            "chat.stop": a.stop,
            "conversations.list": a.history.all,
            "conversations.messages": lambda id: a.history.messages(id),
            "conversations.rename": rename,
            "conversations.delete": lambda id: a.delete_conversation(id),
            "memory.list": a.memory.all,
            "memory.add": add_memory,
            "memory.update": lambda id, text: a.change_memory(id, text),
            "memory.delete": lambda id: a.change_memory(id, None),
            "activity.list": a.log.all,
            "activity.clear": a.log.clear,
            "approvals.answer": lambda id, answer: gate.answer(id, answer),
            "grants.list": gate.grants,
            "grants.remove": lambda key: gate.remove_grant(key),
            "grants.allow_folder": lambda path: a.allow_folder(path),
            "settings.update": lambda changes: a.update_settings(changes),
            "claude.status": account.sign_in_status,
            "claude.sign_in": sign_in,
            "api_key.set": set_key,
            "api_key.delete": delete_key,
            "local.status": a.local_status,
        }

    async def _answer(self, raw: str | bytes) -> str:
        request_id = None
        try:
            request = json.loads(raw)
            request_id = request["id"]
            method = self.methods[request["method"]]
            result = method(**request.get("params", {}))
            if asyncio.iscoroutine(result):
                result = await result
            return json.dumps({"id": request_id, "result": result})
        except ValidationError as error:
            problem = error.errors()[0]
            where = ".".join(str(part) for part in problem["loc"])
            text = f"{where}: {problem['msg'].removeprefix('Value error, ')}"
        except (ValueError, BrainError) as error:
            text = str(error)
        except (KeyError, TypeError):
            log.exception("A window sent a request ARAI doesn't understand")
            text = "ARAI didn't understand that request."
        except Exception:
            log.exception("A request failed")
            text = "Something inside ARAI broke. The log has the details."
        return json.dumps({"id": request_id, "error": text})

    async def _window(self, connection: ServerConnection) -> None:
        try:
            first = await asyncio.wait_for(connection.recv(), 5)
            supplied = json.loads(first)["token"]
            allowed = hmac.compare_digest(supplied.encode(), self.token.encode())
        except (TimeoutError, ConnectionClosed, ValueError, KeyError, TypeError, AttributeError):
            allowed = False
        if not allowed:
            await connection.close(1008, "Not allowed")
            return

        queue: asyncio.Queue[str] = asyncio.Queue()
        self.windows[connection] = queue
        queue.put_nowait(json.dumps({"event": "ready", "data": {}}))

        async def send() -> None:
            while True:
                await connection.send(await queue.get())

        async def handle(raw: str | bytes) -> None:
            queue.put_nowait(await self._answer(raw))

        sender = asyncio.create_task(send())
        requests: set[asyncio.Task] = set()
        try:
            async for raw in connection:
                # Each request runs on its own, so Stop works while another one waits.
                task = asyncio.create_task(handle(raw))
                requests.add(task)
                task.add_done_callback(requests.discard)
        except ConnectionClosed:
            pass
        finally:
            del self.windows[connection]
            sender.cancel()

    async def run(self, port: int, ready: Callable[[int], None], stop: asyncio.Event) -> None:
        async with serve(
            self._window, "127.0.0.1", port, origins=self.origins, max_size=2**20
        ) as server:
            ready(server.sockets[0].getsockname()[1])
            await stop.wait()
            await self.assistant.close()
