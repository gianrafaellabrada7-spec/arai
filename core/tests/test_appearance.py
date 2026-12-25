import base64
import io
import json

import pytest
from PIL import Image

from arai.assistant import Assistant
from arai.config import SettingsStore

from .helpers import FakeBrain


def picture_file(path, size=(4000, 3000), **options):
    Image.new("RGB", size, "#336699").save(path, **options)
    return str(path)


async def test_a_brain_can_change_the_look_and_put_it_back(assistant, events):
    call = assistant.tools.call
    result = await call("change_appearance", {"theme": "violet", "accent": "pink"})
    assert result.ok and not assistant.gate.pending()
    look = assistant.look.current
    assert (look.accent, look.background) == ("#ff7ac8", "#0d0818")
    assert events.named("settings.changed")[-1]["appearance"]["accent"] == "#ff7ac8"
    await call("change_appearance", {"text_size": "1.2"})
    assert assistant.look.current.text_size == 1.2 and assistant.look.current.accent == "#ff7ac8"
    await call("change_appearance", {"theme": "original", "backdrop": "stars"})
    assert assistant.look.current.accent == "#22d8f5" and look.text_size == 1
    assert assistant.look.current.backdrop == "stars"


async def test_a_brain_gets_told_what_went_wrong(assistant):
    before = assistant.look.current
    for arguments, words in [
        ({}, "Say what to change"),
        ({"theme": "disco"}, "The themes are"),
        ({"accent": "url(x)"}, "colour"),
        ({"text_size": 9}, "less than or equal to 1.4"),
        ({"text_size": float("nan")}, "text_size"),
        ({"backdrop": "picture"}, "Choose a picture"),
        ({"picture": "../../secret"}, "Say what to change"),
    ]:
        result = await assistant.tools.call("change_appearance", arguments)
        assert not result.ok and words in result.text, (arguments, result.text)
    assert assistant.look.current == before


async def test_the_look_changes_while_a_reply_is_being_written(assistant):
    brain = assistant._brain = FakeBrain()
    assistant.look.change({"accent": "red"})
    assert assistant._brain is brain


async def test_a_picture_is_copied_shrunk_and_cleaned(assistant, tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # Taken with the camera on its side.
    exif[0x010E] = "at home"
    original = picture_file(tmp_path / "photo.jpg", exif=exif)
    chosen = assistant.look.choose_picture(original)
    assert chosen["backdrop"] == "picture"
    (tmp_path / "photo.jpg").unlink()
    with Image.open(io.BytesIO(base64.b64decode(assistant.look.picture()))) as kept:
        assert kept.size == (1200, 1600) and not kept.getexif()

    clear = tmp_path / "clear.png"
    Image.new("RGBA", (50, 40), (255, 0, 0, 0)).save(clear)
    assistant.look.choose_picture(str(clear))
    assert len(list((assistant.data_dir / "appearance").iterdir())) == 1
    with Image.open(io.BytesIO(base64.b64decode(assistant.look.picture()))) as kept:
        assert max(kept.getpixel((5, 5))) < 40, "See-through parts should show the background"
    assistant.look.reset()
    assert assistant.look.current.backdrop == "plain" and assistant.look.picture()


async def test_looks_can_be_saved_with_their_picture_and_used_again(assistant, tmp_path):
    look, call = assistant.look, assistant.tools.call
    look.choose_picture(picture_file(tmp_path / "one.png", (30, 30)))
    first = look.picture()
    assert (await call("change_appearance", {"corners": "round", "save_as": "Night"})).ok
    Image.new("RGB", (30, 30), "red").save(tmp_path / "two.png")
    look.choose_picture(str(tmp_path / "two.png"))
    look.change({"corners": "square"})
    assert look.picture() != first
    assert (await call("change_appearance", {"saved_look": "night"})).ok
    assert look.current.corners == "round" and look.picture() == first
    missing = await call("change_appearance", {"saved_look": "day"})
    assert not missing.ok and "Saved looks: Night" in missing.text
    look.save("NIGHT")
    assert list(look.saved) == ["NIGHT"]
    look.reset()
    look.forget("night")
    assert not look.saved and look.picture() == first
    with pytest.raises(ValueError, match="name"):
        look.save("  ")


async def test_a_bad_picture_changes_nothing(assistant, tmp_path):
    (tmp_path / "note.jpg").write_text("not a picture")
    picture_file(tmp_path / "whole.png", (300, 300))
    (tmp_path / "cut.png").write_bytes((tmp_path / "whole.png").read_bytes()[:80])
    for name in ("note.jpg", "cut.png", "missing.png"):
        with pytest.raises(ValueError, match="picture"):
            assistant.look.choose_picture(str(tmp_path / name))
    assert assistant.look.current.picture == "" and assistant.look.picture() == ""


async def test_the_look_survives_a_restart_and_older_settings_still_load(tmp_path, events):
    first = Assistant(tmp_path / "data", events)
    first.look.change({"background": "#101010"})
    await first.close()
    assert SettingsStore(tmp_path / "data" / "settings.json").current.appearance.background == (
        "#101010"
    )
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"user_name": "Gian"}))
    settings = SettingsStore(old).current
    assert settings.user_name == "Gian" and settings.appearance.accent == "#22d8f5"


async def test_hands_and_the_3d_space_have_their_own_look(assistant):
    call = assistant.tools.call
    result = await call(
        "change_appearance",
        {"hand_color": "pink", "hand_marker": "hand", "space_background": "#201040"},
    )
    look = assistant.look.current
    assert result.ok and (look.hand_color, look.hand_marker) == ("#ff7ac8", "hand")
    # Its own colour shows at once, and the rest of the app stays as it was.
    assert (look.space_background, look.space_backdrop) == ("#201040", "plain")
    assert look.background == "#050a14"
    await call("change_appearance", {"hand_color": "theme", "space_backdrop": "app"})
    look = assistant.look.current
    assert (look.hand_color, look.space_backdrop) == ("", "app")
    bad = await call("change_appearance", {"hand_color": "url(x)"})
    assert not bad.ok and "colour" in bad.text
    assistant.look.save("Night")
    assistant.look.change({"hand_marker": "dot"})
    assert assistant.look.use("Night")["hand_marker"] == "hand"
