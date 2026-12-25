"""Turning a written reply into something that sounds right when spoken.

The voice only knows English spelling rules, which mangle Filipino ("sige" becomes "sidge").
Filipino is written almost exactly as it sounds, so those words get their sounds from a few
rules instead.
"""

import gzip
import re
from collections.abc import Callable
from functools import cache
from pathlib import Path

WORD = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?")

# Common words, some spelled like English ones ("may", "at"), that mark a sentence as Filipino.
MARKERS = frozenset(
    "ang ng mga sa na ko mo ka po ako ikaw siya kami tayo sila natin namin yung yan yun ito iyan "
    "kasi lang din rin naman hindi oo kung para pero ba pa nga daw raw ano sino saan bakit paano "
    "kailan dito doon diyan wala meron gusto dapat pwede puwede salamat sige kumusta ni si kay "
    "niya nila mong kang akin iyo atin araw bukas ngayon mamaya".split()
)
ONLY_FILIPINO_NEARBY = frozenset({"may", "at", "ate", "sana", "man", "bait", "pang", "tao", "din"})
SPECIAL = {"ng": "nɐŋ", "mga": "mɐŋˈa"}

CONSONANTS = {
    "ng": "ŋ", "ts": "ʧ", "dy": "ʤ", "sy": "ʃ", "ny": "nj", "b": "b", "d": "d", "g": "ɡ", "h": "h",
    "k": "k", "l": "l", "m": "m", "n": "n", "p": "p", "r": "ɾ", "s": "s", "t": "t", "w": "w",
    "y": "j",
}  # fmt: skip
VOWELS = {"a": "a", "e": "ɛ", "i": "i", "o": "o", "u": "u"}
SYLLABLE = re.compile(
    r"(ng|ts|dy|sy|ny|[bdghklmnprst][lrwy]|[bdghklmnprstwy])?([aeiou])"
    r"(?:(ng|[bdghklmnprstwy])(?![aeiou]))?"
)


@cache
def english_words() -> frozenset[str]:
    packed = Path(__file__).parent / "data" / "english_words.txt.gz"
    return frozenset(gzip.decompress(packed.read_bytes()).decode().split())


def filipino_sounds(word: str) -> str | None:
    """The sounds of a word that follows Filipino spelling, or None if it doesn't."""
    word = word.lower()
    if word in SPECIAL:
        return SPECIAL[word]
    syllables = []
    at = 0
    while at < len(word):
        match = SYLLABLE.match(word, at)
        if not match:
            return None
        syllables.append(match.groups())
        at = match.end()

    def sound(letters: str | None) -> str:
        if not letters:
            return ""
        return CONSONANTS.get(letters) or "".join(CONSONANTS[letter] for letter in letters)

    # Small joining words are never stressed; others are, on the second-last syllable.
    stressed = -1 if len(syllables) == 1 and word in MARKERS else max(len(syllables) - 2, 0)
    return "".join(
        sound(start) + ("ˈ" if number == stressed else "") + VOWELS[vowel] + sound(end)
        for number, (start, vowel, end) in enumerate(syllables)
    )


def pronounce(sentence: str, english: Callable[[str], str]) -> str:
    """The sounds of a sentence. `english` turns English text into sounds."""
    words = [match.group().lower() for match in WORD.finditer(sentence)]
    is_filipino = sum(word in MARKERS for word in words) >= 2

    def reading(word: str) -> str | None:
        lower = word.lower()
        known = lower in english_words()
        if is_filipino and (lower in MARKERS or lower in ONLY_FILIPINO_NEARBY):
            return filipino_sounds(word)
        if known or (word.isupper() and len(word) <= 4) or len(word) < 3:
            return None
        return filipino_sounds(word)

    parts: list[str] = []
    english_from = 0
    for match in WORD.finditer(sentence):
        sounds = reading(match.group())
        if sounds is None:
            continue
        parts += [_english_part(sentence[english_from : match.start()], english), sounds]
        english_from = match.end()
    parts.append(_english_part(sentence[english_from:], english))
    joined = " ".join(part for part in parts if part)
    return re.sub(r"\s+([,.!?;:…])", r"\1", joined)


def _english_part(text: str, english: Callable[[str], str]) -> str:
    # Marks that belong to the Filipino word before must stay next to it.
    first = re.search(r"[^\s,.!?;:…—\"'()]", text)
    if first:
        return f"{_marks(text[: first.start()])} {english(text[first.start() :])}".strip()
    return _marks(text)


def _marks(text: str) -> str:
    return "".join(character for character in text if character in ",.!?;:…—").strip()


# What to say


def speakable(markdown: str) -> str:
    """Plain words for one paragraph or line of Markdown."""
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://(?:www\.)?([^\s/)]+)\S*", r"\1", text)
    text = re.sub(r"^\s*(?:#{1,6}|>|[-*+]|\d+[.)])\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"(\*\*|__|~~|`)", "", text)
    text = re.sub(r"(?<!\w)[*_]|[*_](?!\w)", "", text)
    text = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", text)
    return " ".join(text.split())


class SpeechText:
    """Cuts a reply into sentences to speak while it is still being written."""

    # Long enough that "Dr." or "3.5" isn't taken for a sentence, short enough to start soon.
    SENTENCE_END = re.compile(r"(?<=[.!?…])[\"')\]*_]*\s+(?=[\"'(\[*_]*[A-Z0-9¿¡])|\n+")
    # The very first words are worth cutting earlier, because someone is waiting to hear them.
    FIRST_PAUSE = re.compile(r"(?<=[^\W\d][.!?…])[\"')\]*_]*(?=\s|$)|(?<=[^\W\d][,;:])\s+")
    FIRST_CLAUSE_CHARACTERS = 24
    ABBREVIATION = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Engr|Prof|St|vs|etc|e\.g|i\.e|approx|No|Fig)\.$")

    def __init__(self) -> None:
        self._text = ""
        self._in_code = False
        self._said_table = False
        self._said_anything = False

    def add(self, piece: str) -> list[str]:
        self._text += piece
        first = [] if self._said_anything else self._take_first()
        return first + self._take(final=False)

    def finish(self) -> list[str]:
        return self._take(final=True)

    def _take_first(self) -> list[str]:
        for match in self.FIRST_PAUSE.finditer(self._text):
            part = self._text[: match.start()]
            ends_sentence = part[-1] not in ",;:"
            if "`" in part or "\n" in part:
                return []
            if self.ABBREVIATION.search(part):
                continue
            if ends_sentence or len(part) >= self.FIRST_CLAUSE_CHARACTERS:
                self._text = self._text[match.end() :]
                return self._say(part)
        return []

    def _take(self, final: bool) -> list[str]:
        sentences = []
        start = 0
        for match in self.SENTENCE_END.finditer(self._text):
            if match.end() == len(self._text) and not final:
                break  # More of this gap may be on its way.
            part = self._text[start : match.start()]
            if self.ABBREVIATION.search(part) or re.fullmatch(r"\s*\d+[.)]", part):
                continue
            sentences += self._say(part)
            start = match.end()
        self._text = self._text[start:]
        if final:
            sentences += self._say(self._text)
            self._text = ""
        return sentences

    def _say(self, part: str) -> list[str]:
        line = part.strip()
        if line.startswith("```"):
            self._in_code = not self._in_code
            return ["The code is on your screen."] if self._in_code else []
        if self._in_code:
            return []
        if line.startswith("|"):
            if self._said_table:
                return []
            self._said_table = True
            return ["The table is on your screen."]
        self._said_table = False
        text = speakable(line)
        if not re.search(r"\w", text):
            return []
        self._said_anything = True
        return [text]
