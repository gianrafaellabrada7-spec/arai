"""The record of everything ARAI did, tried to do, or was stopped from doing."""

import sqlite3
from collections.abc import Callable

from ..database import now


class ActivityLog:
    def __init__(self, db: sqlite3.Connection, on_change: Callable[[dict], None]):
        self.db = db
        self.on_change = on_change

    def _get(self, entry_id: int) -> dict:
        return dict(self.db.execute("SELECT * FROM activity WHERE id = ?", (entry_id,)).fetchone())

    def start(self, tool: str, level: str, title: str, detail: str, decision: str) -> int:
        cursor = self.db.execute(
            "INSERT INTO activity (created_at, tool, level, title, detail, decision, outcome)"
            " VALUES (?, ?, ?, ?, ?, ?, 'pending')",
            (now(), tool, level, title, detail, decision),
        )
        self.on_change(self._get(cursor.lastrowid))
        return cursor.lastrowid

    def update(
        self,
        entry_id: int,
        *,
        decision: str | None = None,
        outcome: str | None = None,
        note: str | None = None,
    ) -> None:
        self.db.execute(
            "UPDATE activity SET decision = coalesce(?, decision),"
            " outcome = coalesce(?, outcome), note = coalesce(?, note) WHERE id = ?",
            (decision, outcome, note, entry_id),
        )
        row = self.db.execute("SELECT * FROM activity WHERE id = ?", (entry_id,)).fetchone()
        if row:  # The user may have cleared the log while the action ran.
            self.on_change(dict(row))

    def all(self, limit: int = 200) -> list[dict]:
        rows = self.db.execute("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(row) for row in rows]

    def clear(self) -> None:
        self.db.execute("DELETE FROM activity")

    def close_interrupted(self) -> None:
        """Entries left pending by a crash or shutdown have an unknown result."""
        self.db.execute(
            "UPDATE activity SET outcome = 'unknown', note = 'ARAI closed before this finished.'"
            " WHERE outcome = 'pending'"
        )
