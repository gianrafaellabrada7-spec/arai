"""Saved conversations."""

import sqlite3
from uuid import uuid4

from .database import now


class History:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def all(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM conversations ORDER BY updated_at DESC")
        return [dict(row) for row in rows]

    def create(self, first_message: str) -> dict:
        title = " ".join(first_message.split())
        title = title if len(title) <= 60 else title[:57].rstrip() + "..."
        stamp = now()
        row = {"id": uuid4().hex, "title": title, "created_at": stamp, "updated_at": stamp}
        self.db.execute(
            "INSERT INTO conversations VALUES (:id, :title, :created_at, :updated_at)", row
        )
        return row

    def exists(self, conversation_id: str) -> bool:
        query = "SELECT 1 FROM conversations WHERE id = ?"
        return self.db.execute(query, (conversation_id,)).fetchone() is not None

    def rename(self, conversation_id: str, title: str) -> None:
        self.db.execute("UPDATE conversations SET title = ? WHERE id = ?", (title, conversation_id))

    def delete(self, conversation_id: str) -> None:
        self.db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))

    def messages(self, conversation_id: str) -> list[dict]:
        rows = self.db.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY rowid", (conversation_id,)
        )
        return [dict(row) for row in rows]

    def add(
        self,
        conversation_id: str,
        role: str,
        text: str,
        *,
        status: str = "complete",
        brain: str | None = None,
        message_id: str | None = None,
    ) -> dict:
        row = {
            "id": message_id or uuid4().hex,
            "conversation_id": conversation_id,
            "role": role,
            "text": text,
            "status": status,
            "brain": brain,
            "created_at": now(),
        }
        self.db.execute(
            "INSERT INTO messages VALUES"
            " (:id, :conversation_id, :role, :text, :status, :brain, :created_at)",
            row,
        )
        self.db.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (row["created_at"], conversation_id),
        )
        return row
