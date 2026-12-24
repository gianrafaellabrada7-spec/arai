"""Estimated API spending this month. Only used with an API key."""

import sqlite3
from datetime import datetime

from .database import now


class ApiUsage:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def record(self, cost_usd: float) -> None:
        self.db.execute(
            "INSERT INTO api_usage (created_at, cost_usd) VALUES (?, ?)", (now(), cost_usd)
        )

    def this_month(self) -> float:
        month = datetime.fromisoformat(now()).strftime("%Y-%m")
        query = "SELECT coalesce(sum(cost_usd), 0) FROM api_usage WHERE created_at LIKE ?"
        return self.db.execute(query, (f"{month}%",)).fetchone()[0]
