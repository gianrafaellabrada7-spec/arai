"""The forms an object can take: named shapes, drawn outlines, and models made of parts.

Everything here is plain numbers that are checked before they are kept. Nothing that a brain or a
web page provides is ever run as code.
"""

import math
from collections.abc import Sequence
from itertools import pairwise
from typing import Annotated, Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..colors import color_code

Shape = Literal[
    "box", "sphere", "cylinder", "cone", "pyramid", "ring", "wedge", "tube", "dome", "star",
    "heart", "prism", "diamond", "octahedron", "dodecahedron", "icosahedron", "capsule", "drop",
    "spring", "knot", "arrow", "plus", "moon", "gear", "arch", "stairs", "bolt", "custom", "model",
]  # fmt: skip
SHAPES: tuple[str, ...] = get_args(Shape)
# These need more than a name: an outline, or parts.
MADE = ("custom", "model")
PLAIN_SHAPES = tuple(shape for shape in SHAPES if shape not in MADE)

# How many sides, points, teeth or steps a shape has unless told otherwise.
SIDES = {"prism": 6, "pyramid": 4, "star": 5, "gear": 12, "diamond": 8, "stairs": 5}
LEAST_SIDES = {"stairs": 2}
POLYGONS = {"triangle": 3, "square": 4, "pentagon": 5, "hexagon": 6, "heptagon": 7, "octagon": 8,
            "nonagon": 9, "decagon": 10}  # fmt: skip
ALIASES = {"cube": "box", "cuboid": "box", "donut": "ring", "torus": "ring", "crescent": "moon",
           "cross": "plus", "lightning": "bolt", "coil": "spring", "helix": "spring",
           "gem": "diamond", "teardrop": "drop", "ball": "sphere", "pill": "capsule"}  # fmt: skip
# Shapes with a flat outline that is pushed out, so a hole can go straight through.
FLAT = {"box", "prism", "wedge", "star", "heart", "arrow", "plus", "moon", "gear", "arch", "stairs",
        "bolt", "custom"}  # fmt: skip
# Width, height and depth compared with each other. Anything not listed is as wide as it is high.
PROPORTIONS: dict[str, tuple[float, float, float]] = {
    "ring": (1, 0.2, 1),
    "dome": (1, 0.5, 1),
    "star": (1, 1, 0.25),
    "heart": (1, 1, 0.25),
    "diamond": (1, 0.65, 1),
    "capsule": (0.5, 1, 0.5),
    "drop": (0.65, 1, 0.65),
    "spring": (0.6, 1, 0.6),
    "knot": (1, 1, 0.45),
    "arrow": (1, 0.6, 0.2),
    "plus": (1, 1, 0.3),
    "moon": (0.75, 1, 0.25),
    "gear": (1, 1, 0.25),
    "arch": (1, 1, 0.4),
    "bolt": (0.6, 1, 0.2),
}

# Twisting only shows on shapes with corners around the axis it turns on.
TWISTS = FLAT | {"pyramid"}

MAX_POINTS = 160
MAX_PARTS = 60
SMOOTH_POINTS = 96
TINY = 1e-6

Length = Annotated[float, Field(ge=0.1, le=1000, allow_inf_nan=False)]
Place = Annotated[float, Field(ge=-2000, le=2000, allow_inf_nan=False)]
Angle = Annotated[float, Field(ge=-36000, le=36000, allow_inf_nan=False)]
Fraction = Annotated[float, Field(ge=-0.5001, le=0.5001, allow_inf_nan=False)]
Point = tuple[float, float]
Vec = tuple[float, float, float]
# Where an outline is seen from. "spin" turns it around the upright axis, like a vase.
Drawn = Literal["front", "top", "spin"]


class Form(BaseModel):
    """What something looks like inside its own box, whatever size that box is."""

    model_config = ConfigDict(extra="forbid")

    shape: Shape
    sides: Annotated[int, Field(ge=2, le=32)] | None = None
    # How wide the far end is compared with the near one, and how far it is twisted.
    top: Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)] = 1
    twist: Annotated[float, Field(ge=-1080, le=1080, allow_inf_nan=False)] = 0
    # A round hole through the middle, compared with the width.
    hole: Annotated[float, Field(ge=0, le=0.95, allow_inf_nan=False)] = 0
    # Corners as parts of the box, from -0.5 to 0.5.
    outline: Annotated[tuple[tuple[Fraction, Fraction], ...], Field(max_length=MAX_POINTS)] = ()
    drawn: Drawn = "front"

    @model_validator(mode="before")
    @classmethod
    def _settle(cls, data: Any) -> Any:
        """Turn "a box with six sides" into a prism, and refuse what a shape has no use for."""
        if not isinstance(data, dict):
            return data
        data = dict(data)
        shape, sides = data.get("shape"), data.get("sides")
        if sides is not None and shape not in SIDES:
            if shape in ("box", "cylinder", "custom", "tube"):
                if not (shape == "box" and sides == 4):
                    data["shape"] = shape = "prism"
            elif shape == "cone":
                data["shape"] = shape = "pyramid"
            else:
                raise ValueError(f"The number of sides can't be set for a {shape}.")
        data["sides"] = (sides or SIDES[shape]) if shape in SIDES else None
        if shape in ("pyramid", "cone") and data.get("top", 1) != 1:
            # Cut off below its point, it is the shape it would have been without one.
            if data["top"]:
                data["shape"] = shape = "prism" if shape == "pyramid" else "cylinder"
                data["sides"] = data["sides"] if shape == "prism" else None
            else:
                data["top"] = 1
        if data.get("twist") and (shape not in TWISTS or data.get("drawn") == "spin"):
            raise ValueError(f"Twisting a round {shape} wouldn't show.")
        if shape != "custom":
            data["outline"], data["drawn"] = (), "front"
        if shape not in FLAT or data.get("drawn") == "spin":
            if data.get("hole"):
                raise ValueError(f"A hole can't go through a {shape} like that.")
        return data

    @model_validator(mode="after")
    def _complete(self) -> "Form":
        if self.sides is not None and self.sides < LEAST_SIDES.get(self.shape, 3):
            raise ValueError("It needs at least 3 sides.")
        if self.shape == "custom":
            check_outline(self.outline, self.drawn)
        return self

    def says(self) -> str:
        """The form in words, for a brain."""
        text = self.shape
        if self.sides is not None:
            word = {"star": "points", "gear": "teeth", "stairs": "steps"}.get(self.shape, "sides")
            text += f" with {self.sides} {word}"
        if self.shape == "custom":
            text = f"custom shape ({len(self.outline)} corners, {self.drawn})"
        if self.top != 1:
            text += f", top {self.top:g}"
        if self.twist:
            text += f", twist {self.twist:g}"
        if self.hole:
            text += f", hole {self.hole:g}"
        return text


class Part(Form):
    """One piece of a model. Its place is measured from the model's middle, in cm."""

    position: tuple[Place, Place, Place]
    size: tuple[Length, Length, Length]
    rotation: tuple[Angle, Angle, Angle] = (0, 0, 0)
    color: str = ""  # Empty follows the model's own color.

    @field_validator("shape")
    @classmethod
    def _simple(cls, shape: str) -> str:
        if shape == "model":
            raise ValueError("A part can't be a model itself.")
        return shape

    @field_validator("color")
    @classmethod
    def _color(cls, color: str) -> str:
        return color_code(color) if color else ""


# Sizes


def polygon(sides: int) -> list[Point]:
    """An even polygon standing on a flat side, one unit from its middle to each corner."""
    first = -math.pi / 2 + math.pi / sides
    turns = [first + i * 2 * math.pi / sides for i in range(sides)]
    return [(math.cos(turn), math.sin(turn)) for turn in turns]


def box_of(points: Sequence[Point]) -> tuple[Point, Point]:
    """The middle and the size of what the points take up."""
    xs, ys = zip(*points, strict=True)
    middle = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    return middle, (max(xs) - min(xs), max(ys) - min(ys))


def proportions(shape: str, sides: int | None = None) -> Vec:
    if shape in ("prism", "pyramid"):
        _, (width, depth) = box_of(polygon(sides or SIDES[shape]))
        return (1, 1, depth / width)
    return PROPORTIONS.get(shape, (1, 1, 1))


# Outlines


def _crosses(a: Point, b: Point, c: Point, d: Point) -> bool:
    def side(p: Point, q: Point, r: Point) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return (side(a, b, c) * side(a, b, d) < -(TINY**2)) and (
        side(c, d, a) * side(c, d, b) < -(TINY**2)
    )


def area(points: Sequence[Point]) -> float:
    around = zip(points, [*points[1:], points[0]], strict=True)
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in around) / 2


def check_outline(points: Sequence[Point], drawn: str) -> None:
    if len(points) < 3:
        raise ValueError("An outline needs at least 3 corners.")
    if abs(area(points)) < 1e-4:
        raise ValueError("That outline is flat. Its corners have to enclose something.")
    if drawn == "spin" and min(x for x, _ in points) < -TINY:
        raise ValueError("A spun outline has to stay on one side of the middle.")
    sides = [*pairwise(points), (points[-1], points[0])]
    for i, (a, b) in enumerate(sides):
        for c, d in sides[i + 2 :]:
            if _crosses(a, b, c, d):
                raise ValueError("The sides of that outline cross each other.")


def smoothed(points: list[Point], closed: bool = True) -> list[Point]:
    """A flowing curve through the points."""
    count = len(points)
    steps = max(1, SMOOTH_POINTS // count)
    if steps == 1:
        return points

    def at(i: int) -> Point:
        return points[i % count] if closed else points[min(max(i, 0), count - 1)]

    curve: list[Point] = []
    for i in range(count if closed else count - 1):
        before, start, end, after = (at(i + offset) for offset in (-1, 0, 1, 2))
        for step in range(steps):
            t = step / steps
            curve.append(tuple(
                0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2
                       + (3 * b - a - 3 * c + d) * t**3)
                for a, b, c, d in zip(before, start, end, after, strict=True)
            ))  # fmt: skip
    return curve if closed else [*curve, points[-1]]


def read_outline(given: object, drawn: str, smooth: bool = False) -> list[Point]:
    """An outline in cm, as a brain or the window gave it, made ready to use."""
    try:
        points = [(float(x), float(y)) for x, y in given]  # type: ignore[attr-defined]
    except (TypeError, ValueError):
        raise ValueError("An outline is a list like [[0, 0], [10, 0], [5, 8]].") from None
    if not all(math.isfinite(value) and abs(value) <= 2000 for p in points for value in p):
        raise ValueError("The outline's corners have to lie within 2000 cm.")
    if len(points) > MAX_POINTS:
        raise ValueError(f"An outline can have at most {MAX_POINTS} corners.")
    closed = len(points) > 2 and math.dist(points[0], points[-1]) < TINY
    if closed:
        points.pop()
    if drawn == "spin":
        points = [(max(0.0, x), y) for x, y in points]
        if smooth and len(points) > 2:
            points = [(max(0.0, x), y) for x, y in smoothed(points, closed=closed)]
        if not closed:  # The line is the outside of something solid. Close it along the axis.
            points = [(0.0, points[0][1]), *points, (0.0, points[-1][1])]
    elif smooth and len(points) > 2:
        points = smoothed(points)
    kept = [p for p, following in zip(points, [*points[1:], *points[:1]], strict=True)
            if math.dist(p, following) > TINY]  # fmt: skip
    if len(kept) < 3:
        raise ValueError("An outline needs at least 3 different corners.")
    return kept


def fitted(points: list[Point], drawn: str) -> tuple[Point, Point, tuple[Point, ...]]:
    """Its middle and size in cm, and its corners as parts of that size."""
    middle, (wide, high) = box_of(points)
    if drawn == "spin":  # The axis stays where it is, and the outline goes all the way round.
        middle, wide = (0.0, middle[1]), 2 * max(x for x, _ in points)
    if wide < 0.1 or high < 0.1:
        raise ValueError("That outline is flat. Its corners have to enclose something.")
    corners = tuple(
        (round((x - middle[0]) / wide, 5), round((y - middle[1]) / high, 5)) for x, y in points
    )
    return middle, (wide, high), corners


# Models


def turning(rotation: Sequence[float]) -> list[Vec]:
    """The rotation about x, then y, then z, as the rows of a matrix. Matches the window's."""
    (a, b), (c, d), (e, f) = ((math.cos(r), math.sin(r)) for r in map(math.radians, rotation))
    return [
        (c * e, -c * f, d),
        (a * f + b * e * d, a * e - b * f * d, -b * c),
        (b * f - a * e * d, b * e + a * f * d, a * c),
    ]


def turned(offset: Sequence[float], rotation: Sequence[float]) -> Vec:
    rows = turning(rotation)
    return tuple(sum(r * o for r, o in zip(row, offset, strict=True)) for row in rows)


ROUND = {"cylinder", "cone", "tube", "dome", "ring", "capsule", "drop", "spring", "diamond"}


def _reach(part: Part) -> Vec:
    """How far a part goes from its middle along x, y and z, turned as it is."""
    x, y, z = (side / 2 for side in part.size)
    reach = []
    for row in turning(part.rotation):
        across, up, forward = row[0] * x, row[1] * y, row[2] * z
        if part.shape == "sphere":
            reach.append(math.hypot(across, up, forward))
        elif part.shape in ROUND or part.drawn == "spin":
            reach.append(math.hypot(across, forward) + abs(up))
        else:
            reach.append(abs(across) + abs(up) + abs(forward))
    return tuple(reach)


def assembled(parts: list[Part]) -> tuple[tuple[Part, ...], Vec, Vec]:
    """The parts measured from their common middle, that middle, and the size they take up."""
    if not parts:
        raise ValueError("A model needs at least one part.")
    if len(parts) > MAX_PARTS:
        raise ValueError(f"A model can have at most {MAX_PARTS} parts.")
    reaches = [_reach(part) for part in parts]
    ends = list(zip(parts, reaches, strict=True))
    low = [min(p.position[i] - r[i] for p, r in ends) for i in range(3)]
    high = [max(p.position[i] + r[i] for p, r in ends) for i in range(3)]
    middle = tuple((a + b) / 2 for a, b in zip(low, high, strict=True))
    moved = tuple(
        part.model_copy(update={"position": tuple(
            round(p - m, 4) for p, m in zip(part.position, middle, strict=True)
        )})
        for part in parts
    )  # fmt: skip
    return moved, middle, tuple(b - a for a, b in zip(low, high, strict=True))
