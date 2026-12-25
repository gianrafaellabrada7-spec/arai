"""The Create space: the 3D objects ARAI and the user build together.

Sizes and positions are in centimetres. x goes right, y goes up from the floor, and z comes
toward the viewer. A position is the object's centre.
"""

import json
import logging
import math
import os
import re
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

log = logging.getLogger(__name__)

MAX_OBJECTS = 200
MAX_UNDO = 100
GAP = 5.0  # Between a new object and the ones already there.
TOUCHING = 0.05

Shape = Literal["box", "sphere", "cylinder", "cone", "pyramid", "ring", "wedge", "tube", "dome",
                "star", "heart"]  # fmt: skip
Style = Literal["hologram", "solid", "wireframe", "glass", "metal", "glow"]
SHAPES: tuple[str, ...] = get_args(Shape)
STYLES: tuple[str, ...] = get_args(Style)
COLORS = {
    "cyan": "#22d8f5", "blue": "#2f7dff", "red": "#ff4d4d", "green": "#3ddc84",
    "yellow": "#ffd84d", "orange": "#ff9440", "purple": "#a06bff", "pink": "#ff7ac8",
    "white": "#f2f7ff", "gray": "#8a97a8", "grey": "#8a97a8", "black": "#20262e",
    "brown": "#96633c", "gold": "#e6b63c", "silver": "#c3ccd6",
}  # fmt: skip

Length = Annotated[float, Field(ge=0.1, le=1000, allow_inf_nan=False)]
Place = Annotated[float, Field(ge=-2000, le=2000, allow_inf_nan=False)]
Angle = Annotated[float, Field(ge=-36000, le=36000, allow_inf_nan=False)]


def usual_size(shape: str, across: float = 20) -> tuple[float, float, float]:
    height = {"ring": across / 5, "dome": across / 2}.get(shape, across)
    depth = across / 4 if shape in ("star", "heart") else across
    return (across, height, depth)


def color_code(value: str) -> str:
    text = value.strip().lower()
    code = COLORS.get(text, text)
    if len(code) == 7 and code[0] == "#" and all(c in "0123456789abcdef" for c in code[1:]):
        return code
    raise ValueError(f"'{value}' isn't a colour I know. Use a code like #22d8f5.")


class SpaceObject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    name: Annotated[str, Field(min_length=1, max_length=60)]
    shape: Shape
    position: tuple[Place, Place, Place]
    size: tuple[Length, Length, Length]
    rotation: tuple[Angle, Angle, Angle] = (0, 0, 0)  # Degrees about x, then y, then z.
    color: str = COLORS["cyan"]
    style: Style = "hologram"

    _color = field_validator("color")(color_code)

    @property
    def bottom(self) -> float:
        """The height of the underside, for an object that isn't tilted."""
        return self.position[1] - self.size[1] / 2

    def describe(self) -> str:
        width, height, depth = (f"{value:g}" for value in self.size)
        x, _, z = (f"{value:g}" for value in self.position)
        text = (
            f"#{self.id} {self.name}: {self.style} {self.shape}, {self.color}, "
            f"width {width}, height {height}, depth {depth}, x {x}, z {z}, "
            f"bottom {round(self.bottom, 2):g}"
        )
        if any(self.rotation):
            text += ", turned " + ", ".join(f"{value:g}" for value in self.rotation)
        return text


CHANGEABLE = set(SpaceObject.model_fields) - {"id"}


class Space:
    def __init__(self, file: Path, on_change: Callable[[dict], None]):
        self.file = file
        self.on_change = on_change
        self.objects: dict[int, SpaceObject] = {}
        self.selected: int | None = None
        self._undo: list[dict[int, SpaceObject]] = []
        self._redo: list[dict[int, SpaceObject]] = []
        self._load()

    def _load(self) -> None:
        if not self.file.exists():
            return
        try:
            saved = json.loads(self.file.read_text(encoding="utf-8"))
            items = [SpaceObject.model_validate(item) for item in saved["objects"]]
        except (ValueError, KeyError, TypeError, OSError):
            # Keep the unreadable file, so nothing made in it is lost for good.
            log.exception("The Create space could not be read")
            os.replace(self.file, self.file.with_suffix(".damaged.json"))
            return
        self.objects = {item.id: item for item in items}

    def _save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"objects": [item.model_dump() for item in self.objects.values()]})
        handle, temporary = tempfile.mkstemp(dir=self.file.parent, prefix=".create-")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(text)
            os.replace(temporary, self.file)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise

    def state(self, by: str = "user") -> dict:
        return {
            "objects": [item.model_dump() for item in self.objects.values()],
            "selected": self.selected,
            "can_undo": bool(self._undo),
            "can_redo": bool(self._redo),
            "by": by,
        }

    def _replace(self, objects: dict[int, SpaceObject], selected: int | None, by: str) -> None:
        """Make one change that undo can take back. Objects themselves are never altered."""
        before = self.objects
        self.objects = objects
        try:
            self._save()
        except OSError:
            self.objects = before
            raise
        self._undo = [*self._undo, before][-MAX_UNDO:]
        self._redo = []
        self.selected = selected
        self.on_change(self.state(by))

    def get(self, object_id: int) -> SpaceObject:
        if object_id not in self.objects:
            raise ValueError("That object is no longer there.")
        return self.objects[object_id]

    def find(self, wanted: str) -> SpaceObject:
        """The object someone means by an id, a name, or "selected"."""
        text = wanted.strip().lower().removeprefix("#")
        if text == "selected":
            if self.selected is None:
                raise ValueError(f"Nothing is selected. {self.summary()}")
            return self.get(self.selected)
        if text.isdecimal() and int(text) in self.objects:
            return self.objects[int(text)]
        named = [item for item in self.objects.values() if item.name.lower() == text]
        named = named or [item for item in self.objects.values() if item.shape == text]
        if len(named) == 1:
            return named[0]
        problem = "More than one object is called" if named else "There is no object called"
        raise ValueError(f"{problem} '{wanted}'. {self.summary()}")

    def summary(self) -> str:
        if not self.objects:
            return "The space is empty."
        lines = [
            item.describe() + (" [selected]" if item.id == self.selected else "")
            for item in self.objects.values()
        ]
        return "In the space, in cm:\n" + "\n".join(lines)

    # Changes

    def add(
        self,
        shape: str,
        *,
        name: str | None = None,
        size: tuple[float, float, float] | None = None,
        x: float | None = None,
        z: float | None = None,
        bottom: float = 0,
        by: str = "user",
        **look: object,
    ) -> SpaceObject:
        if len(self.objects) >= MAX_OBJECTS:
            raise ValueError(f"The space is full at {MAX_OBJECTS} objects. Remove some first.")
        size = size or usual_size(shape)
        # Ids are never reused while undo could bring the old object back.
        used = [i for past in (self.objects, *self._undo, *self._redo) for i in past]
        # Without a place, line it up to the right of everything, or start in the middle.
        if x is None:
            edges = [
                o.position[0] + math.hypot(*o.size) / 2 if any(o.rotation)
                else o.position[0] + o.size[0] / 2
                for o in self.objects.values()
            ]  # fmt: skip
            x = max(edges) + GAP + size[0] / 2 if edges and z is None else 0
        item = validated(
            id=max(used, default=0) + 1,
            name=(name or "").strip() or self._free_name(shape),
            shape=shape,
            position=(x, bottom + size[1] / 2, z or 0),
            size=size,
            **look,
        )
        self._replace({**self.objects, item.id: item}, item.id, by)
        return item

    def duplicate(self, object_id: int, by: str = "user") -> SpaceObject:
        """A copy just to the right of the original."""
        old = self.get(object_id)
        return self.add(
            old.shape,
            name=self._free_name(old.name),
            size=old.size,
            x=old.position[0] + old.size[0] + GAP,
            z=old.position[2],
            bottom=old.bottom,
            by=by,
            rotation=old.rotation,
            color=old.color,
            style=old.style,
        )

    def _free_name(self, wanted: str) -> str:
        taken = {item.name.lower() for item in self.objects.values()}
        # "Box 2" is followed by "Box 3", not "Box 2 2". Leaves room for the number.
        base = re.sub(r" \d+$", "", wanted)[:55].strip() or wanted
        base = base[0].upper() + base[1:]
        number = 1
        while (name := base if number == 1 else f"{base} {number}").lower() in taken:
            number += 1
        return name

    def update(self, object_id: int, changes: dict, by: str = "user") -> SpaceObject:
        if unknown := set(changes) - CHANGEABLE:
            raise ValueError(f"These can't be changed: {', '.join(sorted(unknown))}.")
        old = self.get(object_id)
        new = validated(**{**old.model_dump(), **changes})
        # Something standing on the floor keeps standing on it when it grows.
        on_floor = abs(old.bottom) < TOUCHING and not (old.rotation[0] or old.rotation[2])
        if "size" in changes and "position" not in changes and on_floor:
            x, _, z = new.position
            new = new.model_copy(update={"position": (x, new.size[1] / 2, z)})
        if new != old:
            self._replace({**self.objects, object_id: new}, object_id, by)
        return new

    def remove(self, object_id: int, by: str = "user") -> SpaceObject:
        item = self.get(object_id)
        rest = {i: o for i, o in self.objects.items() if i != object_id}
        self._replace(rest, None if self.selected == object_id else self.selected, by)
        return item

    def clear(self, by: str = "user") -> None:
        if self.objects:
            self._replace({}, None, by)

    def select(self, object_id: int | None) -> None:
        if object_id is not None:
            self.get(object_id)
        if object_id != self.selected:
            self.selected = object_id
            self.on_change(self.state())

    def undo(self, by: str = "user") -> None:
        self._step(self._undo, self._redo, "undo", by)

    def redo(self, by: str = "user") -> None:
        self._step(self._redo, self._undo, "redo", by)

    def _step(self, source: list, target: list, word: str, by: str) -> None:
        if not source:
            raise ValueError(f"There is nothing to {word}.")
        before = self.objects
        self.objects = source[-1]
        try:
            self._save()
        except OSError:
            self.objects = before
            raise
        source.pop()
        target.append(before)
        if self.selected not in self.objects:
            self.selected = None
        self.on_change(self.state(by))


def validated(**fields: object) -> SpaceObject:
    """A checked object, with a problem explained in words instead of Pydantic's report."""
    try:
        return SpaceObject.model_validate(fields)
    except ValidationError as error:
        problem = error.errors()[0]
        where = str(problem["loc"][0])
        raise ValueError(f"{where}: {problem['msg'].removeprefix('Value error, ')}") from None
