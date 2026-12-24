"""Settings and where ARAI keeps its files."""

import json
import os
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

BrainName = Literal["claude_plan", "claude_api", "local"]


def default_data_dir() -> Path:
    if override := os.environ.get("ARAI_DATA_DIR"):
        return Path(override)
    if sys.platform == "win32":
        return Path(os.environ["APPDATA"]) / "ARAI"
    return Path.home() / ".local" / "share" / "arai"


class Settings(BaseModel):
    brain: BrainName = "claude_plan"
    claude_model: str = Field("claude-opus-5-6", min_length=1, max_length=100)
    local_model: str = Field("gemma4:12b", min_length=1, max_length=100)
    ollama_url: str = "http://127.0.0.1:11434"
    fall_back_to_local: bool = True
    api_monthly_cap_usd: float = Field(20.0, ge=0, le=10_000)
    user_name: str = Field("", max_length=60)

    @field_validator("ollama_url")
    @classmethod
    def local_address_only(cls, value: str) -> str:
        # The local brain promises that nothing leaves this PC.
        from urllib.parse import urlsplit

        parts = urlsplit(value)
        if parts.scheme != "http" or parts.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("The local model address must be on this PC.")
        return value.rstrip("/")


class SettingsStore:
    def __init__(self, path: Path):
        self.path = path
        self.current = self._load()

    def _load(self) -> Settings:
        try:
            return Settings.model_validate_json(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return Settings()
        except ValueError:
            # Keep the unreadable file so nothing the user set is lost.
            self.path.replace(self.path.with_suffix(".broken.json"))
            return Settings()

    def update(self, changes: dict) -> Settings:
        unknown = set(changes) - set(Settings.model_fields)
        if unknown:
            raise ValueError(f"Unknown setting: {', '.join(sorted(unknown))}")
        updated = Settings.model_validate({**self.current.model_dump(), **changes})
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(updated.model_dump(), indent=2), encoding="utf-8")
        temporary.replace(self.path)
        self.current = updated
        return updated
