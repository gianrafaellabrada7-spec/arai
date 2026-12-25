"""Numbers as English words, which is also how they are mostly said in Filipino and Bisaya."""

import re

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
SCALES = ((1_000_000_000, "billion"), (1_000_000, "million"), (1_000, "thousand"), (100, "hundred"))

TIME = re.compile(r"\b(\d{1,2}):(\d{2})\b")
NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
HALF_OF_DAY = re.compile(r"(?<=[\d\s])([ap])\.?m\b\.?", re.IGNORECASE)
SIGNS = (
    (re.compile(r"[$]\s?(\d[\d,.]*\d|\d)"), r"\1 dollars"),
    (re.compile(r"(?:₱|\bPHP\s?)(\d[\d,.]*\d|\d)"), r"\1 pesos"),
    (re.compile(r"(?<=\d)\s?%"), " percent"),
    (re.compile(r"(?<=\d)\s?°\s?[CF]?\b"), " degrees"),
)


def whole(number: int) -> str:
    if number < 20:
        return ONES[number]
    if number < 100:
        rest = number % 10
        return TENS[number // 10 - 2] + (f" {ONES[rest]}" if rest else "")
    size, name = next(scale for scale in SCALES if number >= scale[0])
    rest = number % size
    return f"{whole(number // size)} {name}" + (f" {whole(rest)}" if rest else "")


def _digits(text: str) -> str:
    return " ".join(ONES[int(digit)] for digit in text)


def _number(match: re.Match[str]) -> str:
    before, _, after = match.group().replace(",", "").partition(".")
    if len(before) > 12 or (len(before) > 1 and before[0] == "0"):
        said = _digits(before)  # A code or phone number.
    elif len(before) == 4 and "," not in match.group() and 1100 <= int(before) < 2000:
        rest = before[2:]  # Most likely a year.
        ending = "hundred" if rest == "00" else f"oh {ONES[int(rest)]}" if rest[0] == "0" else None
        said = f"{whole(int(before[:2]))} {ending or whole(int(rest))}"
    else:
        said = whole(int(before))
    return f" {said}{f' point {_digits(after)}' if after else ''} "


def _time(match: re.Match[str]) -> str:
    hour, minutes = match.groups()
    if minutes == "00":
        return hour
    return f"{hour} {f'oh {int(minutes)}' if minutes[0] == '0' else minutes}"


def in_words(text: str) -> str:
    for sign, words in SIGNS:
        text = sign.sub(words, text)
    text = TIME.sub(_time, HALF_OF_DAY.sub(r" \1 m", text))
    text = NUMBER.sub(_number, text)
    return re.sub(r"\s+([,.!?;:])", r"\1", " ".join(text.split()))
