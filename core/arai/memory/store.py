"""Long-term memory: short facts the user chose to keep."""

import re
import sqlite3

from ..database import now

MAX_LENGTH = 2000


class MemoryStore:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    @staticmethod
    def _clean(text: str) -> str:
        text = text.strip()
        if not text:
            raise ValueError("A memory can't be empty.")
        if len(text) > MAX_LENGTH:
            raise ValueError(f"A memory can be at most {MAX_LENGTH} characters.")
        return text

    def all(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM memories ORDER BY updated_at DESC, id DESC")
        return [dict(row) for row in rows]

    def add(self, text: str) -> dict:
        stamp = now()
        cursor = self.db.execute(
            "INSERT INTO memories (text, created_at, updated_at) VALUES (?, ?, ?)",
            (self._clean(text), stamp, stamp),
        )
        return self.get(cursor.lastrowid)

    def get(self, memory_id: int) -> dict:
        row = self.db.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
        if row is None:
            raise ValueError("That memory no longer exists.")
        return dict(row)

    def update(self, memory_id: int, text: str) -> dict:
        self.db.execute(
            "UPDATE memories SET text = ?, updated_at = ? WHERE id = ?",
            (self._clean(text), now(), memory_id),
        )
        return self.get(memory_id)

    def delete(self, memory_id: int) -> None:
        self.db.execute("DELETE FROM memories WHERE id = ?", (memory_id,))

    def search(self, query: str, limit: int = 8) -> list[dict]:
        """Memories sharing any word with the query, best match first."""
        words = [word for word in re.findall(r"\w+", query) if len(word) > 1][:40]
        if not words:
            return []
        # Quoting each word keeps FTS operators in user text from being interpreted.
        expression = " OR ".join(f'"{word}"*' for word in words)
        rows = self.db.execute(
            "SELECT memories.* FROM memories_index JOIN memories"
            " ON memories.id = memories_index.rowid"
            " WHERE memories_index MATCH ? ORDER BY memories_index.rank LIMIT ?",
            (expression, limit),
        )
        return [dict(row) for row in rows]
