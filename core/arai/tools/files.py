"""Read folders and text files, and create new ones. Nothing here deletes or moves files."""

import asyncio
import os
import tempfile
from pathlib import Path

from ..permissions.gate import Action, Level
from ..permissions.paths import PathNotAllowed, folder_keys, is_private, resolve
from .registry import Prepared, Tool

MAX_READ_BYTES = 200_000
MAX_LISTED = 300
PREVIEW_CHARACTERS = 4000
FOLDER_LABEL = "Read and open files in {}"


def parameters(**about: str) -> dict:
    """Arguments that are all text and all needed."""
    return {
        "type": "object",
        "properties": {k: {"type": "string", "description": v} for k, v in about.items()},
        "required": list(about),
        "additionalProperties": False,
    }


def path_parameters(**about: str) -> dict:
    return parameters(path="Full path on this PC", **about)


def blocked(tool: str, title: str, detail: str, reason: str) -> Prepared:
    async def never() -> str:
        raise AssertionError("A blocked action must not run.")

    return Prepared(Action(tool, Level.BLOCKED, title, detail, reason=reason), never)


def locate(tool: str, title: str, raw: str, data_dir: Path) -> Path | Prepared:
    """The real path, or a refusal if ARAI never goes there."""
    try:
        path = resolve(raw)
    except PathNotAllowed as error:
        return blocked(tool, title, raw, str(error))
    if is_private(path, data_dir):
        reason = "This place can hold passwords or keys, so ARAI never opens it."
        return blocked(tool, title, str(path), reason)
    return path


def file_tools(data_dir: Path) -> list[Tool]:
    def reading(tool: str, title: str, path: Path, folder: Path) -> Action:
        return Action(
            tool,
            Level.CHANGES,
            title,
            str(path),
            grant_keys=folder_keys("read", folder),
            grant_label=FOLDER_LABEL.format(folder),
            reason="What ARAI reads is sent to Claude, unless you use the local model.",
        )

    def list_folder(arguments: dict) -> Prepared:
        path = locate("list_folder", "Look inside a folder", arguments["path"], data_dir)
        if isinstance(path, Prepared):
            return path

        def work() -> str:
            entries = sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            lines = [f"[folder] {e.name}" if e.is_dir() else e.name for e in entries[:MAX_LISTED]]
            if len(entries) > MAX_LISTED:
                lines.append(f"... and {len(entries) - MAX_LISTED} more")
            return "\n".join(lines) or "The folder is empty."

        async def run() -> str:
            return await asyncio.to_thread(work)

        return Prepared(reading("list_folder", "Look inside a folder", path, path), run)

    def read_file(arguments: dict) -> Prepared:
        path = locate("read_file", "Read a file", arguments["path"], data_dir)
        if isinstance(path, Prepared):
            return path

        def work() -> str:
            if not path.is_file():
                raise ValueError("There is no file at that path.")
            with path.open("rb") as file:
                data = file.read(MAX_READ_BYTES + 1)
            if b"\0" in data:
                raise ValueError("This isn't a text file, and ARAI can only read text for now.")
            text = data[:MAX_READ_BYTES].decode("utf-8", errors="replace")
            if len(data) > MAX_READ_BYTES:
                text += "\n[The rest of this file was too long to read.]"
            return text

        async def run() -> str:
            return await asyncio.to_thread(work)

        return Prepared(reading("read_file", "Read a file", path, path.parent), run)

    def create_folder(arguments: dict) -> Prepared:
        path = locate("create_folder", "Create a folder", arguments["path"], data_dir)
        if isinstance(path, Prepared):
            return path

        async def run() -> str:
            path.mkdir(parents=True)
            return f"Created {path}"

        action = Action(
            "create_folder",
            Level.CHANGES,
            "Create a folder",
            str(path),
            grant_keys=folder_keys("create", path.parent),
            grant_label=f"Create files and folders in {path.parent}",
        )
        return Prepared(action, run)

    def write_file(arguments: dict) -> Prepared:
        content = arguments["content"]
        path = locate("write_file", "Write a file", arguments["path"], data_dir)
        if isinstance(path, Prepared):
            return path
        if path.is_dir():
            raise ValueError("There is already a folder at that path.")
        replacing = path.exists()
        preview = content[:PREVIEW_CHARACTERS]
        if len(content) > PREVIEW_CHARACTERS:
            preview += f"\n... and {len(content) - PREVIEW_CHARACTERS} more characters"
        detail = f"{path}\n\n{preview}"

        def create() -> str:
            path.parent.mkdir(parents=True, exist_ok=True)
            # "x" fails if the file appeared after the user was asked, so nothing is overwritten.
            with path.open("x", encoding="utf-8", newline="\n") as file:
                file.write(content)
            return f"Created {path}"

        def replace() -> str:
            handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".arai-")
            try:
                with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
                    file.write(content)
                os.replace(temporary, path)
            except BaseException:
                Path(temporary).unlink(missing_ok=True)
                raise
            return f"Replaced {path}"

        async def run() -> str:
            return await asyncio.to_thread(replace if replacing else create)

        if replacing:
            action = Action(
                "write_file",
                Level.RISKY,
                "Replace an existing file",
                detail,
                reason="The current contents of this file will be lost.",
            )
        else:
            action = Action(
                "write_file",
                Level.CHANGES,
                "Create a file",
                detail,
                grant_keys=folder_keys("create", path.parent),
                grant_label=f"Create files and folders in {path.parent}",
            )
        return Prepared(action, run)

    return [
        Tool("list_folder", "List what is in a folder on this PC.", path_parameters(),
             list_folder),
        Tool("read_file", "Read a text file on this PC.", path_parameters(), read_file),
        Tool("create_folder", "Create a new folder on this PC.", path_parameters(),
             create_folder),
        Tool("write_file",
             "Write a text file on this PC. Replacing an existing file always asks the user.",
             path_parameters(content="The complete contents of the file"), write_file),
    ]  # fmt: skip
