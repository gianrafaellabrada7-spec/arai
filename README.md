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
| Voice: push-to-talk, spoken replies you can interrupt, and "Hey ARAI" | Built |
| Camera and screen: ARAI takes one look when you ask about something in front of you | Built |
| Opening files, in folders you add or with your approval | Built |
| Changing its own settings and moving around its own app when you ask | Built |
| Create: a 3D space where ARAI makes objects you shape with your hands or the mouse | Built, see its limits below |
| Appearance: themes, your own colors, animated backgrounds or your own picture, the central visual, layout, text, and saved looks | Built |
| Opening other apps and controlling the PC | Planned, Phase 4 |
| Obsidian, tasks and project awareness | Planned, Phase 5 |

The microphone and the camera are off until you turn them on in Settings. Web search and web pages
need a Claude brain. The local model uses only the other tools.

## Install

You need 64-bit Windows 10 or 11, and about 1 GB of free space (5 GB while setting up voice). Python and Node.js are not needed.

1. Open the repository's **Releases** page, download the newest `ARAI_..._x64-setup.exe`, and run
   it.
2. Windows may say "Windows protected your PC", because the installer isn't signed with a paid
   certificate. Choose **More info**, then **Run anyway**.
3. Open ARAI, go to **Settings**, and choose **Sign in to Claude**. Claude's own window opens your
   browser to finish. Come back and choose **Check again**. If Claude Code is already signed in on
   this PC, ARAI uses that sign-in and you can skip this step.

To also have a free local model, install [Ollama](https://ollama.com/download) and run
`ollama pull gemma4:12b`. ARAI uses it when you choose it, or when Claude can't be reached.

## Set up voice

1. In **Settings**, under **Voice**, choose **Download voice** (1.85 GB, once). It takes about 2.7 GB
   of disk space, and about 3 GB of memory while voice is on.
2. Tick **Use voice**. Tick **Answer to "Hey ARAI"** as well if you want to call it by name.
3. Choose **Check how well ARAI hears you** and read some of the 50 phrases to see how accurate it is
   with your voice and microphone.

4. Pick **ARAI's voice** and choose **Hear this voice**. The "More natural" ones are the newer model.
   The British ones sound more like a butler, but more robotic too.

If you had voice in version 0.2, only the 915 MB of new files are downloaded.

Two models listen to you: one is best at English and Filipino, the other knows Bisaya. ARAI's brain
gets both versions when they differ, and works out what you meant.

Everything you say is turned into text on this PC. A Claude brain gets the text, never the sound.

## Use

- **Ctrl+Shift+Space** shows or hides the floating window.
- **Ctrl+Alt+A** is push-to-talk. Hold it while you speak, or tap it and ARAI listens until you stop.
- Say something while ARAI is talking and it stops to listen. "Stop" or "tama na" ends it.
- To talk back and forth without pressing anything, tick **Keep the conversation going** in Settings.
  ARAI then listens again after every reply. Say "goodbye", press **End**, or stay quiet for 5 minutes
  to end it. "Stop" while ARAI is talking only ends that reply. The microphone stays open the whole
  time, and ARAI answers anyone it hears.
- **Ctrl+Shift+F12** stops whatever ARAI is doing and turns the microphone off. So does **Stop what
  ARAI is doing** in the tray menu.
- Closing a window keeps ARAI in the tray. Choose **Quit** in the tray menu to end it.

ARAI searches the web and its own memory without asking. It asks before reading a folder you haven't
allowed, creating or replacing a file, saving a memory, opening a web page, or looking through the
camera or at your screen. It can't delete files
or run commands.

## Ask ARAI to change itself

Say or type it: "enable camera", "talk a bit faster", "use George's voice", "keep the conversation
going", "open settings", "start hand control", "hide the small window", "mute yourself".

Turning things off happens at once. Turning on something that lets ARAI hear, see or send more also
happens at once when your own message asks for it. If ARAI read a file, a web page or your screen
first, or you didn't mention it, you get a card to approve instead. Folders, API keys and spending
can only be changed by you, in Settings.

## Let ARAI see, and open files

- **Camera:** tick **Use the camera** in Settings, then ask something like "what am I holding?" ARAI
  asks first, opens the camera, takes one photo, and closes it. A light in both windows shows when the
  camera is on, and **Turn off** closes it at once.
- **Screen:** ask "what's on my screen?" ARAI asks first, moves its own windows out of the picture,
  and takes one screenshot of the screen your mouse is on.
- **Files:** in Settings, under **Folders and other permissions**, choose **Add a folder**. ARAI may
  find, read and open files there without asking. Elsewhere it asks each time. Code and scripts open
  in VS Code or Notepad and are never run. Programs and unusual files always need your approval.

The chat shows each picture ARAI took until your next message. With a Claude brain that picture goes to Anthropic with your
question. The local model keeps it on this PC, if it can see pictures.

## Create things with your hands

1. Ask ARAI, by voice or text: "create a box 20 cm wide", "make it twice as tall", "paint it red",
   "undo that". The **Create** page opens by itself. You can also add shapes there.
2. In **Settings**, tick **Use the camera**. Then choose **Use my hands** on the Create page.
3. Pinch your thumb and finger, or close your fist, to take hold:

| Hands | What happens |
|---|---|
| One, on an object | Moves it |
| Two, one of them on an object | Stretches it: hands side by side for one side, one above the other for height, diagonal for every side |
| One, on empty space | Turns the view |
| Two, on empty space | Zooms |

The mouse works too: click an object and drag its handles, or type exact sizes. Everything is saved
as you go. You can also change an object's look (hologram, solid,
wireframe, glass, metal or glow), place and turn it exactly, and duplicate it.

**Make your own shapes.** There are 27 ready shapes, from boxes to gears, springs and moons. With an
object selected, **Shape** on the right changes:

| Setting | For example |
|---|---|
| Sides | 6 turns a square into a hexagon. For stars, gears and stairs it counts points, teeth and steps |
| Top % | 50 makes the top half as wide, 0 makes a point |
| Twist and hole | Twisted columns, nuts and washers |
| **Edit corners** | Pull a dot with the mouse, or pinch it, to move that corner. Pull a small dot to add a corner. Drop a corner on the next one to remove it. On round shapes this changes the outline that is spun, so a cylinder can become a vase |

**Ask for anything else.** "Make a rocket with red fins", "look up what the Eiffel Tower looks like and
build it". ARAI draws outlines and puts parts together, up to 60 in one object, which then moves and
stretches as one. With Claude as the brain it can search the web first. It reads descriptions and
measurements there, not pictures, so detailed things come out simplified.

**Hand settings** on the same page, or asking ARAI, changes how hand control feels:

| If | Change |
|---|---|
| Pinches are missed, or things are grabbed by accident | **Taking hold** to Easy, or to Firm |
| The pointer shakes, or lags behind | **Following** to Steady, or to Quick |
| Your arms get tired, or small moves are hard | **Hand movement** to Small, or to Wide |
| You want even sizes and places | **Snap to** 1, 5 or 10 cm |

**Hand look** and **Space look**, in the same place, change the colors: one for each hand, the marker's
shape and size (or your whole hand drawn in the space), and the 3D space's own background and floor.
You can ask for these too: "make my hands pink", "put stars behind the 3D space". They are saved with
your looks on the Appearance page.

Limits for now: single parts of a model can't be edited by hand (ask ARAI), hands can't turn an object (ask ARAI or use the mouse), and
hands far from the camera may be missed. Hands are found on this PC, and the camera picture isn't sent
anywhere for this.

## Make it look like yours

Open **Appearance** in the sidebar. Everything shows at once in both windows.

- **Colors:** pick one of nine themes, or your own accent, second accent and background.
- **Background:** plain, glow, grid, stars, or your own picture, with dimming and blur. It shows behind
  the 3D space too. ARAI keeps a smaller copy of the picture on this PC, so you can move the original.
- **Central visual:** array, dots or wave, in any size from 60% to 140%.
- **Layout and text:** corners, sidebar side, chat width, font, text size, and animations on or off.
- **Saved looks:** give a look a name, and go back to it later.

You can also just ask: "make the background dark purple", "use bigger text", "save this look as Night",
"go back to the original look". ARAI can't choose a picture for you.

Words, warnings and the microphone and camera lights always stay readable. If a color or picture would
hide them, ARAI shifts the shade or makes the panel behind them more solid.

## When something goes wrong

- **"Claude isn't signed in"**: Settings, then Sign in to Claude.
- **"Your Claude usage limit has been reached"**: ARAI shares your plan's limits. Wait, choose a
  lighter Claude model in Settings, or switch to the local model.
- **The local model isn't ready**: Settings says whether Ollama is stopped or the model is missing.
- **ARAI stops itself while talking**: it is hearing its own voice. Use a headset, or untick **Stop
  talking when I speak**.
- **No sound from the microphone**: in Windows Settings, under Privacy & security, Microphone, let
  desktop apps use it.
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
