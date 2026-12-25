"""The camera's permission and state. The dashboard window is the only one that opens it.

Settings decide whether the camera may be used at all. The window asks here before it opens the
camera, and reports what the camera is really being used for, so the indicator is never a guess.
"""

import asyncio
import base64
import binascii
from collections.abc import Callable
from uuid import uuid4

PHOTO_TIMEOUT_SECONDS = 20
CAMERA_OFF = "The camera is off. Turn it on in Settings first."


class Camera:
    def __init__(self, enabled: Callable[[], bool], broadcast: Callable[[str, dict], None]):
        self.enabled = enabled
        self.broadcast = broadcast
        self.attached = False
        self.uses: list[str] = []
        self._photos: dict[str, asyncio.Future[bytes]] = {}

    def status(self) -> dict:
        return {"open": bool(self.uses), "uses": self.uses}

    def attach(self) -> None:
        """The dashboard window is connected."""
        self.attached = True

    def detach(self) -> None:
        self.attached = False
        self._fail("The dashboard closed.")
        self.changed([])

    def ask(self) -> None:
        """The window is about to open the camera."""
        if not self.enabled():
            raise ValueError(CAMERA_OFF)

    def changed(self, uses: list[str]) -> None:
        """What the window says the camera is being used for right now."""
        self.uses = [str(use)[:80] for use in uses]
        self.broadcast("camera.changed", self.status())

    def shut_off(self) -> None:
        """Close the camera now, whatever it is being used for."""
        self._fail("The camera was turned off.")
        self.broadcast("camera.off", {})

    async def take_photo(self) -> bytes:
        self.ask()
        if not self.attached:
            raise ValueError("The camera needs the dashboard, which isn't running.")
        photo_id = uuid4().hex
        future: asyncio.Future[bytes] = asyncio.get_running_loop().create_future()
        self._photos[photo_id] = future
        self.broadcast("camera.look", {"id": photo_id})
        try:
            return await asyncio.wait_for(future, PHOTO_TIMEOUT_SECONDS)
        except TimeoutError:
            raise ValueError("The camera didn't answer in time.") from None
        finally:
            del self._photos[photo_id]

    def photo(self, photo_id: str, image: str = "", problem: str = "") -> None:
        """The window's answer to "camera.look": a JPEG as base64, or what went wrong."""
        future = self._photos.get(photo_id)
        if future is None or future.done():
            return
        try:
            data = base64.b64decode(image, validate=True)
        except binascii.Error:
            data = b""
        if data.startswith(b"\xff\xd8"):
            future.set_result(data)
        else:
            future.set_exception(ValueError(problem or "The camera sent no picture."))

    def _fail(self, problem: str) -> None:
        for future in self._photos.values():
            if not future.done():
                future.set_exception(ValueError(problem))
