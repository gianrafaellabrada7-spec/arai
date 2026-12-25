"""Let a brain change how ARAI looks.

This is safe: it only touches ARAI's own windows, shows at once, and can be put back.
"""

from pydantic import ValidationError

from ..permissions.gate import Action, Level
from ..tools.registry import Prepared, Tool
from .look import (
    BACKDROPS,
    CHAT_WIDTHS,
    CORNERS,
    FONTS,
    HAND_MARKERS,
    SIDES,
    SPACE_BACKDROPS,
    SPACE_FLOORS,
    THEMES,
    VISUALS,
    Look,
    theme_colors,
)

COLOR = "A code like #1a0b2e, or a simple colour name"
OWN_COLOR = f"{COLOR}, or theme to follow the app's colours"
CHOICES = {
    "theme": {
        "type": "string",
        "enum": [*THEMES, "original"],
        "description": "A ready set of colours. original puts every part of the look back",
    },
    "saved_look": {"type": "string", "description": "The name of a look the user saved"},
    "save_as": {
        "type": "string",
        "description": "Save the look under this name, after the other changes",
    },
    "accent": {"type": "string", "description": f"Highlights and the central visual. {COLOR}"},
    "second": {"type": "string", "description": f"The second highlight colour. {COLOR}"},
    "background": {
        "type": "string",
        "description": f"{COLOR}. Prefer a deep shade by code, such as #150a26 for purple, "
        "unless the user wants it bright",
    },
    "backdrop": {
        "type": "string",
        "enum": list(BACKDROPS),
        "description": "What is drawn on the background. picture is the one the user chose",
    },
    "visual": {
        "type": "string",
        "enum": list(VISUALS),
        "description": "The shape of the animated central visual",
    },
    "visual_size": {"type": "number", "description": "1 is normal. From 0.6 to 1.4"},
    "corners": {"type": "string", "enum": list(CORNERS)},
    "sidebar": {"type": "string", "enum": list(SIDES)},
    "chat_width": {"type": "string", "enum": list(CHAT_WIDTHS)},
    "font": {"type": "string", "enum": list(FONTS)},
    "text_size": {"type": "number", "description": "1 is normal. From 0.85 to 1.4"},
    "see_through": {
        "type": "number",
        "description": "How much shows through panels, from 0 to 0.8",
    },
    "picture_dim": {"type": "number", "description": "Darkens the picture, from 0 to 0.9"},
    "picture_blur": {"type": "integer", "description": "Blurs the picture, from 0 to 30"},
    "motion": {"type": "boolean", "description": "Whether anything is animated"},
    "hand_color": {
        "type": "string",
        "description": f"The marker that follows the user's hand in the Create space. {OWN_COLOR}",
    },
    "hand_color_2": {
        "type": "string",
        "description": f"Another colour for the second hand. {OWN_COLOR}",
    },
    "hand_marker": {
        "type": "string",
        "enum": list(HAND_MARKERS),
        "description": "The marker's shape. hand draws the whole hand with its fingers",
    },
    "hand_size": {"type": "number", "description": "The marker's size. 1 is normal, 0.5 to 2.5"},
    "space_backdrop": {
        "type": "string",
        "enum": list(SPACE_BACKDROPS),
        "description": "Behind the 3D objects in Create only. app is the same as the rest of ARAI",
    },
    "space_background": {
        "type": "string",
        "description": f"The 3D space's own background colour. {OWN_COLOR}",
    },
    "space_floor": {"type": "string", "enum": list(SPACE_FLOORS)},
    "space_floor_color": {"type": "string", "description": f"The 3D space's floor. {OWN_COLOR}"},
}


def appearance_tools(look: Look) -> list[Tool]:
    def change(arguments: dict) -> Prepared:
        given = {k: v for k, v in arguments.items() if k in CHOICES and v not in (None, "")}
        if not given:
            raise ValueError(f"Say what to change: {', '.join(CHOICES)}.")
        detail = ", ".join(f"{name.replace('_', ' ')}: {value}" for name, value in given.items())
        theme = given.pop("theme", None)
        saved_look, save_as = given.pop("saved_look", None), given.pop("save_as", None)
        # Colours named along with a theme win over the theme's own.
        colors = theme_colors(theme) if theme not in (None, "original") else {}

        async def run() -> str:
            try:
                if theme == "original":
                    look.reset()
                if saved_look:
                    look.use(saved_look)
                if colors or given:
                    look.change({**colors, **given})
                if save_as:
                    look.save(save_as)
            except ValidationError as error:
                problem = error.errors()[0]
                where = str(problem["loc"][-1])
                text = problem["msg"].removeprefix("Value error, ")
                raise ValueError(f"{where}: {text}") from None
            now = look.current.model_dump(exclude={"picture"})
            return "Changed. The look is now " + ", ".join(f"{k} {v}" for k, v in now.items())

        action = Action("change_appearance", Level.SAFE, "Change how ARAI looks", detail)
        return Prepared(action, run)

    return [
        Tool(
            "change_appearance",
            "Change how the ARAI app itself looks, including the hand markers and the 3D space in "
            "Create. Only what you give changes, and the user sees it at once.",
            {
                "type": "object",
                "properties": CHOICES,
                "required": [],
                "additionalProperties": False,
            },
            change,
        )
    ]
