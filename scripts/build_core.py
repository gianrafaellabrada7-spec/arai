"""Package ARAI Core as a program the desktop app can start without Python installed.

Run from anywhere:  uv run --project core python scripts/build_core.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "core" / "build"
TARGET = ROOT / "app" / "src-tauri" / "core"


def main() -> None:
    PyInstaller.__main__.run(
        [
            str(ROOT / "core" / "packaging" / "arai_core.py"),
            "--name=arai-core",
            "--onedir",
            "--noconfirm",
            "--clean",
            f"--paths={ROOT / 'core'}",
            f"--workpath={BUILD / 'work'}",
            f"--specpath={BUILD}",
            f"--distpath={BUILD / 'out'}",
            # The Claude program is a data file inside this package.
            "--collect-all=claude_agent_sdk",
            # keyring finds its Windows store through package metadata.
            "--collect-submodules=keyring.backends",
            "--copy-metadata=keyring",
            "--copy-metadata=mcp",
            # The speech engines bring their own libraries and pronunciation data.
            "--collect-all=sherpa_onnx",
            "--collect-all=kokoro_onnx",
            "--collect-all=espeakng_loader",
            "--collect-all=phonemizer",
            "--copy-metadata=kokoro-onnx",
            "--collect-data=arai",
        ]
    )
    shutil.rmtree(TARGET, ignore_errors=True)
    shutil.copytree(BUILD / "out" / "arai-core", TARGET, symlinks=True)
    program = TARGET / ("arai-core.exe" if sys.platform == "win32" else "arai-core")
    subprocess.run([program, "--self-check"], check=True)


if __name__ == "__main__":
    main()
