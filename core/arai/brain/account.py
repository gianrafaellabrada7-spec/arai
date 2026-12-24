"""Claude sign-in and the optional API key.

Sign-in is done entirely by the Claude program that comes with the Agent SDK, in
its own window and the user's browser. ARAI never sees or stores that login.
"""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import claude_agent_sdk
import keyring
import keyring.errors

KEY_SERVICE = "ARAI"
KEY_NAME = "claude-api-key"

# Any of these would silently move usage off the user's plan or to another server.
OVERRIDES = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_PROFILE",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
)


def clear_overrides() -> None:
    """Remove inherited Claude credentials from this process only."""
    for name in OVERRIDES:
        os.environ.pop(name, None)


def claude_program() -> Path:
    name = "claude.exe" if sys.platform == "win32" else "claude"
    return Path(claude_agent_sdk.__file__).parent / "_bundled" / name


async def sign_in_status() -> dict:
    """Whether Claude is signed in, and on which plan."""
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    try:
        process = await asyncio.create_subprocess_exec(
            claude_program(), "auth", "status", "--json",
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            **options,
        )  # fmt: skip
        output, _ = await asyncio.wait_for(process.communicate(), 30)
        data = json.loads(output)
    except (OSError, TimeoutError, ValueError):
        return {"signed_in": False, "plan": None, "error": "Couldn't check the Claude sign-in."}
    return {
        "signed_in": bool(data.get("loggedIn")),
        "plan": data.get("subscriptionType"),
        "error": None,
    }


def open_sign_in() -> None:
    """Open Claude's own sign-in in a separate window."""
    options = {"creationflags": subprocess.CREATE_NEW_CONSOLE} if sys.platform == "win32" else {}
    subprocess.Popen([claude_program(), "auth", "login", "--claudeai"], **options)


def get_api_key() -> str | None:
    try:
        return keyring.get_password(KEY_SERVICE, KEY_NAME)
    except keyring.errors.KeyringError:
        return None


def set_api_key(key: str) -> None:
    key = key.strip()
    if not key.startswith("sk-ant-api"):
        raise ValueError("That doesn't look like a Claude API key. They start with sk-ant-api.")
    try:
        keyring.set_password(KEY_SERVICE, KEY_NAME, key)
    except keyring.errors.KeyringError as error:
        raise ValueError("Windows couldn't save the key safely, so it was not stored.") from error


def delete_api_key() -> None:
    try:
        keyring.delete_password(KEY_SERVICE, KEY_NAME)
    except keyring.errors.PasswordDeleteError:
        pass  # Nothing was stored.
