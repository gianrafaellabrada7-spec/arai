"""The single SQLite file behind history, memory, permissions and the activity log."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE conversations (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    text TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('complete', 'stopped', 'failed')),
    brain TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX messages_by_conversation ON messages(conversation_id);
CREATE TABLE memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE VIRTUAL TABLE memories_index USING fts5(text, content='memories', content_rowid='id');
CREATE TRIGGER memories_added AFTER INSERT ON memories BEGIN
    INSERT INTO memories_index(rowid, text) VALUES (new.id, new.text);
END;
CREATE TRIGGER memories_removed AFTER DELETE ON memories BEGIN
    INSERT INTO memories_index(memories_index, rowid, text) VALUES ('delete', old.id, old.text);
END;
CREATE TRIGGER memories_changed AFTER UPDATE ON memories BEGIN
    INSERT INTO memories_index(memories_index, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO memories_index(rowid, text) VALUES (new.id, new.text);
END;
CREATE TABLE activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, tool TEXT NOT NULL,
    level TEXT NOT NULL, title TEXT NOT NULL, detail TEXT NOT NULL,
    decision TEXT NOT NULL, outcome TEXT NOT NULL, note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE grants (key TEXT PRIMARY KEY, label TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE api_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, cost_usd REAL NOT NULL
);
"""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def open_database(path: Path | str) -> sqlite3.Connection:
    connection = sqlite3.connect(path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    # Deleted memories and chats should not linger in the file's free pages.
    connection.execute("PRAGMA secure_delete = ON")
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version == 0:
        connection.executescript(f"BEGIN;{SCHEMA}PRAGMA user_version = {SCHEMA_VERSION};COMMIT;")
    elif version > SCHEMA_VERSION:
        raise RuntimeError("This data was saved by a newer version of ARAI. Please update ARAI.")
    return connection
