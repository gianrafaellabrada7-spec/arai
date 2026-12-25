"""ARAI Core: runs each conversation turn and ties the modules together."""

import asyncio
import contextlib
import logging
import os
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from . import __version__
from .appearance.look import Look
from .appearance.tools import appearance_tools
from .brain import account
from .brain.base import Brain, BrainError, Turn
from .brain.claude import ClaudeBrain
from .brain.local import LocalBrain
from .config import BRAIN_SETTINGS, CAMERA_SETTINGS, VOICE_SETTINGS, SettingsStore
from .create.space import Space
from .create.tools import create_tools
from .database import open_database
from .history import History
from .memory.store import MemoryStore
from .permissions.activity import ActivityLog
from .permissions.gate import Action, PermissionGate
from .permissions.paths import folder_keys, is_private, resolve
from .tools.files import FOLDER_LABEL, file_tools
from .tools.memory import memory_tools
from .tools.opening import opening_tools
from .tools.own import App, own_tools
from .tools.registry import ToolRegistry
from .tools.vision import vision_tools
from .usage import ApiUsage
from .vision.camera import Camera
from .vision.screen import Screen
from .voice.models import ModelStore
from .voice.service import Voice

log = logging.getLogger(__name__)

MAX_MESSAGE_CHARACTERS = 200_000


class Assistant:
    def __init__(self, data_dir: Path, tell_windows: Callable[[str, dict], None]):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = data_dir

        def broadcast(event: str, data: dict) -> None:
            tell_windows(event, data)
            self.voice.on_event(event, data)

        self.voice = Voice(self, tell_windows, ModelStore(data_dir / "voice"))
        self.broadcast = broadcast
        self.settings = SettingsStore(data_dir / "settings.json")
        self.look = Look(data_dir / "appearance", self.settings, broadcast)
        self.camera = Camera(lambda: self.settings.current.camera_enabled, broadcast)
        self.screen = Screen(broadcast)
        self.db = open_database(data_dir / "arai.db")
        self.history = History(self.db)
        self.memory = MemoryStore(self.db)
        self.usage = ApiUsage(self.db)
        self.log = ActivityLog(self.db, lambda entry: broadcast("activity.changed", entry))
        self.log.close_interrupted()
        self.gate = PermissionGate(self.db, self.log, broadcast)
        self.space = Space(data_dir / "create.json", lambda s: broadcast("create.changed", s))
        self.tools = ToolRegistry(self.gate, self._tool_running)
        self.tools.add(
            *file_tools(data_dir),
            *opening_tools(data_dir, self.gate),
            *memory_tools(self.memory, lambda: broadcast("memory.changed", {})),
            *vision_tools(self.camera, self.screen, self._show_picture),
            *create_tools(self.space),
        )
        app = App(
            settings=lambda: self.settings.current,
            change=self.update_settings,
            change_after_reply=self._change_after_reply,
            own_words=lambda: "" if self._read_outside else self._words,
            go=self._go,
        )
        own = [*own_tools(app), *appearance_tools(self.look)]
        self._own_tools = {tool.name for tool in own}
        self.tools.add(*own)
        self.state = {"state": "idle", "detail": ""}
        self._brain: Brain | None = None
        self._running_brain: Brain | None = None
        self._turn: asyncio.Task | None = None
        self._active: dict | None = None
        self._tools_ran = False
        self._stopping = False
        # What the user said in this turn, and whether ARAI has read anything else since.
        self._words = ""
        self._read_outside = False
        self._later: dict = {}
        self._changing: asyncio.Task | None = None

    # State shown by the central visual

    def _set_state(self, state: str, detail: str = "") -> None:
        self.state = {"state": state, "detail": detail}
        self.broadcast("state.changed", self.state)

    def _show_picture(self, source: str, jpeg: str) -> None:
        """Let the user see what ARAI saw, until the next message."""
        chat = self._active["conversation_id"] if self._active else None
        self.broadcast("picture.taken", {"conversation_id": chat, "source": source, "jpeg": jpeg})

    def _tool_running(self, action: Action) -> None:
        self._tools_ran = True
        if action.tool not in self._own_tools:
            self._read_outside = True
        self._set_state("executing", action.title)

    # What ARAI may do to its own app

    def _change_after_reply(self, changes: dict) -> None:
        self._later.update(changes)

    def _reply_ended(self, _turn: asyncio.Task) -> None:
        changes, self._later = self._later, {}
        if changes:
            self._changing = asyncio.create_task(self._change_now(changes))

    async def _change_now(self, changes: dict) -> None:
        try:
            await self.update_settings(changes)
        except ValueError as error:
            self.broadcast("notice", {"text": f"A setting didn't change: {error}"})

    def _go(self, action: str) -> None:
        if action == "mute_microphone":
            self.voice.mute_after_reply()
        elif action == "end_conversation":
            self.voice.conversing = False
        else:
            self.broadcast("app.go", {"action": action})

    # Brains

    def make_brain(self, name: str) -> Brain:
        settings = self.settings.current
        if name == "local":
            return LocalBrain(
                tools=self.tools,
                url=settings.ollama_url,
                model=settings.local_model,
                user_name=settings.user_name,
            )
        common = {
            "tools": self.tools,
            "work_dir": self.data_dir / "workspace",
            "model": settings.claude_model,
            "user_name": settings.user_name,
            "spoken_model": settings.spoken_model,
        }
        if name == "claude_plan":
            return ClaudeBrain(**common)
        api_key = account.get_api_key()
        if not api_key:
            raise BrainError("Add your Claude API key in Settings first.", "signed_out")
        return ClaudeBrain(
            **common,
            api_key=api_key,
            budget_left=lambda: self.settings.current.api_monthly_cap_usd - self.usage.this_month(),
            record_cost=self.usage.record,
        )

    async def drop_brain(self) -> None:
        """Start the next turn with a new brain, holding nothing from earlier ones."""
        if self.busy:
            raise ValueError("Wait for the current reply to finish, or stop it first.")
        brain, self._brain = self._brain, None
        if brain is not None:
            await brain.close()

    async def prepare_brain(self) -> None:
        """Start the brain while the user is still talking, so the answer comes sooner."""
        if self.busy:
            return
        with contextlib.suppress(Exception):  # The turn itself will explain any problem.
            if self._brain is None:
                self._brain = self.make_brain(self.settings.current.brain)
            await self._brain.prepare()

    # Conversation turns

    @property
    def busy(self) -> bool:
        return self._turn is not None and not self._turn.done()

    @property
    def active(self) -> dict | None:
        """The reply being written now, for a window that opens halfway through."""
        return self._active

    def send(
        self,
        text: str,
        conversation_id: str | None,
        *,
        spoken: bool = False,
        heard_also: str = "",
    ) -> dict:
        text = text.strip()
        if not text:
            raise ValueError("The message is empty.")
        if len(text) > MAX_MESSAGE_CHARACTERS:
            raise ValueError("That message is too long.")
        if self.busy:
            raise ValueError("ARAI is still working on the last message.")
        if conversation_id is None:
            conversation_id = self.history.create(text)["id"]
        elif not self.history.exists(conversation_id):
            raise ValueError("That conversation no longer exists.")
        earlier = self.history.messages(conversation_id)
        message = self.history.add(conversation_id, "user", text)
        self.broadcast("message.added", message)
        self.broadcast("conversations.changed", {})
        turn = Turn(
            conversation_id=conversation_id,
            text=text,
            reply_id=uuid4().hex,
            history=earlier,
            memories=[item["text"] for item in self.memory.search(text)],
            local_time=datetime.now().astimezone().strftime("%A %d %B %Y, %H:%M (UTC%z)"),
            spoken=spoken,
            heard_also=heard_also,
        )
        self._stopping = False
        self._words = f"{text}\n{heard_also}"
        self._read_outside = False
        self._turn = asyncio.create_task(self._run(turn))
        self._turn.add_done_callback(self._reply_ended)
        return {"conversation_id": conversation_id, "reply_id": turn.reply_id}

    async def _run(self, turn: Turn) -> None:
        self._tools_ran = False
        self._active = {
            "id": turn.reply_id,
            "conversation_id": turn.conversation_id,
            "role": "assistant",
            "text": "",
        }
        name = self.settings.current.brain
        status = "complete"
        problem = ""
        self._set_state("processing")
        try:
            try:
                await self._stream(name, turn)
            except BrainError as error:
                if not await self._can_fall_back(name, error):
                    raise
                self.broadcast("notice", {"text": f"{error} Using the local model for this reply."})
                name = "local"
                await self._stream(name, turn)
        except BrainError as error:
            status, problem = "failed", str(error)
        except asyncio.CancelledError:
            status = "stopped"
            raise
        except Exception:
            log.exception("A turn failed unexpectedly")
            status, problem = "failed", "Something inside ARAI broke. The log has the details."
        finally:
            if self._stopping:
                status, problem = "stopped", ""
            text = self._active["text"].strip()
            if not text:
                text = {"stopped": "Stopped.", "failed": problem}.get(status, "(No answer.)")
            elif problem:
                text = f"{text}\n\n{problem}"
            self._active = None
            if self.history.exists(turn.conversation_id):
                saved = self.history.add(
                    turn.conversation_id,
                    "assistant",
                    text,
                    status=status,
                    brain=name,
                    message_id=turn.reply_id,
                )
                self.broadcast("message.added", saved)
                self.broadcast("conversations.changed", {})
            self._set_state("error" if status == "failed" else "idle", problem)

    async def _stream(self, name: str, turn: Turn) -> None:
        temporary = name != self.settings.current.brain
        if temporary:
            brain = self.make_brain(name)
        else:
            if self._brain is None:
                self._brain = self.make_brain(name)
            brain = self._brain
        self._running_brain = brain
        try:
            async with contextlib.aclosing(brain.reply(turn)) as pieces:
                async for piece in pieces:
                    if self._stopping:
                        continue  # Read to the end so the session stays usable.
                    if self.state["state"] != "replying":
                        self._set_state("replying")
                    self._active["text"] += piece
                    self.broadcast(
                        "message.delta",
                        {
                            "id": turn.reply_id,
                            "conversation_id": turn.conversation_id,
                            "text": piece,
                        },
                    )
        finally:
            self._running_brain = None
            if temporary:
                await brain.close()

    async def _can_fall_back(self, name: str, error: BrainError) -> bool:
        # Once text was shown or a tool ran, starting over could repeat an action.
        if (
            name == "local"
            or error.kind not in ("offline", "limit")
            or not self.settings.current.fall_back_to_local
            or self._active["text"]
            or self._tools_ran
            or self._stopping
        ):
            return False
        return (await self.local_status())["ready"]

    async def stop(self) -> None:
        """Stop the reply, refuse anything waiting for approval, and start nothing new."""
        if not self.busy:
            return
        self._stopping = True
        self.gate.stop_all()
        if self._running_brain is not None:
            await self._running_brain.stop()
        _, still_running = await asyncio.wait({self._turn}, timeout=5)
        if still_running:
            self._turn.cancel()
            await asyncio.wait({self._turn}, timeout=5)

    # Things the windows can ask for

    async def local_status(self) -> dict:
        brain = self.make_brain("local")
        try:
            return await brain.status()
        finally:
            await brain.close()

    async def update_settings(self, changes: dict) -> dict:
        if set(changes) & BRAIN_SETTINGS:
            await self.drop_brain()
        if changes.get("voice_enabled") and not self.voice.models.ready():
            raise ValueError("Download the voice files first.")
        updated = self.settings.update(changes).model_dump()
        self.broadcast("settings.changed", updated)
        if set(changes) & CAMERA_SETTINGS:
            self.camera.shut_off()  # Whatever still needs it opens it again, if it may.
        if set(changes) & VOICE_SETTINGS:
            await self.voice.apply_settings()
        return updated

    async def delete_conversation(self, conversation_id: str) -> None:
        if self._active and self._active["conversation_id"] == conversation_id:
            await self.stop()
        await self.drop_brain()
        self.history.delete(conversation_id)
        self.broadcast("conversations.changed", {})

    async def change_memory(self, memory_id: int, text: str | None) -> None:
        """Edit a memory, or delete it when text is None."""
        await self.drop_brain()  # So the old wording isn't still in the model's session.
        if text is None:
            self.memory.delete(memory_id)
        else:
            self.memory.update(memory_id, text)
        self.broadcast("memory.changed", {})

    def allow_folder(self, raw: str) -> None:
        folder = resolve(raw)
        if not folder.is_dir():
            raise ValueError("That folder doesn't exist on this PC.")
        if folder.parent == folder:
            raise ValueError("Choose a folder, not a whole drive.")
        if is_private(folder, self.data_dir):
            raise ValueError("That place can hold passwords or keys, so ARAI never opens it.")
        self.gate.add_grant(folder_keys("read", folder)[0], FOLDER_LABEL.format(folder))

    def overview(self) -> dict:
        return {
            "version": __version__,
            "state": self.state,
            "active": self._active,
            "approvals": self.gate.pending(),
            "settings": self.settings.current.model_dump(),
            "api_spent_usd": self.usage.this_month(),
            "has_api_key": account.get_api_key() is not None,
            "voice": self.voice.status(),
            "camera": self.camera.status(),
            "data_dir": os.fspath(self.data_dir),
        }

    async def stop_everything(self) -> None:
        """The emergency stop: no more talking, listening, watching or working."""
        self.voice.shut_off()
        self.camera.shut_off()
        await self.stop()

    async def close(self) -> None:
        await self.voice.close()
        await self.stop()
        await self.drop_brain()
        self.db.close()
