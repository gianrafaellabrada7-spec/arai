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
from typing import Annotated, Literal, TypeVar, get_args

from pydantic import Field, ValidationError, field_validator, model_validator

from ..colors import COLORS, color_code
from .forms import (
    FLAT,
    MAX_PARTS,
    Angle,
    Form,
    Length,
    Part,
    Place,
    Vec,
    fitted,
    proportions,
    read_outline,
    turned,
)

log = logging.getLogger(__name__)

Checked = TypeVar("Checked", bound=Form)

MAX_OBJECTS = 200
MAX_UNDO = 100
GAP = 5.0  # Between a new object and the ones already there.
TOUCHING = 0.05

Style = Literal["hologram", "solid", "wireframe", "glass", "metal", "glow"]
STYLES: tuple[str, ...] = get_args(Style)


def usual_size(shape: str, across: float = 20, sides: int | None = None) -> Vec:
    """A size that suits the shape, with its longest side this long."""
    ratios = proportions(shape, sides)
    return tuple(round(across * ratio / max(ratios), 2) for ratio in ratios)


class SpaceObject(Form):
    id: int
    name: Annotated[str, Field(min_length=1, max_length=60)]
    position: tuple[Place, Place, Place]
    size: tuple[Length, Length, Length]
    rotation: tuple[Angle, Angle, Angle] = (0, 0, 0)  # Degrees about x, then y, then z.
    color: str = COLORS["cyan"]
    style: Style = "hologram"
    # The parts of a model, and the size they were made for.
    parts: Annotated[tuple[Part, ...], Field(max_length=MAX_PARTS)] = ()
    frame: tuple[Length, Length, Length] | None = None

    _color = field_validator("color")(color_code)

    @model_validator(mode="after")
    def _whole(self) -> "SpaceObject":
        if (self.shape == "model") != bool(self.parts and self.frame):
            raise ValueError("Only a model has parts, and it needs at least one.")
        return self

    @property
    def bottom(self) -> float:
        """The height of the underside, for an object that isn't tilted."""
        return self.position[1] - self.size[1] / 2

    def describe(self) -> str:
        width, height, depth = (f"{value:g}" for value in self.size)
        x, _, z = (f"{value:g}" for value in self.position)
        text = (
            f"#{self.id} {self.name}: {self.style} {self.says()}, {self.color}, "
            f"width {width}, height {height}, depth {depth}, x {x}, z {z}, "
            f"bottom {round(self.bottom, 2):g}"
        )
        if any(self.rotation):
            text += ", turned " + ", ".join(f"{value:g}" for value in self.rotation)
        return text

    def says(self) -> str:
        return f"model of {len(self.parts)} parts" if self.parts else super().says()

    def details(self) -> str:
        """Everything needed to make it again, slightly different. Lengths in cm."""
        lines = [self.describe()]
        if self.outline:
            across, up, forward = self.size
            sizes = (across, forward if self.drawn == "top" else up)
            corners = [[round(c * s, 2) for c, s in zip(p, sizes, strict=True)]
                       for p in self.outline]  # fmt: skip
            lines.append(f"Outline from its middle: {json.dumps(corners)}")
        grown = [s / f for s, f in zip(self.size, self.frame, strict=True)] if self.frame else []
        for part in self.parts:
            # Told the way create_model takes them: from the model's middle, standing on 0.
            x, y, z = (p * g for p, g in zip(part.position, grown, strict=True))
            width, height, depth = (s * g for s, g in zip(part.size, grown, strict=True))
            told = {"shape": part.shape, "width": width, "height": height, "depth": depth,
                    "x": x, "z": z, "bottom": y - height / 2 + self.size[1] / 2}  # fmt: skip
            told = {key: round(v, 2) if key != "shape" else v for key, v in told.items()}
            extras = {"sides", "top", "twist", "hole", "color"}
            told |= part.model_dump(include=extras, exclude_defaults=True)
            turns = zip(("turn_x", "turn_y", "turn_z"), part.rotation, strict=True)
            told |= {turn: angle for turn, angle in turns if angle}
            if part.outline:
                sizes = (width, depth if part.drawn == "top" else height)
                told["outline"] = [[round(c * s, 2) for c, s in zip(p, sizes, strict=True)]
                                   for p in part.outline]  # fmt: skip
                told["drawn"] = part.drawn
            lines.append(json.dumps(told))
        return "\n".join(lines)


CHANGEABLE = set(SpaceObject.model_fields) - {"id"}
FORM = ("sides", "top", "twist", "hole", "outline", "drawn", "parts", "frame")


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
        size = size or usual_size(shape, sides=look.get("sides"))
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
            **{key: getattr(old, key) for key in FORM},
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

    def changed(self, object_id: int, changes: dict) -> SpaceObject:
        """What an object would become. Nothing is kept yet."""
        if unknown := set(changes) - CHANGEABLE:
            raise ValueError(f"These can't be changed: {', '.join(sorted(unknown))}.")
        old = self.get(object_id)
        kept = old.model_dump()
        if changes.get("shape", old.shape) != old.shape:
            # Another shape starts over. Flat ones keep how they were tapered and twisted.
            kept |= {"sides": None, "outline": (), "hole": 0, "parts": (), "frame": None}
            if not {old.shape, changes["shape"]} <= FLAT:
                kept |= {"top": 1, "twist": 0}
        elif changes.get("sides") is not None:
            if old.shape == "model":
                raise ValueError("A model has no sides to count. Change its shape first.")
        new = validated(**{**kept, **changes})
        if "size" not in changes and (new.shape, new.sides) != (old.shape, old.sides):
            changes = {**changes, "size": _suited(old, new)}
            new = new.model_copy(update={"size": changes["size"]})
        # Something standing on the floor keeps standing on it when it grows.
        on_floor = abs(old.bottom) < TOUCHING and not (old.rotation[0] or old.rotation[2])
        if "size" in changes and "position" not in changes and on_floor:
            x, _, z = new.position
            new = new.model_copy(update={"position": (x, new.size[1] / 2, z)})
        return new

    def update(self, object_id: int, changes: dict, by: str = "user") -> SpaceObject:
        new = self.changed(object_id, changes)
        if new != self.get(object_id):
            self._replace({**self.objects, object_id: new}, object_id, by)
        return new

    def reshape(
        self, object_id: int, outline: object, drawn: str = "front", smooth: bool = False,
        by: str = "user", **changes: object,
    ) -> SpaceObject:  # fmt: skip
        """Give it an outline of its own, in cm from its middle. The rest of it stays put."""
        old = self.get(object_id)
        middle, (wide, high), corners = fitted(read_outline(outline, drawn, smooth), drawn)
        width, height, depth = old.size
        if drawn == "spin":
            size, offset = (wide, high, wide * depth / width), (0, middle[1], 0)
        elif drawn == "top":
            size, offset = (wide, height, high), (middle[0], 0, -middle[1])
        else:
            size, offset = (wide, high, depth), (*middle, 0)
        size = tuple(round(side, 2) for side in size)
        moved = turned(offset, old.rotation)
        position = tuple(p + m for p, m in zip(old.position, moved, strict=True))
        made = {"shape": "custom", "outline": corners, "drawn": drawn, "sides": None,
                "size": size, "position": position}  # fmt: skip
        if drawn == "spin":
            made |= {"hole": 0, "twist": 0}
        return self.update(object_id, {**made, **changes}, by)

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


def _suited(old: SpaceObject, new: SpaceObject) -> Vec:
    """The size after its shape changed: as wide as before, and stretched as much as before."""
    before, after = (proportions(item.shape, item.sides) for item in (old, new))
    width = old.size[0]
    if new.shape == old.shape or {old.shape, new.shape} <= {"box", "prism", "pyramid", "cylinder"}:
        ratios = (after[i] / after[0] / (before[i] / before[0]) for i in range(3))
        return tuple(
            min(1000, max(0.1, round(side * ratio, 2)))
            for side, ratio in zip(old.size, ratios, strict=True)
        )
    return tuple(min(1000, max(0.1, round(width * ratio / after[0], 2))) for ratio in after)


def validated(**fields: object) -> SpaceObject:
    return checked(SpaceObject, **fields)


def checked(kind: type[Checked], **fields: object) -> Checked:
    """A checked object, with a problem explained in words instead of Pydantic's report."""
    try:
        return kind.model_validate(fields)
    except ValidationError as error:
        problem = error.errors()[0]
        words = problem["msg"].removeprefix("Value error, ")
        where = ".".join(str(step) for step in problem["loc"])
        raise ValueError(f"{where}: {words}" if where else words) from None
