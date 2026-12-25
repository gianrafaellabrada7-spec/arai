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

from ..appearance.look import THEMES
from ..assistant import Assistant
from ..brain import account
from ..brain.base import BrainError

log = logging.getLogger(__name__)

ORIGINS = ["http://tauri.localhost", "https://tauri.localhost", "tauri://localhost"]
DEVELOPMENT_ORIGIN = "http://localhost:1420"
# Sent by the dashboard, the one window that records, plays sound and opens the camera.
ATTACH_AUDIO = "attach-audio"


class Server:
    def __init__(self, data_dir: Path, token: str, *, development: bool = False):
        self.token = token
        self.origins = [*ORIGINS, *([DEVELOPMENT_ORIGIN] if development else [])]
        self.windows: dict[ServerConnection, asyncio.Queue[str | bytes]] = {}
        self.audio_window: ServerConnection | None = None
        self.assistant = Assistant(data_dir, self.broadcast)
        self.methods = self._methods()

    def broadcast(self, event: str, data: dict) -> None:
        message = json.dumps({"event": event, "data": data})
        for queue in self.windows.values():
            queue.put_nowait(message)

    def _methods(self) -> dict[str, Callable[..., Any | Awaitable[Any]]]:
        a = self.assistant
        gate = a.gate
        voice = a.voice
        camera = a.camera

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

        def send(text: str, conversation_id: str | None = None) -> dict:
            sent = a.send(text, conversation_id)
            voice.quiet()
            return sent

        async def stop() -> None:
            voice.quiet()
            await a.stop()

        def set_conversation(conversation_id: str | None) -> None:
            voice.conversation_id = conversation_id

        return {
            "overview": a.overview,
            "chat.send": send,
            "chat.stop": stop,
            "stop_everything": a.stop_everything,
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
            "create.state": a.space.state,
            "create.add": lambda shape: a.space.add(shape).id,
            "create.update": lambda id, changes: a.space.update(id, changes).model_dump(),
            "create.reshape": lambda id, outline, drawn: a.space.reshape(id, outline, drawn).id,
            "create.duplicate": lambda id: a.space.duplicate(id).id,
            "create.remove": lambda id: a.space.remove(id).id,
            "create.clear": lambda: a.space.clear(),
            "create.select": lambda id: a.space.select(id),
            "create.undo": lambda: a.space.undo(),
            "create.redo": lambda: a.space.redo(),
            "appearance.themes": lambda: THEMES,
            "appearance.change": lambda changes: a.look.change(changes),
            "appearance.reset": a.look.reset,
            "appearance.save": lambda name: a.look.save(name),
            "appearance.use": lambda name: a.look.use(name),
            "appearance.forget": lambda name: a.look.forget(name),
            "appearance.choose_picture": lambda path: a.look.choose_picture(path),
            "appearance.picture": a.look.picture,
            "voice.status": voice.status,
            "voice.install": voice.install,
            "voice.cancel_install": voice.cancel_install,
            "voice.remove": voice.remove,
            "voice.press": lambda check=False: voice.press(check),
            "voice.release": voice.release,
            "voice.end": voice.quiet,
            "voice.mute": lambda on: voice.mute(on),
            "voice.preview": voice.preview,
            "voice.played": lambda id: voice.played(id),
            "voice.mic_open": lambda open: voice.mic_changed(open),
            "voice.mic_failed": lambda problem: voice.mic_failed(problem),
            "voice.conversation": set_conversation,
            "camera.ask": camera.ask,
            "camera.changed": lambda uses: camera.changed(uses),
            "camera.photo": lambda id, image="", problem="": camera.photo(id, image, problem),
            "camera.off": camera.shut_off,
            "screen.windows_aside": a.screen.windows_aside,
        }

    async def _answer(self, raw: str) -> str:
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

        queue: asyncio.Queue[str | bytes] = asyncio.Queue()
        self.windows[connection] = queue
        queue.put_nowait(json.dumps({"event": "ready", "data": {}}))

        async def send() -> None:
            while True:
                await connection.send(await queue.get())

        async def handle(raw: str) -> None:
            queue.put_nowait(await self._answer(raw))

        sender = asyncio.create_task(send())
        requests: set[asyncio.Task] = set()
        try:
            async for raw in connection:
                if isinstance(raw, bytes):
                    # Sound from the microphone. Only the window that offered to do this sends it.
                    if self.audio_window is connection:
                        self.assistant.voice.feed(raw)
                    continue
                if raw == ATTACH_AUDIO:
                    self.audio_window = connection
                    self.assistant.voice.attach(queue.put_nowait)
                    self.assistant.camera.attach()
                    continue
                # Each request runs on its own, so Stop works while another one waits.
                task = asyncio.create_task(handle(raw))
                requests.add(task)
                task.add_done_callback(requests.discard)
        except ConnectionClosed:
            pass
        finally:
            del self.windows[connection]
            if self.audio_window is connection:
                self.audio_window = None
                self.assistant.voice.detach()
                self.assistant.camera.detach()
            sender.cancel()

    async def run(self, port: int, ready: Callable[[int], None], stop: asyncio.Event) -> None:
        async with serve(
            self._window, "127.0.0.1", port, origins=self.origins, max_size=2**20
        ) as server:
            ready(server.sockets[0].getsockname()[1])
            voice = asyncio.create_task(self.assistant.voice.apply_settings())
            await stop.wait()
            voice.cancel()
            await self.assistant.close()
