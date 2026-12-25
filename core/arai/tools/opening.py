"""Find files in the folders the user added, and open them on the screen."""

import asyncio
import os
import shutil
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

from ..permissions.gate import Action, Level, PermissionGate
from ..permissions.paths import folder_keys, folders_in, is_private
from .files import FOLDER_LABEL, locate, parameters, path_parameters
from .registry import Prepared, Tool

MAX_FOUND = 15
MAX_SEARCHED = 300_000
SEARCH_SECONDS = 8.0
CLOSE_ENOUGH = 0.72
SKIPPED_FOLDERS = {"node_modules", "__pycache__", "venv", "site-packages", "$recycle.bin"}

# Opening these only shows them. Anything not listed here or below might start a program.
DOCUMENTS = set(
    ".pdf .doc .docx .xls .xlsx .ppt .pptx .odt .ods .odp .rtf .csv .epub .zip "
    ".png .jpg .jpeg .gif .bmp .webp .heic .tif .tiff "
    ".mp3 .wav .m4a .flac .ogg .mp4 .mkv .mov .avi .webm".split()
)
# Windows would run some of these, so ARAI always opens them in an editor instead.
TEXT = set(
    ".txt .md .log .py .ipynb .c .h .cpp .hpp .cc .ino .cs .java .kt .rs .go .js .jsx .ts .tsx "
    ".html .css .json .yaml .yml .toml .ini .cfg .xml .sql .sh .ps1 .bat .cmd .tex .m .v .sv "
    ".vhd .vhdl .asm .s .svg".split()
)


def plain(text: str) -> str:
    """Lower case, without accents or punctuation, for comparing names."""
    letters = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(c if c.isalnum() else " " for c in letters if c.isascii()).split())


def closeness(wanted: str, name: str) -> float:
    """From 0 to 1. Speech recognition misspells names, so near misses count too."""
    found = plain(name)
    if not wanted or not found:
        return 0.0
    if wanted == found or wanted == plain(Path(name).stem):
        return 1.0
    words = found.split()
    if all(any(word.startswith(part) for word in words) for part in wanted.split()):
        return 0.95
    if wanted.replace(" ", "") in found.replace(" ", ""):
        return 0.9
    return SequenceMatcher(None, wanted, plain(Path(name).stem)).ratio()


def search(folders: list[Path], query: str, data_dir: Path) -> tuple[list[Path], bool]:
    """The best matches, newest first among equals, and whether everything was searched."""
    wanted = plain(query)
    deadline = time.monotonic() + SEARCH_SECONDS
    matches: list[tuple[float, float, Path]] = []
    waiting = [folder for folder in folders if folder.is_dir()]
    seen = set(waiting)
    searched = 0
    for folder in waiting:
        if (score := closeness(wanted, folder.name)) >= CLOSE_ENOUGH:
            matches.append((score, 0.0, folder))
    while waiting:
        folder = waiting.pop(0)
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue  # Windows doesn't let the user look in there either.
        for entry in entries:
            searched += 1
            if searched > MAX_SEARCHED or time.monotonic() > deadline:
                return _best(matches), False
            path = Path(entry.path)
            if entry.name.startswith((".", "~$")) or is_private(path, data_dir):
                continue
            is_folder = entry.is_dir(follow_symlinks=False)
            if is_folder and entry.name.lower() not in SKIPPED_FOLDERS and path not in seen:
                seen.add(path)
                waiting.append(path)
            if (score := closeness(wanted, entry.name)) >= CLOSE_ENOUGH:
                changed = entry.stat(follow_symlinks=False).st_mtime
                matches.append((score, changed, path))
    return _best(matches), True


def _best(matches: list[tuple[float, float, Path]]) -> list[Path]:
    matches.sort(key=lambda match: match[:2], reverse=True)
    return [path for _, _, path in matches[:MAX_FOUND]]


def describe(path: Path) -> str:
    try:
        changed = datetime.fromtimestamp(path.stat().st_mtime).strftime("%d %b %Y %H:%M")
    except OSError:
        return str(path)
    return f"{path} ({'folder' if path.is_dir() else 'file'}, changed {changed})"


# Starting programs


def show_with_default_app(path: Path) -> None:
    if sys.platform != "win32":
        raise ValueError("ARAI can only open files on Windows.")
    os.startfile(path)


def start_editor(program: Path, path: Path) -> None:
    # A list of arguments, never a command line, so no file name can become a command.
    subprocess.Popen([os.fspath(program), os.fspath(path)], close_fds=True)


def find_vs_code() -> Path | None:
    candidates = []
    if command := shutil.which("code"):
        candidates.append(Path(command).resolve().parent.parent / "Code.exe")
    for root, inside in (("LOCALAPPDATA", "Programs"), ("PROGRAMFILES", ".")):
        if base := os.environ.get(root):
            candidates.append(Path(base) / inside / "Microsoft VS Code" / "Code.exe")
    return next((path for path in candidates if path.is_file()), None)


def notepad() -> Path:
    return Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "notepad.exe"


def opening_tools(data_dir: Path, gate: PermissionGate) -> list[Tool]:
    def find_files(arguments: dict) -> Prepared:
        query = arguments["name"]
        if not plain(query):
            raise ValueError("Say part of the file's name.")
        folders = [Path(name).resolve() for name in folders_in(gate.grants())]
        if not folders:
            raise ValueError(
                "The user hasn't added any folders yet. They can do that in Settings, under "
                "Folders. Until then, open a file by its full path."
            )

        async def run() -> str:
            found, complete = await asyncio.to_thread(search, folders, query, data_dir)
            lines = [describe(path) for path in found] or ["Nothing with a name like that."]
            if not complete:
                lines.append("(There were too many files to look through all of them.)")
            return "\n".join(lines)

        detail = f"“{query}” in:\n" + "\n".join(map(str, folders))
        return Prepared(Action("find_files", Level.SAFE, "Look for a file", detail), run)

    def allowed_in(path: Path, tool: str, title: str) -> Action:
        folder = path if path.is_dir() else path.parent
        return Action(
            tool,
            Level.CHANGES,
            title,
            str(path),
            grant_keys=folder_keys("read", folder),
            grant_label=FOLDER_LABEL.format(folder),
        )

    def opening(path: Path, action: Action, start) -> Prepared:
        def work() -> None:
            # A link may have been swapped in while the user was deciding.
            if path.resolve() != path or not path.exists():
                raise ValueError("That file changed or moved in the meantime.")
            start()

        async def run() -> str:
            await asyncio.to_thread(work)
            return f"Opened {path}"

        return Prepared(action, run)

    def open_file(arguments: dict) -> Prepared:
        path = locate("open_file", "Open a file", arguments["path"], data_dir)
        if isinstance(path, Prepared):
            return path
        if not path.exists():
            raise ValueError("There is nothing at that path.")
        if path.is_dir():
            action = allowed_in(path, "open_file", "Open a folder")
            return opening(path, action, lambda: show_with_default_app(path))
        kind = path.suffix.lower()
        if kind in TEXT:
            action = allowed_in(path, "open_file", "Open a file")
            return opening(path, action, lambda: start_editor(find_vs_code() or notepad(), path))
        if kind in DOCUMENTS:
            action = allowed_in(path, "open_file", "Open a file")
        else:
            action = Action(
                "open_file",
                Level.RISKY,
                "Open a file that may run a program",
                str(path),
                reason="Only allow this if you know what this file does.",
            )
        return opening(path, action, lambda: show_with_default_app(path))

    def open_in_vs_code(arguments: dict) -> Prepared:
        path = locate("open_in_vs_code", "Open in VS Code", arguments["path"], data_dir)
        if isinstance(path, Prepared):
            return path
        if not path.exists():
            raise ValueError("There is nothing at that path.")
        program = find_vs_code()
        if program is None:
            raise ValueError("VS Code isn't installed on this PC.")
        action = allowed_in(path, "open_in_vs_code", "Open in VS Code")
        return opening(path, action, lambda: start_editor(program, path))

    return [
        Tool(
            "find_files",
            "Find files and folders by name in the folders the user has added. Use it when the "
            "user names a file without its full path. Spelling can be rough.",
            parameters(name="Part of the name, without the full path"),
            find_files,
        ),
        Tool(
            "open_file",
            "Open a file or folder on the user's screen in its usual app. Code and text open in "
            "an editor and never run. This does not tell you what is in the file.",
            path_parameters(),
            open_file,
        ),
        Tool(
            "open_in_vs_code",
            "Open a project folder or a file in VS Code.",
            path_parameters(),
            open_in_vs_code,
        ),
    ]
