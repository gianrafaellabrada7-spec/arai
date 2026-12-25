"""Telling Bisaya, Filipino and English apart."""

import re

from .pronounce import MARKERS

# Small words that Bisaya uses all the time and Filipino doesn't, or the other way round.
BISAYA = set(
    "nga ug og kaayo unsa unsaon unsay asa dili wala'y naa naay kini kana kadto nako nimo niya "
    "nato ninyo ikaw kaha gyud gyod jud bitaw karon ugma gahapon ganina ngano nganong kinsa kanus "
    "tagpila maayo nindot diha dinhi didto diri kuan bai gani aduna adunay "
    "mao kung unya tabang palihug nahimo buhaton ko'g ko'y akong imong iyang among "
    "atong inyong ilang".split()
)
FILIPINO = set(
    "ng ay po opo ano anong saan bakit paano hindi huwag wag dito diyan doon ito iyan iyon "
    "ako'y namin natin nila ngayon bukas kahapon kailan sino magkano mabuti maganda talaga "
    "naman kasi tapos pwede puwede kailangan mayroon meron rin din muna kumusta kamusta "
    "aking iyong kanyang ating kanilang".split()
)


def words(text: str) -> list[str]:
    return re.findall(r"[a-zñ']+", text.lower())


def is_bisaya(text: str) -> bool:
    said = words(text)
    bisaya = sum(word in BISAYA for word in said)
    return bisaya >= 1 and bisaya > sum(word in FILIPINO for word in said)


def is_philippine(sentence: str) -> bool:
    """Whether a sentence is Filipino or Bisaya, English words mixed in or not."""
    said = words(sentence)
    known = sum(word in MARKERS or word in FILIPINO or word in BISAYA for word in said)
    return known >= 2 or 0 < len(said) <= 2 * known
