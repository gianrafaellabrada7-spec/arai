"""Colours people can call by name."""

COLORS = {
    "cyan": "#22d8f5", "blue": "#2f7dff", "red": "#ff4d4d", "green": "#3ddc84",
    "yellow": "#ffd84d", "orange": "#ff9440", "purple": "#a06bff", "pink": "#ff7ac8",
    "white": "#f2f7ff", "gray": "#8a97a8", "grey": "#8a97a8", "black": "#20262e",
    "brown": "#96633c", "gold": "#e6b63c", "silver": "#c3ccd6",
}  # fmt: skip


def color_code(value: str) -> str:
    text = value.strip().lower()
    code = COLORS.get(text, text)
    if len(code) == 7 and code[0] == "#" and all(c in "0123456789abcdef" for c in code[1:]):
        return code
    raise ValueError(f"'{value}' isn't a colour I know. Use a code like #22d8f5.")
