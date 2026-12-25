import asyncio
import base64

import pytest

from .helpers import until

JPEG = b"\xff\xd8 a photo"


async def look(assistant, events):
    """Start taking a photo, and return the work and the id the window was given."""
    work = asyncio.create_task(assistant.camera.take_photo())
    await until(lambda: events.named("camera.look"))
    return work, events.named("camera.look")[-1]["id"]


async def test_the_camera_is_off_until_settings_allow_it(assistant):
    assistant.camera.attach()
    with pytest.raises(ValueError, match="Settings"):
        assistant.camera.ask()
    with pytest.raises(ValueError, match="Settings"):
        await assistant.camera.take_photo()
    await assistant.update_settings({"camera_enabled": True})
    assistant.camera.ask()


async def test_the_window_takes_the_photo(assistant, events):
    await assistant.update_settings({"camera_enabled": True})
    with pytest.raises(ValueError, match="dashboard"):
        await assistant.camera.take_photo()
    assistant.camera.attach()
    work, photo_id = await look(assistant, events)
    assistant.camera.photo("another", base64.b64encode(JPEG).decode())
    assert not work.done()
    assistant.camera.photo(photo_id, base64.b64encode(JPEG).decode())
    assert await work == JPEG


async def test_a_problem_reaches_whoever_asked(assistant, events):
    await assistant.update_settings({"camera_enabled": True})
    assistant.camera.attach()
    work, photo_id = await look(assistant, events)
    assistant.camera.photo(photo_id, problem="Another app is using the camera.")
    with pytest.raises(ValueError, match="Another app"):
        await work


async def test_the_emergency_stop_closes_the_camera(assistant, events):
    await assistant.update_settings({"camera_enabled": True})
    assistant.camera.attach()
    assistant.camera.changed(["Following your hands"])
    assert assistant.overview()["camera"] == {"open": True, "uses": ["Following your hands"]}
    work, _ = await look(assistant, events)
    events.clear()
    await assistant.stop_everything()
    assert events.named("camera.off")
    with pytest.raises(ValueError, match="turned off"):
        await work


async def test_turning_the_setting_off_closes_the_camera(assistant, events):
    await assistant.update_settings({"camera_enabled": True})
    events.clear()
    await assistant.update_settings({"camera_enabled": False})
    assert events.named("camera.off")
