r"""Install ARAI on this Windows PC and use it the way a person would.

Made for the build server, which turns on remote debugging for ARAI's windows first. It uses
its own data folder and a stand-in for Ollama, so it needs no model and no Claude account:

  uv run --no-project --with playwright --with pillow \
    python scripts/test_installed_app.py FOLDER_WITH_THE_INSTALLER
"""

import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageGrab
from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PICTURES = ROOT / "pictures"
APP = Path(os.environ["LOCALAPPDATA"]) / "ARAI" / "arai.exe"
DEBUG_PORT = 9333


class StandInOllama(BaseHTTPRequestHandler):
    """Uses the tool that the question is about, then repeats what came back."""

    folder = ""
    note = ""
    pictures: list[bytes] = []

    def log_message(self, *_):
        pass

    def _send(self, body: dict) -> None:
        data = json.dumps(body).encode() + b"\n"
        self.send_response(200)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send({"models": [{"name": "gemma4:12b"}]})

    def do_POST(self):
        messages = json.loads(self.rfile.read(int(self.headers["content-length"])))["messages"]
        if "read aloud" in messages[-1]["content"]:
            self._send({"message": {"content": "A capacitor stores energy. It has two plates."}})
            return
        if pictures := messages[-1].get("images"):
            self.pictures.append(base64.b64decode(pictures[0]))
            self._send({"message": {"content": "Result: I see it."}})
            return
        if messages[-1]["role"] == "tool":
            self._send({"message": {"content": f"Result: {messages[-1]['content']}"}})
            return
        question = messages[-1]["content"]
        name, arguments = "create_folder", {"path": self.folder}
        if "enable camera" in question:
            name, arguments = "change_setting", {"setting": "camera_enabled", "value": "on"}
        elif "memory page" in question:
            name, arguments = "use_app", {"action": "memory"}
        elif "my screen" in question:
            name, arguments = "look_at_screen", {}
        elif "my camera" in question:
            name, arguments = "look_through_camera", {}
        elif "background" in question:
            name, arguments = "change_appearance", {"background": "#150a26"}
        elif "my note" in question:
            name, arguments = "open_file", {"path": self.note}
        call = {"function": {"name": name, "arguments": arguments}}
        self._send({"message": {"content": "On it.", "tool_calls": [call]}})


def running(program: str) -> bool:
    listed = subprocess.run(
        ["tasklist", "/FI", f"IMAGENAME eq {program}"],
        capture_output=True,
        text=True,
        check=True,
    )
    return program in listed.stdout


def start(data: Path) -> subprocess.Popen:
    return subprocess.Popen([APP], env={**os.environ, "ARAI_DATA_DIR": str(data)})


def windows(playwright) -> dict[str, Page]:
    """The app's two windows by name, once both have loaded."""
    deadline = time.monotonic() + 60
    while True:
        try:
            browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{DEBUG_PORT}")
            pages = [page for context in browser.contexts for page in context.pages]
            found = {p.evaluate("document.documentElement.dataset.window"): p for p in pages}
            if {"dashboard", "compact"} <= found.keys():
                return found
            browser.close()
        except Exception as error:
            if time.monotonic() > deadline:
                raise RuntimeError("ARAI's windows didn't open") from error
        if time.monotonic() > deadline:
            raise RuntimeError("ARAI's windows didn't open")
        time.sleep(1)


def stop(app: subprocess.Popen) -> None:
    """End the app abruptly, and check that ARAI Core doesn't stay behind."""
    app.kill()
    app.wait()
    deadline = time.monotonic() + 20
    while running("arai-core.exe"):
        assert time.monotonic() < deadline, "ARAI Core kept running after the app ended"
        time.sleep(0.5)


def first_run(playwright, folder: Path) -> None:
    pages = windows(playwright)
    page = pages["dashboard"]
    navigation = page.get_by_role("navigation")
    expect(page.get_by_text("Ready", exact=True)).to_be_visible(timeout=60_000)
    ImageGrab.grab().save(PICTURES / "desktop.png")

    navigation.get_by_text("Settings").click()
    expect(page.get_by_text("Claude isn't signed in on this PC.")).to_be_visible(timeout=60_000)
    page.get_by_text("Use the local model if Claude").click()
    expect(page.get_by_label("Use the local model if Claude")).not_to_be_checked()
    page.screenshot(path=PICTURES / "settings.png")

    navigation.get_by_text("Chat").click()
    page.get_by_label("Message ARAI").fill("Hello")
    page.get_by_label("Message ARAI").press("Enter")
    expect(page.get_by_text("Claude isn't signed in. Open Settings")).to_be_visible(timeout=90_000)
    print("ok: the packaged Claude program runs, and a missing sign-in is explained")

    navigation.get_by_text("Settings").click()
    page.get_by_label("Claude, with an API key").click()
    page.get_by_label("Claude API key").fill("sk-ant-api-not-a-real-key")
    page.get_by_role("button", name="Save key").click()
    expect(page.get_by_text("A key is saved")).to_be_visible()
    page.get_by_role("button", name="Remove key").click()
    expect(page.get_by_label("Claude API key")).to_be_visible()
    print("ok: a key can be stored in and removed from Windows Credential Manager")

    page.get_by_text("Free and private").click()
    expect(page.get_by_text("Ready to use.")).to_be_visible()
    navigation.get_by_text("Memory").click()
    page.get_by_label("New memory").fill("Prefers short answers")
    page.get_by_role("button", name="Remember").click()
    expect(page.get_by_role("listitem").get_by_text("Prefers short answers")).to_be_visible()

    page.get_by_role("button", name="New chat").click()
    page.get_by_label("Message ARAI").fill("Make a folder")
    page.get_by_label("Message ARAI").press("Enter")
    approval = page.get_by_role("alertdialog")
    expect(approval).to_contain_text(str(folder), timeout=30_000)
    expect(pages["compact"].get_by_role("alertdialog")).to_contain_text(str(folder))
    page.screenshot(path=PICTURES / "approval.png")
    assert not folder.exists(), "The folder was made before it was approved"
    approval.get_by_role("button", name="Allow once").click()
    expect(page.get_by_text("Result: Created")).to_be_visible(timeout=30_000)
    assert folder.is_dir(), "ARAI said it made the folder, but it isn't there"
    print("ok: an action waited for approval, then really happened")
    create(page)


def create(page: Page) -> None:
    """The build server's camera shows a test picture, so this finds no hands."""
    navigation = page.get_by_role("navigation")
    navigation.get_by_text("Create").click()
    page.get_by_role("button", name="Box", exact=True).click()
    page.get_by_label("Width").fill("35")
    page.get_by_label("Width").press("Enter")
    page.get_by_role("button", name="Undo").click()
    expect(page.get_by_label("Width")).to_have_value("20")
    page.get_by_role("button", name="Redo").click()
    expect(page.get_by_label("Width")).to_have_value("35")
    print("ok: a box can be made, resized and undone in the 3D space")

    page.get_by_label("Sides").fill("6")
    page.get_by_label("Sides").press("Enter")
    expect(page.get_by_label("Kind")).to_have_value("prism")
    page.get_by_role("button", name="Edit corners").click()
    page.get_by_role("button", name="Done", exact=True).click()
    page.screenshot(path=PICTURES / "hexagon.png")
    print("ok: a box can become a hexagon")

    page.get_by_role("button", name="Use my hands").click()
    expect(page.get_by_text("The camera is off")).to_be_visible()
    navigation.get_by_text("Settings").click()
    page.get_by_label("Use the camera").click()
    navigation.get_by_text("Create").click()
    page.get_by_role("button", name="Use my hands").click()
    expect(page.get_by_role("button", name="Stop using hands")).to_be_visible(timeout=60_000)
    expect(page.get_by_text("On: following your hands")).to_be_visible()
    page.screenshot(path=PICTURES / "create.png")
    page.get_by_role("button", name="Turn off").click()
    expect(page.get_by_role("button", name="Use my hands")).to_be_visible()
    expect(page.get_by_text("Off until needed")).to_be_visible()
    # Off again, because a later step checks that ARAI can't use a camera that is off.
    navigation.get_by_text("Settings").click()
    page.get_by_label("Use the camera").click()
    expect(page.get_by_label("Use the camera")).not_to_be_checked()
    print("ok: hand tracking starts, shows that the camera is on, and stops with it")


def second_run(playwright) -> None:
    pages = windows(playwright)
    page = pages["dashboard"]
    page.get_by_role("button", name="Make a folder", exact=True).click(timeout=60_000)
    expect(page.get_by_text("Result: Created")).to_be_visible()
    page.get_by_role("navigation").get_by_text("Memory").click()
    expect(page.get_by_text("Prefers short answers")).to_be_visible()
    page.get_by_role("navigation").get_by_text("Activity").click()
    expect(page.get_by_text("Create a folder")).to_be_visible()
    page.screenshot(path=PICTURES / "activity.png")
    print("ok: chats, memory and activity survived a restart")
    change_look(page, pages["compact"])
    look_and_open(page, pages["compact"])
    use_voice(page, pages["compact"])


CHOOSE_PICTURE = """async (path) => {
  const { port, token } = await window.__TAURI_INTERNALS__.invoke("core_connection");
  const socket = new WebSocket(`ws://127.0.0.1:${port}`);
  await new Promise((resolve) => (socket.onopen = resolve));
  socket.send(JSON.stringify({ token }));
  const method = "appearance.choose_picture";
  socket.send(JSON.stringify({ id: 1, method, params: { path } }));
  const answer = await new Promise((resolve) => {
    socket.onmessage = ({ data }) => JSON.parse(data).id === 1 && resolve(JSON.parse(data));
  });
  socket.close();
  return answer.error ?? "";
}"""


def change_look(page: Page, compact: Page) -> None:
    navigation = page.get_by_role("navigation")
    navigation.get_by_text("Appearance").click()
    page.get_by_role("button", name="Violet").click()
    page.get_by_role("button", name="Stars").click()
    for window in (page, compact):
        expect(window.locator("html")).to_have_css("--accent", "#b18cff")
        expect(window.locator(".behind-stars")).to_have_count(1)
    page.screenshot(path=PICTURES / "appearance.png")

    # Windows' own file window can't be pressed from here, so this hands over what it returns.
    photo = Path(StandInOllama.note).with_name("background.png")
    Image.linear_gradient("L").resize((1600, 1000)).save(photo)
    assert page.evaluate(CHOOSE_PICTURE, str(photo)) == ""
    photo.unlink()
    for window in (page, compact):
        expect(window.locator(".photo")).to_have_count(1, timeout=30_000)
    navigation.get_by_text("Chat").click()
    page.screenshot(path=PICTURES / "picture-background.png")
    compact.screenshot(path=PICTURES / "picture-background-compact.png")
    navigation.get_by_text("Appearance").click()
    page.get_by_label("Name for this look").fill("Mine")
    page.get_by_role("button", name="Save this look").click()
    expect(page.get_by_role("button", name="Use Mine")).to_be_visible()
    page.get_by_role("button", name="Back to the original look").click()
    expect(compact.locator(".photo")).to_have_count(0)
    expect(compact.locator("html")).to_have_css("--accent", "#22d8f5")
    print("ok: colors, a background picture and a saved look show in both windows")

    ask(page, "Make the background purple")
    expect(page.locator("html")).to_have_css("--night", "#150a26", timeout=30_000)
    print("ok: ARAI changed its own look when asked")


def ask(page: Page, question: str) -> None:
    page.get_by_role("button", name="New chat").click()
    page.get_by_label("Message ARAI").fill(question)
    page.get_by_label("Message ARAI").press("Enter")


def look_and_open(page: Page, compact: Page) -> None:
    ask(page, "What is on my screen?")
    page.get_by_role("alertdialog").get_by_role("button", name="Allow once").click()
    expect(page.get_by_alt_text("What ARAI saw on your screen")).to_be_visible(timeout=30_000)
    expect(page.get_by_text("Result: I see it.")).to_be_visible(timeout=30_000)
    page.screenshot(path=PICTURES / "screen.png")
    seen = Image.open(io.BytesIO(StandInOllama.pictures[-1]))
    seen.save(PICTURES / "screen-as-arai-saw-it.png")
    assert min(seen.size) >= 600 and len(seen.getcolors(2**24)) > 1, "The screenshot is empty"
    print("ok: ARAI saw the screen, after it was allowed to")

    ask(page, "What is in front of my camera?")
    expect(page.get_by_text("The camera is off. Turn it on in Settings")).to_be_visible()
    ask(page, "ARAI, enable camera")
    expect(page.get_by_text("Result: Changed. Use the camera: on")).to_be_visible(timeout=30_000)
    ask(page, "Open the memory page")
    expect(page.get_by_text("Prefers short answers")).to_be_visible(timeout=30_000)
    page.get_by_role("navigation").get_by_text("Settings").click()
    expect(page.get_by_label("Use the camera")).to_be_checked()
    print("ok: ARAI changed its own setting and opened its own page when asked")
    ask(page, "What is in front of my camera?")
    page.get_by_role("alertdialog").get_by_role("button", name="Allow once").click()
    expect(compact.get_by_label("Camera on")).to_be_visible(timeout=30_000)
    expect(page.get_by_alt_text("What ARAI saw on your camera")).to_be_visible(timeout=30_000)
    expect(page.get_by_text("Result: I see it.")).to_be_visible(timeout=30_000)
    page.screenshot(path=PICTURES / "camera.png")
    expect(page.get_by_text("Off until needed")).to_be_visible()
    expect(compact.get_by_label("Camera on")).to_have_count(0)
    print("ok: ARAI took one photo with the camera, then closed it")

    ask(page, "Open my note")
    page.get_by_role("alertdialog").get_by_role("button", name="Allow once").click()
    expect(page.get_by_text("Result: Opened")).to_be_visible(timeout=30_000)
    deadline = time.monotonic() + 20
    while not running("notepad.exe") and not running("Code.exe"):
        assert time.monotonic() < deadline, "ARAI said it opened the note, but no editor started"
        time.sleep(0.5)
    print("ok: ARAI opened a file")


def use_voice(page: Page, compact: Page) -> None:
    """The build server gives the browser a recording in place of a microphone."""
    page.get_by_role("navigation").get_by_text("Settings").click()
    page.get_by_role("button", name="Download voice").click()
    page.get_by_text("Use voice").click(timeout=900_000)
    print("ok: the voice files were downloaded and checked")
    expect(page.get_by_text("Hold Ctrl+Alt+A")).to_be_visible()
    expect(page.get_by_text("Off until you talk")).to_be_visible(timeout=120_000)
    page.get_by_text("Answer to “Hey ARAI”").click()
    page.get_by_text("Keep the conversation going").click()
    expect(page.get_by_text("On, waiting for")).to_be_visible(timeout=30_000)
    page.screenshot(path=PICTURES / "voice.png")
    expect(compact.get_by_text("Listening").first).to_be_visible(timeout=30_000)
    page.get_by_role("navigation").get_by_text("Chat").click()
    expect(page.get_by_text(re.compile("what is a capacitor", re.IGNORECASE)).first).to_be_visible(
        timeout=60_000
    )
    print("ok: ARAI woke up to its name and understood the question")
    expect(compact.get_by_text("Speaking")).to_be_visible(timeout=60_000)
    expect(compact.get_by_text("Listening").first).to_be_visible(timeout=60_000)
    expect(page.get_by_text("On, in a conversation")).to_be_visible()
    page.screenshot(path=PICTURES / "conversation.png")
    print("ok: ARAI spoke its reply, then listened again by itself")
    page.get_by_role("button", name="End", exact=True).click()
    expect(compact.get_by_text("Ready")).to_be_visible()
    expect(page.get_by_text("On, waiting for")).to_be_visible()
    print("ok: the conversation ended when asked")
    page.get_by_role("button", name="Turn off").click()
    expect(page.get_by_role("button", name="Turn on")).to_be_visible()
    expect(compact.get_by_label("Microphone on")).to_have_count(0)
    print("ok: turning the microphone off closes it")


def main() -> None:
    if sys.platform != "win32":
        sys.exit("This test installs the Windows app, so it only runs on Windows.")
    PICTURES.mkdir(exist_ok=True)
    installers = list(Path(sys.argv[1]).glob("*-setup.exe"))
    assert len(installers) == 1, f"Expected one installer, found {installers}"
    subprocess.run([installers[0], "/S"], check=True, timeout=300)
    assert APP.is_file(), f"The installer didn't create {APP}"
    print("ok: installed")

    work = Path(tempfile.mkdtemp()).resolve()
    StandInOllama.folder = str(work / "Made by ARAI")
    StandInOllama.note = str(work / "note.txt")
    Path(StandInOllama.note).write_text("A note", encoding="utf-8")
    ollama = ThreadingHTTPServer(("127.0.0.1", 11434), StandInOllama)
    threading.Thread(target=ollama.serve_forever, daemon=True).start()
    with sync_playwright() as playwright:
        for run in (lambda: first_run(playwright, Path(StandInOllama.folder)),
                    lambda: second_run(playwright)):  # fmt: skip
            app = start(work / "data")
            try:
                run()
            except BaseException:
                ImageGrab.grab().save(PICTURES / "failure.png")
                log = work / "data" / "arai.log"
                print(log.read_text(encoding="utf-8") if log.is_file() else "ARAI wrote no log")
                raise
            finally:
                stop(app)
    print("ok: ARAI Core stopped with the app")


if __name__ == "__main__":
    main()
