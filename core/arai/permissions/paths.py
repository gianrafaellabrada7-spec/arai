"""Which files and folders ARAI may touch."""

import os
import sys
from pathlib import Path

PRIVATE_NAMES = {
    ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".claude", ".git-credentials",
    ".netrc", "_netrc", ".npmrc", ".pypirc", ".claude.json", "credentials.json",
    "login data", "logins.json", "key4.db", "cookies", "web data", "local state",
}  # fmt: skip
PRIVATE_SUFFIXES = {".pem", ".pfx", ".p12", ".kdbx", ".ppk"}
PRIVATE_WINDOWS_PARTS = {
    ("appdata", "local", "microsoft", "credentials"),
    ("appdata", "roaming", "microsoft", "credentials"),
    ("appdata", "roaming", "microsoft", "protect"),
    ("appdata", "local", "microsoft", "vault"),
}


class PathNotAllowed(ValueError):
    pass


def resolve(raw: str) -> Path:
    """Turn a path from the model into a real local path, following links."""
    text = raw.strip()
    if not text or "\0" in text:
        raise PathNotAllowed("That isn't a usable path.")
    # Opening a network path makes Windows send sign-in details to that server.
    if text.startswith(("\\\\", "//")):
        raise PathNotAllowed("ARAI doesn't open network paths.")
    if sys.platform == "win32" and ":" in os.path.splitdrive(text)[1]:
        raise PathNotAllowed("That isn't a usable path.")
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise PathNotAllowed("Use the full path, starting from the drive or root folder.")
    resolved = path.resolve()
    if str(resolved).startswith("\\\\"):
        raise PathNotAllowed("ARAI doesn't open network paths.")
    return resolved


def is_private(path: Path, data_dir: Path) -> bool:
    """Places that hold passwords, keys or ARAI's own permissions."""
    parts = tuple(part.lower() for part in path.parts)
    if path.is_relative_to(data_dir.resolve()):
        return True
    if any(part in PRIVATE_NAMES for part in parts) or path.suffix.lower() in PRIVATE_SUFFIXES:
        return True
    if parts[-1] == ".env" or parts[-1].startswith(".env."):
        return True
    return any(
        parts[i : i + len(private)] == private
        for private in PRIVATE_WINDOWS_PARTS
        for i in range(len(parts))
    )


def folder_keys(kind: str, folder: Path) -> tuple[str, ...]:
    """Permission keys for a folder and every folder above it, narrowest first."""
    return tuple(f"{kind}:{os.path.normcase(p)}" for p in (folder, *folder.parents))


def folders_in(grants: list[dict]) -> list[str]:
    """The folders the user has let ARAI read, without the ones inside another."""
    folders = [Path(g["key"].split(":", 1)[1]) for g in grants if g["key"].startswith("read:")]
    return [
        os.fspath(folder)
        for folder in sorted(folders)
        if not any(folder != other and folder.is_relative_to(other) for other in folders)
    ]
