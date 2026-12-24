# ARAI

ARAI (pronounced "Array", from Araphel + AI) is a personal desktop assistant for Windows. It lives
in a full dashboard and a small floating window, and asks before it changes anything.

## What works today, and what doesn't yet

| Part | State |
|---|---|
| Chat in the dashboard and the floating window, with saved history | Built |
| Three brains you can switch between: Claude on your plan, Claude with an API key, a local model | Built |
| Memory you can see, edit and delete | Built |
| Approval cards, saved permissions and the activity log | Built |
| Tools: list a folder, read a text file, create a folder, create a text file, search memory, save a memory, search the web, open a web page | Built |
| Voice and "Hey ARAI" | Planned, Phase 2 |
| Camera and screen | Planned, Phase 3 |
| Opening apps and controlling the PC | Planned, Phase 4 |
| Obsidian, tasks and project awareness | Planned, Phase 5 |

ARAI has no microphone, camera or screen access in this version. Web search and web pages need a
Claude brain. The local model uses only the other tools.

## Install

You need 64-bit Windows 10 or 11, and about 1 GB of free space. Python and Node.js are not needed.

1. Open the repository's **Releases** page, download the newest `ARAI_..._x64-setup.exe`, and run
   it.
2. Windows may say "Windows protected your PC", because the installer isn't signed with a paid
   certificate. Choose **More info**, then **Run anyway**.
3. Open ARAI, go to **Settings**, and choose **Sign in to Claude**. Claude's own window opens your
   browser to finish. Come back and choose **Check again**. If Claude Code is already signed in on
   this PC, ARAI uses that sign-in and you can skip this step.

To also have a free local model, install [Ollama](https://ollama.com/download) and run
`ollama pull gemma4:12b`. ARAI uses it when you choose it, or when Claude can't be reached.

## Use

- **Ctrl+Shift+Space** shows or hides the floating window.
- **Ctrl+Shift+F12** stops whatever ARAI is doing. So do the Stop buttons and the tray menu.
- Closing a window keeps ARAI in the tray. Choose **Quit** in the tray menu to end it.

ARAI searches the web and its own memory without asking. It asks before reading a folder you haven't
allowed, creating or replacing a file, saving a memory, or opening a web page. It can't delete files
or run commands.

## When something goes wrong

- **"Claude isn't signed in"**: Settings, then Sign in to Claude.
- **"Your Claude usage limit has been reached"**: ARAI shares your plan's limits. Wait, choose a
  lighter Claude model in Settings, or switch to the local model.
- **The local model isn't ready**: Settings says whether Ollama is stopped or the model is missing.
- **Anything else**: the log is `%APPDATA%\ARAI\arai.log`.

Your chats, memories and activity stay in `%APPDATA%\ARAI`. Uninstalling ARAI leaves that folder,
so delete it yourself if you want everything gone. An API key, if you add one, is kept in Windows
Credential Manager. What you write to a Claude brain is sent to Anthropic, along with the memories
ARAI finds relevant.

## Work on ARAI

You need [uv](https://docs.astral.sh/uv/), Node.js 24, and Rust with the Visual Studio C++ build
tools.

```powershell
cd app
npm install
npm run tauri dev
```

Tests: `uv run pytest` in `core`, and `npm test` in `app`. To build the installer:

```powershell
uv run --project core python scripts/build_core.py
cd app
npm run tauri -- build --config src-tauri/tauri.release.conf.json
```

Every push builds the installer on GitHub, installs it on a clean Windows machine, and uses it
through `scripts/test_installed_app.py`. If that passes and the version in
`app/src-tauri/tauri.conf.json` is new, it is published as a release. The reasons behind the design are in
[docs/decisions](docs/decisions).
