"""A picture of the screen the user is working on."""

import asyncio
import contextlib
import ctypes
import io
import sys
from collections.abc import Callable

from PIL import Image, ImageGrab

LONGEST_SIDE = 2000
QUALITY = 85
STEP_ASIDE_SECONDS = 1.0
REDRAW_SECONDS = 0.15


class Screen:
    """Takes the picture with ARAI's own windows left out, so it shows what is behind them."""

    def __init__(
        self,
        broadcast: Callable[[str, dict], None],
        take: Callable[[], bytes] | None = None,
    ):
        self.broadcast = broadcast
        self._take = take or take_screenshot
        self._aside = asyncio.Event()

    def windows_aside(self) -> None:
        """The dashboard says ARAI's windows no longer show in pictures."""
        self._aside.set()

    async def look(self) -> bytes:
        self._aside.clear()
        self.broadcast("screen.look", {"on": True})
        try:
            # Without an answer the picture is still useful, only with ARAI in it.
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._aside.wait(), STEP_ASIDE_SECONDS)
                await asyncio.sleep(REDRAW_SECONDS)
            return await asyncio.to_thread(self._take)
        finally:
            self.broadcast("screen.look", {"on": False})


def as_jpeg(image: Image.Image) -> bytes:
    """Small enough to send, and still sharp enough to read text from."""
    image = image.convert("RGB")
    image.thumbnail((LONGEST_SIDE, LONGEST_SIDE), Image.Resampling.LANCZOS)
    data = io.BytesIO()
    image.save(data, "JPEG", quality=QUALITY)
    return data.getvalue()


def take_screenshot() -> bytes:
    if sys.platform != "win32":
        raise ValueError("ARAI can only see the screen on Windows.")
    try:
        return as_jpeg(ImageGrab.grab(_monitor_with_mouse(), all_screens=True))
    except OSError as error:
        raise ValueError(f"Windows didn't allow a picture of the screen: {error}") from error


def _monitor_with_mouse() -> tuple[int, int, int, int]:
    """Edges of the monitor the mouse is on, in real pixels."""
    from ctypes import wintypes

    class MonitorInfo(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD),
            ("monitor", wintypes.RECT),
            ("work", wintypes.RECT),
            ("flags", wintypes.DWORD),
        ]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MonitorInfo)]

    per_monitor = ctypes.c_void_p(-4)  # Without this, scaled screens give the wrong edges.
    before = user32.SetThreadDpiAwarenessContext(per_monitor)
    try:
        mouse = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(mouse))
        nearest = 2
        info = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
        if not user32.GetMonitorInfoW(user32.MonitorFromPoint(mouse, nearest), ctypes.byref(info)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        user32.SetThreadDpiAwarenessContext(before)
    edges = info.monitor
    return edges.left, edges.top, edges.right, edges.bottom
