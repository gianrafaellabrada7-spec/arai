import asyncio
import base64
import io

from PIL import Image

from arai.vision.screen import LONGEST_SIDE, Screen, as_jpeg

from .helpers import next_request, until

JPEG = b"\xff\xd8 a picture"


async def test_looking_asks_the_first_time_and_shows_the_picture(assistant, events):
    await assistant.update_settings({"camera_enabled": True})
    assistant.camera.attach()

    def window(event, data):
        if event == "camera.look":
            assistant.camera.photo(data["id"], base64.b64encode(JPEG).decode())

    assistant.camera.broadcast = window
    work = asyncio.create_task(assistant.tools.call("look_through_camera", {}))
    assistant.gate.answer((await next_request(assistant))["id"], "always")
    result = await work
    assert result.ok and result.picture == JPEG
    assert events.named("picture.taken")[0]["source"] == "camera"
    assert (await assistant.tools.call("look_through_camera", {})).ok  # Not asked again.


async def test_no_question_is_asked_while_the_camera_is_off(assistant):
    result = await assistant.tools.call("look_through_camera", {})
    assert not result.ok and "Settings" in result.text
    assert assistant.gate.pending() == []


async def test_windows_step_aside_for_a_screenshot(events):
    screen = Screen(events, lambda: JPEG)
    work = asyncio.create_task(screen.look())
    await until(lambda: events.named("screen.look"))
    assert not work.done()
    screen.windows_aside()
    assert await work == JPEG
    assert events.named("screen.look") == [{"on": True}, {"on": False}]


def test_large_screens_are_made_smaller():
    data = as_jpeg(Image.new("RGBA", (3840, 2160), "navy"))
    assert max(Image.open(io.BytesIO(data)).size) == LONGEST_SIDE
