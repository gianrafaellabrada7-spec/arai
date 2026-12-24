"""The permission gate. Every tool call passes through here before it runs.

This is ordinary code on purpose: the model can ask for an action, but it cannot
change the level of that action or answer the approval on the user's behalf.
"""

import asyncio
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from uuid import uuid4

from ..database import now
from .activity import ActivityLog

APPROVAL_TIMEOUT_SECONDS = 300


class Level(StrEnum):
    SAFE = "safe"
    CHANGES = "changes"
    RISKY = "risky"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class Action:
    tool: str
    level: Level
    title: str
    detail: str
    # Saved permissions that would cover this action, narrowest first. Only used for CHANGES.
    grant_keys: tuple[str, ...] = ()
    grant_label: str = ""
    reason: str = ""


@dataclass(frozen=True)
class Decision:
    allowed: bool
    entry_id: int
    reason: str = ""


class PermissionGate:
    def __init__(
        self,
        db: sqlite3.Connection,
        log: ActivityLog,
        broadcast: Callable[[str, dict], None],
        timeout: float = APPROVAL_TIMEOUT_SECONDS,
    ):
        self.db = db
        self.log = log
        self.broadcast = broadcast
        self.timeout = timeout
        self._waiting: dict[str, tuple[dict, asyncio.Future[str]]] = {}

    # Saved permissions

    def grants(self) -> list[dict]:
        return [dict(row) for row in self.db.execute("SELECT * FROM grants ORDER BY label")]

    def add_grant(self, key: str, label: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO grants VALUES (?, ?, ?)", (key, label, now()))
        self.broadcast("grants.changed", {})

    def remove_grant(self, key: str) -> None:
        self.db.execute("DELETE FROM grants WHERE key = ?", (key,))
        self.broadcast("grants.changed", {})

    def has_grant(self, keys: tuple[str, ...]) -> bool:
        query = "SELECT 1 FROM grants WHERE key = ?"
        return any(self.db.execute(query, (key,)).fetchone() for key in keys)

    # Decisions

    def pending(self) -> list[dict]:
        return [request for request, _ in self._waiting.values()]

    async def check(self, action: Action) -> Decision:
        def record(decision: str) -> int:
            return self.log.start(action.tool, action.level, action.title, action.detail, decision)

        if action.level is Level.BLOCKED:
            entry = record("blocked")
            self.log.update(entry, outcome="not run", note=action.reason)
            return Decision(False, entry, action.reason or "ARAI never does this.")
        if action.level is Level.SAFE:
            return Decision(True, record("automatic"))
        if action.level is Level.CHANGES and self.has_grant(action.grant_keys):
            return Decision(True, record("allowed earlier"))

        entry = record("waiting")
        answer = await self._ask(action, entry)
        if answer in ("once", "always"):
            if answer == "always":
                self.add_grant(action.grant_keys[0], action.grant_label)
            self.log.update(entry, decision="approved")
            return Decision(True, entry)
        self.log.update(entry, decision=answer, outcome="not run")
        reasons = {
            "denied": "The user said no to this. Don't try it another way.",
            "expired": "The user didn't answer in time, so this did not run.",
            "stopped": "The user pressed stop.",
        }
        return Decision(False, entry, reasons[answer])

    async def _ask(self, action: Action, entry: int) -> str:
        can_remember = action.level is Level.CHANGES and bool(action.grant_keys)
        request = {
            "id": uuid4().hex,
            "level": action.level,
            "title": action.title,
            "detail": action.detail,
            "reason": action.reason,
            "always_label": action.grant_label if can_remember else None,
        }
        future: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self._waiting[request["id"]] = (request, future)
        self.broadcast("approval.requested", request)
        answer = "stopped"
        try:
            answer = await asyncio.wait_for(future, self.timeout)
        except TimeoutError:
            answer = "expired"
        except asyncio.CancelledError:
            self.log.update(entry, decision="stopped", outcome="not run")
            raise
        finally:
            del self._waiting[request["id"]]
            self.broadcast("approval.resolved", {"id": request["id"], "answer": answer})
        return answer

    def answer(self, request_id: str, answer: str) -> None:
        if request_id not in self._waiting:
            raise ValueError("That request is no longer waiting.")
        request, future = self._waiting[request_id]
        if answer not in ("once", "always", "denied"):
            raise ValueError("Unknown answer.")
        if answer == "always" and request["always_label"] is None:
            raise ValueError("This action has to be approved each time.")
        if not future.done():
            future.set_result(answer)

    def stop_all(self) -> None:
        for _, future in self._waiting.values():
            if not future.done():
                future.set_result("stopped")
