"""Let a brain build in the Create space.

These are all safe: they change only ARAI's own space, never a file of the user's, and every
one of them can be undone.
"""

from ..permissions.gate import Action, Level
from ..tools.registry import Prepared, Tool
from .space import SHAPES, STYLES, Space, usual_size

SIZES = ("width", "height", "depth")
TURNS = ("turn_x", "turn_y", "turn_z")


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


def create_tools(space: Space) -> list[Tool]:
    def action(tool: str, title: str, detail: str) -> Action:
        return Action(tool, Level.SAFE, title, detail)

    def look(_arguments: dict) -> Prepared:
        async def run() -> str:
            return space.summary()

        return Prepared(action("look_at_space", "Look at the Create space", ""), run)

    def create(arguments: dict) -> Prepared:
        shape = arguments["shape"].strip().lower()
        if shape not in SHAPES:
            raise ValueError(f"The shapes are {', '.join(SHAPES)}. Combine them for others.")
        given = _numbers(arguments, SIZES)
        # One size alone means the same size all round.
        across = next(iter(given.values())) if len(given) == 1 else 20
        usual = usual_size(shape, across)
        turns = _numbers(arguments, TURNS)
        extra = {k: arguments[k] for k in ("color", "style") if arguments.get(k)}

        async def run() -> str:
            item = space.add(
                shape,
                name=arguments.get("name"),
                size=tuple(given.get(s, u) for s, u in zip(SIZES, usual, strict=True)),
                rotation=tuple(turns.get(turn, 0) for turn in TURNS),
                by="arai",
                **_numbers(arguments, ("x", "z", "bottom")),
                **extra,
            )
            return f"Created {item.describe()}"

        name = arguments.get("name") or shape
        return Prepared(action("create_object", "Create a 3D object", name), run)

    def change(arguments: dict) -> Prepared:
        async def run() -> str:
            item = space.find(arguments["object"])
            numbers = _numbers(arguments, (*SIZES, *TURNS, "x", "z", "bottom", "scale"))
            changes = {k: arguments[k] for k in ("name", "color", "style") if arguments.get(k)}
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
                bottom = numbers.get("bottom", item.bottom)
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
             "one is selected. Look before placing something relative to another object.",
             _parameters({}), look),
        Tool("create_object",
             "Create a 3D object in the Create space, which opens for the user to see. The user "
             "can then move and stretch it with their hands or mouse. Build bigger things, such "
             "as a table, from several objects placed to touch each other. Without x and z it "
             "goes in a free place on the floor.",
             _parameters({"shape": {"type": "string", "enum": list(SHAPES)}, **LOOK}, "shape"),
             create),
        Tool("change_object",
             "Resize, move, turn, rename or recolour one object in the Create space. Only what "
             "you give changes.",
             _parameters({"object": WHICH, **LOOK,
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
