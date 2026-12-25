"""Let a brain build in the Create space.

These are all safe: they change only ARAI's own space, never a file of the user's, and every
one of them can be undone.
"""

from ..permissions.gate import Action, Level
from ..tools.registry import Prepared, Tool
from .forms import (
    ALIASES,
    PLAIN_SHAPES,
    POLYGONS,
    Part,
    assembled,
    fitted,
    proportions,
    read_outline,
)
from .space import STYLES, Space, checked, usual_size

SIZES = ("width", "height", "depth")
TURNS = ("turn_x", "turn_y", "turn_z")
FORM = ("sides", "top", "twist", "hole")


def _number(description: str) -> dict:
    return {"type": "number", "description": description}


LOOK = {
    "name": {"type": "string", "description": "A short name to call it by"},
    "width": _number("Size along x, in cm"),
    "height": _number("Size along y, in cm"),
    "depth": _number("Size along z, in cm"),
    "x": _number("Centre, in cm. Right is positive"),
    "z": _number("Centre, in cm. Toward the viewer is positive"),
    "bottom": _number("Height of its underside above the floor, in cm. Use it to stack things"),
    "turn_x": _number("Rotation about x, in degrees"),
    "turn_y": _number("Rotation about the vertical axis, in degrees"),
    "turn_z": _number("Rotation about z, in degrees"),
    "color": {"type": "string", "description": "A code like #22d8f5, or a simple colour name"},
    "style": {"type": "string", "enum": list(STYLES)},
}
WHICH = {
    "type": "string",
    "description": 'Its number or name, or "selected" for the one the user is working on',
}
SHAPE = {"type": "string", "enum": [*PLAIN_SHAPES, *POLYGONS]}
MAKE = {
    "sides": {"type": "integer", "description": "Sides of a prism or pyramid, points of a star, "
              "teeth of a gear or steps of stairs. A box given 6 becomes a hexagon"},
    "top": _number("Size of the far end compared with the near one, 0 to 1. 0 is a point. The "
                   "top of standing shapes, the front of flat ones such as a star"),
    "twist": _number("Degrees the far end is twisted, for shapes with corners"),
    "hole": _number("A round hole through a flat shape, 0 to 0.95 of its width"),
    "outline": {
        "type": "array",
        "items": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
        "description": "A shape of your own: its corners in cm as [right, up], in order around "
                       "it, without crossing. Use this instead of shape",
    },
    "drawn": {
        "type": "string",
        "enum": ["front", "top", "spin"],
        "description": "How the outline is meant. front: seen from the front, depth cm thick. "
                       "top: a floor plan, height cm tall. spin: the right half of a silhouette "
                       "from bottom to top, as [distance from the middle, height], turned all the "
                       "way round like a vase or bottle",
    },
    "smooth": {"type": "boolean", "description": "Curve the outline through its corners"},
}  # fmt: skip
PART = {k: v for k, v in LOOK.items() if k not in ("name", "style")}


def _parameters(properties: dict, *required: str) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }


def _numbers(arguments: dict, names: tuple[str, ...]) -> dict[str, float]:
    """The numbers that were given. Smaller models sometimes send them as text."""
    found = {}
    for name in names:
        if (value := arguments.get(name)) is None:
            continue
        try:
            found[name] = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{name} has to be a number.") from None
    return found


def _form(arguments: dict) -> dict:
    """The shape that was asked for, with only what was said about it."""
    found: dict = _numbers(arguments, FORM)
    if "sides" in found:
        found["sides"] = round(found["sides"])
    if shape := str(arguments.get("shape") or "").strip().lower():
        if shape in POLYGONS:
            shape, found["sides"] = "prism", POLYGONS[shape]
        shape = ALIASES.get(shape, shape)
        if shape not in PLAIN_SHAPES:
            raise ValueError(
                f"The shapes are {', '.join(PLAIN_SHAPES)}. For anything else, give an outline, "
                "or build it from parts with create_model."
            )
        found["shape"] = shape
    return found


def _made(arguments: dict) -> tuple[dict, tuple[float, float, float]]:
    """A new shape or part: its form, and its size where not every side was given."""
    form, given = _form(arguments), _numbers(arguments, SIZES)
    if arguments.get("outline"):
        drawn = arguments.get("drawn") or "front"
        points = read_outline(arguments["outline"], drawn, bool(arguments.get("smooth")))
        _, (wide, high), corners = fitted(points, drawn)
        form = {**form, "shape": "custom", "outline": corners, "drawn": drawn}
        thick = max(wide, high) / 4
        usual = {"front": (wide, high, thick), "top": (wide, thick, high)}.get(
            drawn, (wide, high, wide)
        )
    elif "shape" not in form:
        raise ValueError("Say which shape, or give an outline.")
    else:
        # One size alone sets the others, in the proportions that suit the shape.
        ratios = proportions(form["shape"], form.get("sides"))
        usual = usual_size(form["shape"], 20, form.get("sides"))
        if len(given) == 1:
            [(side, value)] = given.items()
            usual = tuple(value * ratio / ratios[SIZES.index(side)] for ratio in ratios)
    return form, tuple(given.get(s, round(u, 2)) for s, u in zip(SIZES, usual, strict=True))


def _part(arguments: object, number: int) -> Part:
    if not isinstance(arguments, dict):
        raise ValueError(f"Part {number} has to be a shape with sizes.")
    try:
        form, size = _made(arguments)
        turns = _numbers(arguments, TURNS)
        place = _numbers(arguments, ("x", "z", "bottom"))
        middle = (place.get("x", 0), place.get("bottom", 0) + size[1] / 2, place.get("z", 0))
        return checked(
            Part, **form, size=size, position=middle, color=arguments.get("color") or "",
            rotation=tuple(turns.get(turn, 0) for turn in TURNS),
        )  # fmt: skip
    except ValueError as error:
        raise ValueError(f"Part {number}: {error}") from None


def create_tools(space: Space) -> list[Tool]:
    def action(tool: str, title: str, detail: str) -> Action:
        return Action(tool, Level.SAFE, title, detail)

    def look(arguments: dict) -> Prepared:
        async def run() -> str:
            wanted = arguments.get("object")
            return space.find(wanted).details() if wanted else space.summary()

        return Prepared(action("look_at_space", "Look at the Create space", ""), run)

    def create(arguments: dict) -> Prepared:
        form, size = _made(arguments)
        turns = _numbers(arguments, TURNS)
        extra = {k: arguments[k] for k in ("color", "style") if arguments.get(k)}

        async def run() -> str:
            item = space.add(
                form.pop("shape"),
                name=arguments.get("name"),
                size=size,
                **form,
                rotation=tuple(turns.get(turn, 0) for turn in TURNS),
                by="arai",
                **_numbers(arguments, ("x", "z", "bottom")),
                **extra,
            )
            return f"Created {item.describe()}"

        name = arguments.get("name") or arguments.get("shape") or "custom shape"
        return Prepared(action("create_object", "Create a 3D object", name), run)

    def model(arguments: dict) -> Prepared:
        given = arguments.get("parts")
        if not isinstance(given, list):
            raise ValueError("Give the parts as a list.")
        parts, middle, size = assembled([_part(p, i) for i, p in enumerate(given, 1)])
        made = {"shape": "model", "parts": parts, "frame": size}
        look = {k: arguments[k] for k in ("color", "style") if arguments.get(k)}

        async def run() -> str:
            if arguments.get("object"):
                old = space.find(arguments["object"])
                place = (old.position[0], old.bottom + size[1] / 2, old.position[2])
                changes = {**made, "size": size, "position": place, "name": arguments["name"]}
                item = space.update(old.id, {**changes, **look}, by="arai")
                return f"Rebuilt {item.describe()}"
            item = space.add(
                made.pop("shape"), name=arguments["name"], size=size, by="arai",
                bottom=max(0, middle[1] - size[1] / 2), **made, **{"style": "solid", **look},
                **_numbers(arguments, ("x", "z")),
            )  # fmt: skip
            return f"Created {item.describe()}"

        return Prepared(action("create_model", "Build a 3D model", arguments["name"]), run)

    def change(arguments: dict) -> Prepared:
        async def run() -> str:
            item = space.find(arguments["object"])
            stood = item.bottom
            numbers = _numbers(arguments, (*SIZES, *TURNS, "x", "z", "bottom", "scale"))
            changes = {k: arguments[k] for k in ("name", "color", "style") if arguments.get(k)}
            changes |= _form(arguments)
            if arguments.get("outline"):
                form, usual = _made(arguments)
                changes |= form
                if form["drawn"] != "spin" and "scale" not in numbers:
                    # How thick it is stays as it was, unless a new thickness was given.
                    thick = 1 if form["drawn"] == "top" else 2
                    kept = numbers.get(SIZES[thick], item.size[thick])
                    usual = tuple(kept if i == thick else side for i, side in enumerate(usual))
                item = item.model_copy(update={"size": usual})
                changes["size"] = usual
            elif set(changes) & {"shape", "sides"}:
                item = space.changed(item.id, changes)
            scale = numbers.get("scale", 1)
            size = tuple(
                numbers.get(side, old * scale) for side, old in zip(SIZES, item.size, strict=True)
            )
            if size != item.size:
                changes["size"] = size
            if any(turn in numbers for turn in TURNS):
                changes["rotation"] = tuple(
                    numbers.get(turn, old) for turn, old in zip(TURNS, item.rotation, strict=True)
                )
            if any(key in numbers for key in ("x", "z", "bottom")):
                bottom = numbers.get("bottom", stood)
                changes["position"] = (
                    numbers.get("x", item.position[0]),
                    bottom + size[1] / 2,
                    numbers.get("z", item.position[2]),
                )
            if not changes:
                raise ValueError("Say what to change about it.")
            return f"Changed {space.update(item.id, changes, by='arai').describe()}"

        return Prepared(action("change_object", "Change a 3D object", arguments["object"]), run)

    def copy(arguments: dict) -> Prepared:
        async def run() -> str:
            item = space.duplicate(space.find(arguments["object"]).id, by="arai")
            return f"Copied. The new one is {item.describe()}"

        return Prepared(action("copy_object", "Copy a 3D object", arguments["object"]), run)

    def remove(arguments: dict) -> Prepared:
        wanted = arguments["object"]

        async def run() -> str:
            if wanted.strip().lower() == "everything":
                space.clear(by="arai")
                return "The space is empty now. Undo brings everything back."
            return f"Removed {space.remove(space.find(wanted).id, by='arai').name}."

        return Prepared(action("remove_object", "Remove a 3D object", wanted), run)

    def undo(_arguments: dict) -> Prepared:
        async def run() -> str:
            space.undo(by="arai")
            return f"Undone. {space.summary()}"

        return Prepared(action("undo_in_space", "Undo in the Create space", ""), run)

    return [
        Tool("look_at_space",
             "List the 3D objects in the Create space, with their sizes and places, and which "
             "one is selected. Look before placing something relative to another object. Give an "
             "object to get its corners or parts in full, ready to change and build again.",
             _parameters({"object": WHICH}), look),
        Tool("create_object",
             "Create a 3D object in the Create space, which opens for the user to see. The user "
             "can then move and stretch it with their hands or mouse. Give a shape, or an "
             "outline for anything else that is one flat or round piece. Without x and z it goes "
             "in a free place on the floor.",
             _parameters({"shape": SHAPE, **MAKE, **LOOK}), create),
        Tool("create_model",
             "Build one thing from several parts, such as a chair, a rocket or a tower. It "
             "becomes a single object that moves and stretches as one. Work out the real "
             "proportions first. If you don't know them, or the user asks, search the web for "
             "its shape and measurements. Make parts touch, and give them colors.",
             _parameters({"name": LOOK["name"],
                          "parts": {"type": "array", "items": {
                              "type": "object",
                              "properties": {"shape": SHAPE, **MAKE, **PART},
                              "additionalProperties": False,
                          }, "description": "Up to 60 parts. Their places are relative to each "
                                            "other, standing on the floor at 0"},
                          "object": {"type": "string", "description": "An existing object to "
                                     "rebuild with these parts, instead of adding a new one"},
                          "color": LOOK["color"], "style": LOOK["style"],
                          "x": LOOK["x"], "z": LOOK["z"]}, "name"), model),
        Tool("change_object",
             "Resize, move, turn, rename, recolor or reshape one object in the Create space. "
             "Only what you give changes.",
             _parameters({"object": WHICH, "shape": SHAPE, **MAKE, **LOOK,
                          "scale": _number("Multiply its whole size. 2 doubles it")}, "object"),
             change),
        Tool("copy_object",
             "Make a copy of one object in the Create space, just to the right of it.",
             _parameters({"object": WHICH}, "object"), copy),
        Tool("remove_object",
             'Remove one object from the Create space, or "everything" if the user asked for that.',
             _parameters({"object": WHICH}, "object"), remove),
        Tool("undo_in_space", "Take back the last change in the Create space.",
             _parameters({}), undo),
    ]  # fmt: skip
