"""Look through the camera, or at the screen, once each time the user asks."""

import base64
from collections.abc import Awaitable, Callable

from ..permissions.gate import Action, Level
from ..vision.camera import Camera
from ..vision.screen import Screen
from .registry import Prepared, Seen, Tool

NO_ARGUMENTS = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
WHERE_IT_GOES = (
    "The picture is sent to Claude, unless you use the local model. ARAI doesn't keep it."
)


def vision_tools(camera: Camera, screen: Screen, show: Callable[[str, str], None]) -> list[Tool]:
    def look(action: Action, take: Callable[[], Awaitable[bytes]], source: str) -> Prepared:
        async def run() -> Seen:
            picture = await take()
            show(source, base64.b64encode(picture).decode())
            return Seen(f"This is what the {source} shows right now.", picture)

        return Prepared(action, run)

    def through_camera(_arguments: dict) -> Prepared:
        camera.ask()
        action = Action(
            "look_through_camera",
            Level.CHANGES,
            "Look through the camera",
            "Takes one photo, then closes the camera.",
            grant_keys=("look:camera",),
            grant_label="Take a photo with the camera when you ask",
            reason=WHERE_IT_GOES,
        )
        return look(action, camera.take_photo, "camera")

    def at_screen(_arguments: dict) -> Prepared:
        action = Action(
            "look_at_screen",
            Level.CHANGES,
            "Look at your screen",
            "Takes one picture of the screen your mouse is on, with everything visible on it.",
            grant_keys=("look:screen",),
            grant_label="Take a picture of your screen when you ask",
            reason=WHERE_IT_GOES,
        )
        return look(action, screen.look, "screen")

    return [
        Tool(
            "look_through_camera",
            "Take one photo with the user's camera and see it. Use it when the user asks about "
            "something in front of them. Never use it unasked.",
            NO_ARGUMENTS,
            through_camera,
        ),
        Tool(
            "look_at_screen",
            "See what is on the user's screen right now. Use it when the user asks about "
            "something on their screen. Never use it unasked.",
            NO_ARGUMENTS,
            at_screen,
        ),
    ]
