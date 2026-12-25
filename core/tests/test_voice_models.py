"""The real speech models, tried on ARAI's own voices.

They are a 1.9 GB download, so these only run where ARAI_VOICE_MODELS names their folder.
Made-up voices are easier to understand than a person in a real room.
"""

import os
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import pytest

from arai.voice.engines import RATE_IN, RATE_OUT, split_at_quiet
from arai.voice.models import ModelStore
from arai.voice.service import WAKE_WORDS, load_engines

FOLDER = os.environ.get("ARAI_VOICE_MODELS")
needs_models = pytest.mark.skipif(not FOLDER, reason="the speech models aren't here")

VOICES = ["bm_george", "bf_emma", "am_michael", "am_adam", "af_heart", "af_bella"]
NOT_THE_NAME = [
    "I stored the numbers in an array of ten integers.",
    "Hooray, we finally finished the project!",
    "They are already here, let us start the meeting.",
    "Hey everyone, today we will look at solar arrays.",
    "Kumusta ang araw mo? Sige, gawin natin yan bukas.",
]


@pytest.fixture(scope="module")
def engines():
    return load_engines(ModelStore(Path(FOLDER)))


def heard_by_microphone(audio, noise=0.002):
    """24 kHz speech as a microphone would hear it, with quiet around it."""
    smooth = np.hanning(9) / np.hanning(9).sum()
    count = int(len(audio) * RATE_IN / RATE_OUT)
    at = np.arange(count) * RATE_OUT / RATE_IN
    speech = np.interp(at, np.arange(len(audio)), np.convolve(audio, smooth, "same"))
    speech = np.concatenate([np.zeros(8000), speech, np.zeros(16_000)])
    speech += noise * np.random.default_rng(1).standard_normal(len(speech))
    return speech.astype(np.float32)


def pieces(samples):
    return [samples[i : i + 1280] for i in range(0, len(samples) - 1279, 1280)]


@needs_models
def test_wake_word_is_heard_and_other_speech_is_not(engines):
    def wakes(text, voice, waits=(0,)):
        """Whether the name is heard after each wait, because the model reads in steps."""
        sound = heard_by_microphone(engines.speaker.say(text, voice, 1.0))
        results = []
        for wait in waits:
            engines.wake.reset()
            late = np.concatenate([np.zeros(wait, np.float32), sound])
            results.append(any([engines.wake.hear(piece) for piece in pieces(late)]))
        return results

    waits = range(0, 24_000, 2_400)
    heard = {voice: sum(wakes("Hey Array, what time is it?", voice, waits)) for voice in VOICES}
    wrong = [text for text in NOT_THE_NAME for voice in VOICES[:3] if any(wakes(text, voice))]
    assert sum(heard.values()) >= 0.9 * len(VOICES) * len(waits) and not wrong, (heard, wrong)


@needs_models
@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("Open my notes about the traffic light.", ["notes", "traffic light"]),
        ("Sige, gawin natin yan bukas.", ["gawin natin yan bukas"]),
        ("Hey Array, what is a capacitor?", ["what is a capacitor"]),
    ],
)
def test_speech_is_understood(engines, text, words):
    sound = heard_by_microphone(engines.speaker.say(text, "bm_george", 1.0))
    written = engines.transcriber.write_down(sound, "tl", 2.0)
    assert all(word in written.lower() for word in words), written
    if text.startswith("Hey"):
        assert WAKE_WORDS.sub("", written).lower().startswith("what is")


@needs_models
@pytest.mark.parametrize(
    ("text", "heard"),
    [
        ("Hello, I am ARAI, and I am ready.", "hello i am array and i am ready"),
        ("Sige, gagawin ko iyan bukas ng umaga.", "sige gagawin ko iyan bukas ng umaga"),
        ("Unsa ang akong matabang nimo?", "unsa ang akong matabang nimo"),
        ("Nasa 45% na ang baterya.", "nasa forty five percent na ang baterya"),
    ],
)
def test_natural_voice_and_philippine_listener(engines, text, heard):
    # Every try sounds a little different, so this allows for a few wrong letters.
    sound = heard_by_microphone(engines.speaker.say(text, "st_m2", 1.0))
    written = engines.philippine.write_down(sound).lower()
    assert SequenceMatcher(None, written.replace(" ", ""), heard.replace(" ", "")).ratio() > 0.7


@needs_models
def test_noise_is_not_speech(engines):
    noise = (0.02 * np.random.default_rng(2).standard_normal(3 * RATE_IN)).astype(np.float32)
    engines.detector.reset()
    assert not any([engines.detector.hear(piece) for piece in pieces(noise)])
    speech = heard_by_microphone(engines.speaker.say("Is anyone there?", "bm_george", 1.0))
    assert any([engines.detector.hear(piece) for piece in pieces(speech)])


def test_long_speech_is_cut_where_it_is_quiet():
    sound = np.ones(100 * 1000, np.float32)
    sound[30_000:32_000] = 0
    parts = split_at_quiet(sound, 50_000)
    assert 30_000 <= len(parts[0]) <= 32_000 and sum(map(len, parts)) == len(sound)
