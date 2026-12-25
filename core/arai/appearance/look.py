"""How ARAI looks: the choices themselves, and the user's background picture.

Only choices are kept here. The windows turn them into colours that stay readable.
"""

import base64
import hashlib
import io
import os
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Literal, get_args

from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from ..colors import color_code

if TYPE_CHECKING:
    from ..config import SettingsStore

LARGEST_PICTURE = (2560, 1600)
LARGEST_FILE = 60 * 2**20
MAX_SAVED = 20

Backdrop = Literal["plain", "glow", "grid", "stars", "picture"]
Visual = Literal["array", "dots", "wave"]
FontChoice = Literal["standard", "technical", "code", "book"]
Corners = Literal["square", "soft", "round"]
Side = Literal["left", "right"]
ChatWidth = Literal["normal", "wide"]
Color = Annotated[str, AfterValidator(color_code)]
HandMarker = Literal["ring", "dot", "cross", "hand"]
SpaceBackdrop = Literal["app", "plain", "fade", "stars"]
SpaceFloor = Literal["grid", "dots", "solid", "none"]


def _own_or_theme(value: str) -> str:
    return "" if value.strip().lower() in ("", "theme") else color_code(value)


# Empty means that it follows the theme.
OwnColor = Annotated[str, AfterValidator(_own_or_theme)]

# Accent, second accent, background.
THEMES = {
    "arai": ("#22d8f5", "#2f7dff", "#050a14"),
    "ember": ("#ff9a3d", "#ff5a36", "#140a06"),
    "aurora": ("#4be8a4", "#1fa8a0", "#04120f"),
    "violet": ("#b18cff", "#7a4dff", "#0d0818"),
    "rose": ("#ff8fb8", "#e0487f", "#170810"),
    "crimson": ("#ff6464", "#c22f3f", "#140507"),
    "gold": ("#f2c75c", "#b88a2a", "#110d05"),
    "graphite": ("#d5dce6", "#7f8b9c", "#0d0f12"),
    "daylight": ("#0b6fb8", "#2f7dff", "#eef3f9"),
}


class Appearance(BaseModel):
    model_config = ConfigDict(extra="ignore")

    accent: Color = THEMES["arai"][0]
    second: Color = THEMES["arai"][1]
    background: Color = THEMES["arai"][2]
    backdrop: Backdrop = "plain"
    # Names the saved picture. Empty means none was chosen.
    picture: str = Field("", pattern=r"^([0-9a-f]{16})?$")
    picture_dim: float = Field(0.35, ge=0, le=0.9)
    picture_blur: int = Field(0, ge=0, le=30)
    see_through: float = Field(0.25, ge=0, le=0.8)
    visual: Visual = "array"
    visual_size: float = Field(1.0, ge=0.6, le=1.4)
    corners: Corners = "soft"
    sidebar: Side = "left"
    chat_width: ChatWidth = "normal"
    font: FontChoice = "standard"
    text_size: float = Field(1.0, ge=0.85, le=1.4)
    motion: bool = True
    # The Create page: how hands are shown, and what is around the objects.
    hand_color: OwnColor = ""
    hand_color_2: OwnColor = ""  # The second hand. Empty means the same as the first.
    hand_marker: HandMarker = "ring"
    hand_size: float = Field(1.0, ge=0.5, le=2.5)
    space_backdrop: SpaceBackdrop = "app"
    space_background: OwnColor = ""
    space_floor: SpaceFloor = "grid"
    space_floor_color: OwnColor = ""


BACKDROPS: tuple[str, ...] = get_args(Backdrop)
VISUALS: tuple[str, ...] = get_args(Visual)
FONTS: tuple[str, ...] = get_args(FontChoice)
CORNERS: tuple[str, ...] = get_args(Corners)
SIDES: tuple[str, ...] = get_args(Side)
CHAT_WIDTHS: tuple[str, ...] = get_args(ChatWidth)
HAND_MARKERS: tuple[str, ...] = get_args(HandMarker)
SPACE_BACKDROPS: tuple[str, ...] = get_args(SpaceBackdrop)
SPACE_FLOORS: tuple[str, ...] = get_args(SpaceFloor)
CHANGEABLE = set(Appearance.model_fields) - {"picture"}


def theme_colors(name: str) -> dict[str, str]:
    if name not in THEMES:
        raise ValueError(f"The themes are {', '.join(THEMES)}.")
    return dict(zip(("accent", "second", "background"), THEMES[name], strict=True))


class Look:
    def __init__(
        self, folder: Path, settings: "SettingsStore", broadcast: Callable[[str, dict], None]
    ):
        self.folder = folder
        self.settings = settings
        self.broadcast = broadcast

    @property
    def current(self) -> Appearance:
        return self.settings.current.appearance

    def _file(self, name: str) -> Path:
        return self.folder / f"background-{name}.jpg"

    def _update(self, changes: dict) -> dict:
        updated = self.settings.update(changes).model_dump()
        self.broadcast("settings.changed", updated)
        return updated["appearance"]

    def _set(self, appearance: dict) -> dict:
        return self._update({"appearance": appearance})

    def change(self, changes: dict) -> dict:
        if unknown := set(changes) - CHANGEABLE:
            raise ValueError(f"These can't be changed: {', '.join(sorted(unknown))}.")
        if changes.get("backdrop") == "picture" and not self.current.picture:
            raise ValueError("Choose a picture on the Appearance page first.")
        look = {**self.current.model_dump(), **changes}
        # A colour of its own only shows when the space doesn't use the app's background.
        if (
            _own_or_theme(str(changes.get("space_background") or ""))
            and "space_backdrop" not in changes
            and look["space_backdrop"] == "app"
        ):
            look["space_backdrop"] = "plain"
        return self._set(look)

    def reset(self) -> dict:
        """The original look. The picture stays, so it can be chosen again."""
        return self._set({"picture": self.current.picture})

    # Looks the user saved under a name

    @property
    def saved(self) -> dict[str, Appearance]:
        return self.settings.current.saved_looks

    def _named(self, name: str) -> str:
        for known in self.saved:
            if known.lower() == name.strip().lower():
                return known
        names = ", ".join(self.saved) or "none yet"
        raise ValueError(f"There is no saved look called '{name}'. Saved looks: {names}.")

    def save(self, name: str) -> None:
        """Keep the look of now under this name, in place of an earlier one with the same name."""
        name = name.strip()
        if not name or len(name) > 40:
            raise ValueError("Give the look a name of up to 40 letters.")
        kept = {k: v.model_dump() for k, v in self.saved.items() if k.lower() != name.lower()}
        if len(kept) >= MAX_SAVED:
            raise ValueError(f"You can save {MAX_SAVED} looks. Remove one first.")
        self._update({"saved_looks": {**kept, name: self.current.model_dump()}})

    def use(self, name: str) -> dict:
        return self._set(self.saved[self._named(name)].model_dump())

    def forget(self, name: str) -> None:
        gone = self._named(name)
        self._update(
            {"saved_looks": {k: v.model_dump() for k, v in self.saved.items() if k != gone}}
        )
        self._tidy()

    def _tidy(self) -> None:
        """Delete copies of pictures that no look uses any more."""
        used = {self._file(look.picture) for look in (self.current, *self.saved.values())}
        for file in self.folder.glob("background-*.jpg"):
            if file not in used:
                file.unlink(missing_ok=True)

    def choose_picture(self, path: str) -> dict:
        """Keep a copy no larger than a screen, without details such as where it was taken."""
        source = Path(path)
        if not source.is_file():
            raise ValueError("That picture isn't there any more.")
        if source.stat().st_size > LARGEST_FILE:
            raise ValueError("That picture is too large. Choose one under 60 MB.")
        try:
            with Image.open(source) as opened:
                opened.draft("RGB", LARGEST_PICTURE)
                picture = ImageOps.exif_transpose(opened)
                picture.thumbnail(LARGEST_PICTURE)
                if picture.has_transparency_data:
                    picture = picture.convert("RGBA")
                    base = Image.new("RGBA", picture.size, self.current.background)
                    picture = Image.alpha_composite(base, picture)
                saved = io.BytesIO()
                picture.convert("RGB").save(saved, "JPEG", quality=88)
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError):
            raise ValueError(
                "ARAI can't read that picture. Try a JPG, PNG, WebP or BMP file."
            ) from None
        data = saved.getvalue()
        name = hashlib.sha256(data).hexdigest()[:16]
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = self.folder / "background.tmp"
        temporary.write_bytes(data)
        os.replace(temporary, self._file(name))
        chosen = self._set({**self.current.model_dump(), "picture": name, "backdrop": "picture"})
        self._tidy()
        return chosen

    def picture(self) -> str:
        """The saved picture as base64, or nothing if there is none."""
        name = self.current.picture
        if not name or not self._file(name).is_file():
            return ""
        return base64.b64encode(self._file(name).read_bytes()).decode()
