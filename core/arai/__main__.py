"""Start ARAI Core. The desktop app runs this and ends it by closing its input."""

import argparse
import asyncio
import json
import logging
import logging.handlers
import os
import sys
import threading
from pathlib import Path

from .brain import account
from .config import default_data_dir
from .server.app import Server


def self_check() -> int:
    """Confirm a packaged build has every part it needs."""
    program = account.claude_program()
    checks = {
        "claude program": program.is_file(),
        "database search": _database_works(),
        "secret storage": _secret_storage_works(),
        "speech engines": _speech_engines_work(),
    }
    for name, passed in checks.items():
        print(f"{'ok' if passed else 'MISSING'}: {name}")
    return 0 if all(checks.values()) else 1


def _database_works() -> bool:
    from .database import open_database
    from .memory.store import MemoryStore

    memory = MemoryStore(open_database(":memory:"))
    memory.add("self check")
    return len(memory.search("check")) == 1


def _speech_engines_work() -> bool:
    """Everything but the models, which are downloaded later."""
    import onnxruntime
    import sherpa_onnx
    from kokoro_onnx.tokenizer import Tokenizer

    from .voice.pronounce import pronounce

    tokenizer = Tokenizer()
    sounds = pronounce("Sige, hello.", lambda text: tokenizer.phonemize(text, "en-gb"))
    return "sˈiɡɛ" in sounds and "h" in sounds and bool(sherpa_onnx.version and onnxruntime)


def _secret_storage_works() -> bool:
    import keyring

    if sys.platform != "win32":
        return True
    return (
        "WinVault" in type(keyring.get_keyring()).__name__
        or "Chainer" in type(keyring.get_keyring()).__name__
    )


def set_up_logging(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(
        data_dir / "arai.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


async def serve(data_dir: Path, port: int, token: str, development: bool) -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()

    def wait_for_parent() -> None:
        sys.stdin.buffer.read()  # Returns when the desktop app closes or crashes.
        loop.call_soon_threadsafe(stop.set)

    threading.Thread(target=wait_for_parent, daemon=True).start()
    server = Server(data_dir, token, development=development)
    await server.run(
        port, lambda actual: print("ARAI_READY " + json.dumps({"port": actual}), flush=True), stop
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="arai-core")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--development", action="store_true")
    parser.add_argument("--self-check", action="store_true")
    options = parser.parse_args()
    if options.self_check:
        sys.exit(self_check())
    token = os.environ.pop("ARAI_TOKEN", "")
    if len(token) < 32:
        sys.exit("ARAI Core is started by the ARAI app, not on its own.")
    account.clear_overrides()
    data_dir = options.data_dir or default_data_dir()
    set_up_logging(data_dir)
    asyncio.run(serve(data_dir, options.port, token, options.development))


if __name__ == "__main__":
    main()
