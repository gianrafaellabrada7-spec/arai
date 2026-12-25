import hashlib
import io
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from arai.voice.models import Cancelled, Download, ModelStore, SetupError
from arai.voice.pronounce import SpeechText, filipino_sounds, pronounce, speakable


def archive(**files):
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:bz2") as tar:
        for name, data in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    return packed.getvalue()


@pytest.fixture
def site():
    """A small download server. `files` is what it serves, `asked` the byte ranges asked for."""

    class Handler(BaseHTTPRequestHandler):
        files, asked = {}, []

        def log_message(self, *_):
            pass

        def do_GET(self):
            data = self.files[self.path[1:]]
            start = self.headers.get("Range", "")
            self.asked.append(start)
            first = int(start.removeprefix("bytes=").rstrip("-") or 0)
            self.send_response(206 if start else 200)
            self.send_header("content-length", str(len(data) - first))
            self.end_headers()
            self.wfile.write(data[first:])

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Handler.url = f"http://127.0.0.1:{server.server_port}"
    yield Handler
    server.shutdown()
    server.server_close()


def offer(site, name, data, keep):
    site.files[name] = data
    return Download(f"{site.url}/{name}", hashlib.sha256(data).hexdigest(), len(data), keep)


def test_download_resumes_unpacks_and_keeps_only_what_is_needed(site, tmp_path):
    packed = archive(**{"m/a.onnx": b"model", "m/extra.wav": b"no", "../a.onnx/evil": b"no"})
    items = (offer(site, "one.onnx", b"x" * 1000, ("one.onnx",)),
             offer(site, "m.tar.bz2", packed, ("a.onnx",)))  # fmt: skip
    store = ModelStore(tmp_path / "voice", items)
    (tmp_path / "voice").mkdir()
    (tmp_path / "voice" / "one.onnx.part").write_bytes(b"x" * 400)
    seen = []
    store.install(seen.append, threading.Event())
    assert store.ready() and seen[-1] == 1000 + len(packed)
    assert site.asked[0] == "bytes=400-"
    assert sorted(p.name for p in store.folder.iterdir()) == ["a.onnx", "one.onnx"]
    assert store.path("a.onnx").read_bytes() == b"model"


def test_damaged_download_is_refused(site, tmp_path):
    good = offer(site, "one.onnx", b"right", ("one.onnx",))
    site.files["one.onnx"] = b"wrong"
    store = ModelStore(tmp_path, (good,))
    with pytest.raises(SetupError, match="damaged"):
        store.install(lambda _: None, threading.Event())
    assert not store.ready() and not list(tmp_path.iterdir())


def test_download_can_be_cancelled_and_failures_are_explained(site, tmp_path):
    item = offer(site, "one.onnx", b"right", ("one.onnx",))
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(Cancelled):
        ModelStore(tmp_path, (item,)).install(lambda _: None, cancel)
    gone = Download("http://127.0.0.1:9/x", "", 5, ("x",))
    with pytest.raises(SetupError, match="internet"):
        ModelStore(tmp_path, (gone,)).install(lambda _: None, threading.Event())


@pytest.mark.parametrize(
    ("word", "sounds"),
    [("sige", "sˈiɡɛ"), ("ngayon", "ŋˈajon"), ("mga", "mɐŋˈa"), ("ang", "aŋ"), ("arrays", None),
     ("integers", None), ("xylo", None)],
)  # fmt: skip
def test_filipino_words_are_read_as_written(word, sounds):
    assert filipino_sounds(word) == sounds


def test_only_filipino_words_leave_english_rules():
    def english(text):
        return f"<{text.strip()}>"

    assert pronounce("The gate is open.", english) == "<The gate is open.>"
    assert pronounce("Sige, start the ESP32.", english) == "sˈiɡɛ, <start the ESP32.>"
    # "may" and "at" are English words too, so the rest of the sentence decides.
    assert pronounce("You may look at it.", english) == "<You may look at it.>"
    assert "mˈaj" in pronounce("May tao ba sa bahay?", english)


def test_replies_are_cut_into_sentences_as_they_arrive():
    speech = SpeechText()
    said = []
    reply = "Dr. Cruz said 3.5 V. **Good.** See [this](https://a.com).\n\n1. First\n\n"
    reply += "| a |\n|---|\n| 1 |\n\n```python\nprint('Hi. There')\n```\nDone! 🎉"
    for character in reply:
        said += speech.add(character)
    assert said + speech.finish() == [
        "Dr. Cruz said 3.5 V.", "Good.", "See this.", "First", "The table is on your screen.",
        "The code is on your screen.", "Done!",
    ]  # fmt: skip


def test_the_first_words_are_said_without_waiting_for_the_next_sentence():
    def heard_after(reply):
        speech = SpeechText()
        return speech.add(reply)

    assert heard_after("Ayos lang ako.") == ["Ayos lang ako."]
    long = "A capacitor stores energy in an electric field, much like"
    assert heard_after(long) == ["A capacitor stores energy in an electric field,"]
    for unfinished in ("Well, it", "Dr.", "It is 3.", "See `a.b, c"):
        assert heard_after(unfinished) == []


def test_symbols_are_not_read_aloud():
    assert speakable("## Use `x_y` at https://www.example.com/a?b=1") == "Use x_y at example.com"
