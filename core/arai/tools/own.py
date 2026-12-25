"""ARAI changing its own settings and moving around its own app, when the user asks.

Turning something off is always fine, and so is a matter of taste, like the voice. Letting
ARAI hear, see or send more than before is different. That happens straight away only when the
user's own words ask for it and nothing from outside was read first in the same turn. Otherwise
it needs a click, so a file or web page can't talk ARAI into it.

A new setting becomes controllable by adding a Control for it to CONTROLS.
"""

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from ..config import VOICE_NAMES, Settings
from ..permissions.gate import Action, Level
from .files import parameters
from .registry import Prepared, Tool

ON = {"on", "true", "yes", "enable", "enabled", "1"}
OFF = {"off", "false", "no", "disable", "disabled", "0"}


@dataclass(frozen=True)
class Control:
    """One setting that ARAI may change."""

    setting: str
    title: str
    # The values as the model writes them, and what they are in the settings. None means that
    # it is free text or a number, which the settings check themselves.
    values: dict[str, Any] | None
    hint: str = ""
    # Values that let ARAI hear, see or send more, and words that show the user meant this.
    opens_up: tuple[Any, ...] = ()
    asked_with: str = ""
    # The brain holds this, so it can only change between replies.
    after_reply: bool = False

    def read(self, text: str) -> Any:
        wanted = text.strip()
        if self.values is None:
            return wanted
        if self.values is SWITCH:
            if wanted.lower() in ON | OFF:
                return wanted.lower() in ON
        for name, value in self.values.items():
            if wanted.lower() in (name.lower(), str(value).lower()):
                return value
        raise ValueError(f"{self.title} can be: {', '.join(self.values)}.")

    def show(self, value: Any) -> str:
        names = {known: name for name, known in (self.values or {}).items()}
        return str(names.get(value, value))


SWITCH = {"on": True, "off": False}
MODELS = {
    "Opus": "claude-opus-5-6",
    "Sonnet": "claude-sonnet-5-6",
    "Haiku": "claude-haiku-5-5",
}

CONTROLS = [
    Control("camera_enabled", "Use the camera", SWITCH, "lets you take a photo when asked",
            opens_up=(True,), asked_with=r"camera|kamera|webcam|\bcam\b"),
    Control("voice_enabled", "Use voice", SWITCH, opens_up=(True,),
            asked_with=r"voice|speak|talk|listen|mic|boses|salita|usap|storya"),
    Control("wake_word", 'Answer to "Hey ARAI"', SWITCH, "keeps the microphone open",
            opens_up=(True,),
            asked_with=r"\b(?:hey|he|hi)\W+(?:arai|array)|wake|\bname\b|pangalan"),
    Control("keep_talking", "Keep the conversation going", SWITCH,
            "listen again after every reply", opens_up=(True,),
            asked_with=r"conversation|convo|talk|listen|usap|storya|makinig|paminaw"),
    Control("voice_interrupt", "Stop talking when the user speaks", SWITCH),
    Control("voice_name", "Voice", {name: voice for voice, name in VOICE_NAMES.items()},
            "Atlas, Marcus, Elio, Theo and Dante are natural male voices, Vera, Lena, Nora, Iris "
            "and Mia natural female ones, George, Fable, Lewis, Daniel, Emma and Isabella British"),
    Control("voice_speed", "Speaking speed", None, "0.7 to 1.4, where 1.0 is normal"),
    Control("voice_language", "Language the user speaks",
            {"mixed": "tl", "English only": "en"}, "mixed is English, Filipino and Bisaya"),
    Control("hand_grip", "How closed a pinch has to be", {n: n for n in ("easy", "normal", "firm")},
            "easy if pinches are missed, firm if things are grabbed by accident"),
    Control("hand_steadiness", "How hands are followed",
            {n: n for n in ("steady", "balanced", "quick")},
            "steady if it shakes, quick if it lags"),
    Control("hand_reach", "How far hands have to move", {n: n for n in ("small", "normal", "wide")},
            "small crosses the whole view with little movement"),
    Control("snap_cm", "Snap 3D objects to", {"off": 0, "1 cm": 1, "5 cm": 5, "10 cm": 10}),
    Control("brain", "Brain", {"Claude": "claude_plan", "local": "local"},
            "local is private but weaker", opens_up=("claude_plan",), asked_with=r"claude",
            after_reply=True),
    Control("claude_model", "Claude model", MODELS, "Opus is the most capable, Haiku the fastest",
            after_reply=True),
    Control("spoken_model", "Claude model for spoken questions",
            {**MODELS, "same as typing": ""}, after_reply=True),
    Control("user_name", "What to call the user", None, after_reply=True),
]  # fmt: skip

PLACES = {
    "chat": "Open the Chat page",
    "create": "Open the Create page",
    "memory": "Open the Memory page",
    "activity": "Open the Activity page",
    "appearance": "Open the Appearance page",
    "settings": "Open the Settings page",
    "show_small_window": "Show the small window",
    "hide_small_window": "Hide the small window",
    "hide_dashboard": "Hide the dashboard",
    "start_hands": "Start hand control",
    "stop_hands": "Stop hand control",
    "mute_microphone": "Turn the microphone off",
    "end_conversation": "End the conversation",
}
HANDS = re.compile(r"hand|kamay|kamot|camera|kamera", re.IGNORECASE)
OPENS_UP = "This lets ARAI hear, see or send more than it does now."


@dataclass(frozen=True)
class App:
    """What these tools need from the rest of ARAI."""

    settings: Callable[[], Settings]
    change: Callable[[dict], Awaitable[Any]]
    change_after_reply: Callable[[dict], None]
    # The user's words in this turn, or nothing once something from outside was read.
    own_words: Callable[[], str]
    go: Callable[[str], None]


def own_tools(app: App) -> list[Tool]:
    controls = {control.setting: control for control in CONTROLS}

    def allowed(tool: str, title: str, detail: str, asked: bool) -> Action:
        level = Level.SAFE if asked else Level.CHANGES
        return Action(tool, level, title, detail, reason="" if asked else OPENS_UP)

    def look(_arguments: dict) -> Prepared:
        async def run() -> str:
            now = app.settings()
            return "\n".join(
                f"{c.setting} ({c.title}): {c.show(getattr(now, c.setting))}" for c in CONTROLS
            )

        return Prepared(Action("look_at_settings", Level.SAFE, "Look at ARAI's settings", ""), run)

    def change(arguments: dict) -> Prepared:
        control = controls.get(arguments["setting"].strip())
        if control is None:
            raise ValueError("The user has to change that one in Settings themselves.")
        value = control.read(arguments["value"])
        before = getattr(app.settings(), control.setting)
        asked = value not in control.opens_up or bool(
            re.search(control.asked_with, app.own_words(), re.IGNORECASE)
        )
        detail = f"{control.title}: {control.show(value)}"

        async def run() -> str:
            if value == before:
                return f"It was already like that. {detail}"
            changes = {control.setting: value}
            if control.after_reply:
                Settings.model_validate({**app.settings().model_dump(), **changes})
                app.change_after_reply(changes)
                return f"This changes as soon as your reply ends. {detail}"
            await app.change(changes)
            return f"Changed. {detail} (it was {control.show(before)})"

        return Prepared(allowed("change_setting", "Change an ARAI setting", detail, asked), run)

    def go(arguments: dict) -> Prepared:
        place = arguments["action"].strip()
        if place not in PLACES:
            raise ValueError(f"The actions are: {', '.join(PLACES)}.")
        asked = place != "start_hands" or bool(HANDS.search(app.own_words()))
        if place == "start_hands" and not app.settings().camera_enabled:
            raise ValueError("Hand control needs the camera. Turn on camera_enabled first.")

        async def run() -> str:
            app.go(place)
            return f"Asked the app to: {PLACES[place].lower()}."

        return Prepared(allowed("use_app", PLACES[place], "", asked), run)

    described = "\n".join(
        f"- {c.setting}: {'any text' if c.values is None else ', '.join(c.values)}"
        + (f" ({c.hint})" if c.hint else "")
        for c in CONTROLS
    )
    return [
        Tool(
            "look_at_settings",
            "See how ARAI itself is set up now, for example before making the voice a bit faster.",
            parameters(),
            look,
        ),
        Tool(
            "change_setting",
            "Change one of ARAI's own settings, only when the user asks for it. For example "
            f"'enable camera' is camera_enabled on. The settings and their values:\n{described}",
            parameters(setting="The setting's name", value="The new value"),
            change,
        ),
        Tool(
            "use_app",
            "Open one of ARAI's own pages, show or hide its windows, start or stop hand control "
            "in the Create page, turn the microphone off, or end the spoken conversation, when "
            f"the user asks. The actions: {', '.join(PLACES)}.",
            parameters(action="One of the actions"),
            go,
        ),
    ]
