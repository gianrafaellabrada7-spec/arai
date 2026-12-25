"""How voice behaves, with stand-ins for the speech models."""

import asyncio

import numpy as np
import pytest

from arai.brain.prompt import context_block
from arai.voice import service
from arai.voice.service import STOP_WORDS, WAKE_WORDS, Engines

from .helpers import FakeBrain, until

CHUNK = 1280  # 80 ms
QUIET, SPEECH, WAKE = 0, 1000, 2000


def sound(level: int, seconds: float) -> list[bytes]:
    return [np.full(CHUNK, level, "<i2").tobytes()] * round(seconds * 16_000 / CHUNK)


class Detector:
    def hear(self, samples):
        return samples[0] > 0.01

    def reset(self):
        pass


class Wake(Detector):
    def hear(self, samples):
        return samples[0] > 0.05


class Transcriber:
    def __init__(self):
        self.texts = []
        self.heard = []

    def write_down(self, samples, language, speech_seconds):
        self.heard.append((len(samples) / 16_000, language, speech_seconds))
        return self.texts.pop(0)


class Philippine:
    text = ""

    def write_down(self, samples):
        return self.text


class Speaker:
    def prepare(self, voice):
        pass

    def __init__(self):
        self.said = []

    def say(self, sentence, voice, speed):
        self.said.append(sentence)
        return np.full(2400, 0.5, np.float32)


@pytest.fixture
async def talk(assistant, events, monkeypatch):
    voice = assistant.voice
    engines = Engines(Detector(), Wake(), Transcriber(), Philippine(), Speaker())
    voice._load = lambda models: engines
    monkeypatch.setattr(voice.models, "ready", lambda: True)
    voice.audio = []
    voice.attach(voice.audio.append)
    assistant.brain = FakeBrain("Hi there. ", "How are you?")
    monkeypatch.setattr(assistant, "make_brain", lambda name: assistant.brain)
    await assistant.update_settings({"voice_enabled": True})
    voice.engines = engines
    return voice


def feed(voice, *sounds):
    for pieces in sounds:
        for piece in pieces:
            voice.feed(piece)


async def test_microphone_stays_closed_unless_needed(assistant, talk):
    assert talk.phase == "ready" and not talk.mic_wanted
    talk.press()
    assert talk.mic_wanted
    talk.quiet()
    assert not talk.mic_wanted
    await assistant.update_settings({"wake_word": True})
    assert talk.mic_wanted
    await assistant.stop_everything()
    assert not talk.mic_wanted
    talk.mute(False)
    assert talk.mic_wanted
    await assistant.update_settings({"voice_enabled": False})
    assert talk.phase == "off" and not talk.mic_wanted


async def test_tap_listens_until_silence_then_speaks_the_reply(assistant, talk, events):
    talk.engines.transcriber.texts = ["what time is it"]
    talk.press()
    talk.release()
    feed(talk, sound(QUIET, 1), sound(SPEECH, 1), sound(QUIET, 0.9))
    await until(lambda: talk.phase == "speaking")
    await until(lambda: events.named("voice.speech_end"))
    assert talk.engines.speaker.said == ["Hi there.", "How are you?"]
    assert assistant.brain.turns[0].spoken and assistant.brain.turns[0].text == "what time is it"
    number = events.named("voice.speech_end")[0]["id"]
    assert talk.audio[0][:4] == number.to_bytes(4, "little")
    talk.played(number)
    await until(lambda: talk.phase == "ready")


async def test_the_text_is_written_down_while_waiting_for_silence(talk):
    talk.engines.transcriber.texts = ["first", "first and second"]
    talk.press()
    talk.release()
    feed(talk, sound(SPEECH, 1), sound(QUIET, 0.4))
    await until(lambda: len(talk.engines.transcriber.heard) == 1)
    assert talk.phase == "listening"
    # More speech makes the early text useless.
    feed(talk, sound(SPEECH, 1), sound(QUIET, 0.9))
    await until(lambda: talk.phase == "speaking")
    assert len(talk.engines.transcriber.heard) == 2
    assert talk.assistant.brain.turns[0].text == "first and second"
    assert set(talk.status()["last_timing"]) == {"understand", "think", "speak"}


async def test_the_early_text_is_used_when_nothing_more_is_said(talk):
    talk.engines.transcriber.texts = ["what time is it"]
    talk.press()
    talk.release()
    feed(talk, sound(SPEECH, 1), sound(QUIET, 0.4))
    await until(lambda: len(talk.engines.transcriber.heard) == 1)
    feed(talk, sound(QUIET, 0.5))
    await until(lambda: talk.phase == "speaking")
    assert talk.assistant.brain.turns[0].text == "what time is it"


@pytest.mark.parametrize(
    ("whisper", "philippine", "shown", "other"),
    [
        ("Kamu shtaga?", "kamusta ka", "Kamu shtaga?", "kamusta ka"),
        (
            "Hey Array, unsa oras na?",
            "hey array unsa nang orasa",
            "unsa nang orasa",
            "unsa oras na?",
        ),
        ("Open the file.", "open da fayl", "Open the file.", "open da fayl"),
    ],
)
async def test_both_listeners_reach_the_brain(assistant, talk, whisper, philippine, shown, other):
    await assistant.update_settings({"wake_word": True})
    talk.engines.transcriber.texts = [whisper]
    talk.engines.philippine.text = philippine
    feed(talk, sound(WAKE, 0.1), sound(SPEECH, 1), sound(QUIET, 0.9))
    await until(lambda: assistant.brain.turns)
    turn = assistant.brain.turns[0]
    assert (turn.text, turn.heard_also) == (shown, other)
    assert other in context_block(turn)


async def test_only_english_uses_one_listener(assistant, talk):
    await assistant.update_settings({"voice_language": "en"})
    talk.engines.transcriber.texts = ["hello"]
    talk.engines.philippine.text = "helow"
    talk.press()
    feed(talk, sound(SPEECH, 1))
    talk.press()
    await until(lambda: assistant.brain.turns)
    assert assistant.brain.turns[0].heard_also == ""


async def test_holding_ignores_pauses_until_release(talk, monkeypatch):
    monkeypatch.setattr(service, "HOLD_SECONDS", 0)
    talk.engines.transcriber.texts = [""]
    talk.press()
    feed(talk, sound(SPEECH, 1), sound(QUIET, 3), sound(SPEECH, 1))
    assert talk.phase == "listening"
    talk.release()
    await until(lambda: talk.phase == "ready")
    assert talk.engines.transcriber.heard[0][0] == pytest.approx(5, abs=0.2)


async def test_silence_and_a_missing_microphone_give_up(talk, events, monkeypatch):
    talk.press()
    talk.release()
    feed(talk, sound(QUIET, 6.1))
    assert talk.phase == "ready"
    monkeypatch.setattr(service, "MIC_START_SECONDS", 0)
    talk.press()
    await until(lambda: talk.phase == "ready")
    assert "microphone" in events.named("notice")[0]["text"]


async def test_wake_word_with_and_without_a_question(assistant, talk):
    await assistant.update_settings({"wake_word": True})
    talk.engines.transcriber.texts = ["Hey Array, open my notes", "Hey, Arai.", "what is a diode"]
    feed(talk, sound(QUIET, 1), sound(SPEECH, 0.5), sound(WAKE, 0.08), sound(SPEECH, 1))
    assert talk.phase == "listening"
    feed(talk, sound(QUIET, 0.9))
    await until(lambda: assistant.brain.turns)
    assert assistant.brain.turns[0].text == "open my notes"
    talk.hush()
    await until(lambda: not assistant.busy)

    feed(talk, sound(WAKE, 0.08), sound(QUIET, 0.9))
    await until(lambda: talk.phase == "listening")
    feed(talk, sound(SPEECH, 1), sound(QUIET, 0.9))
    await until(lambda: len(assistant.brain.turns) == 2)
    assert assistant.brain.turns[1].text == "what is a diode"
    assert assistant.brain.turns[1].conversation_id == assistant.brain.turns[0].conversation_id


async def test_speaking_over_arai_stops_it(assistant, talk, events):
    talk.engines.transcriber.texts = ["tell me", "stop"]
    talk.press()
    talk.release()
    feed(talk, sound(SPEECH, 1), sound(QUIET, 0.9))
    await until(lambda: talk.phase == "speaking")
    feed(talk, sound(SPEECH, 0.2), sound(QUIET, 0.1))
    assert talk.phase == "speaking", "a short noise must not interrupt"
    feed(talk, sound(SPEECH, 0.5))
    assert talk.phase == "listening" and events.named("voice.hush")
    feed(talk, sound(QUIET, 0.9))
    await until(lambda: talk.phase == "ready")
    assert len(assistant.brain.turns) == 1, "'stop' is an order, not a question"


async def test_stop_everything_while_listening_sends_nothing(assistant, talk):
    talk.press()
    feed(talk, sound(SPEECH, 1))
    await assistant.stop_everything()
    feed(talk, sound(SPEECH, 1), sound(QUIET, 2))
    assert talk.phase == "ready" and not talk.engines.transcriber.heard


async def test_hearing_check_writes_without_asking(assistant, talk, events):
    talk.engines.transcriber.texts = ["stop"]
    talk.press(check=True)
    talk.release()
    feed(talk, sound(SPEECH, 1), sound(QUIET, 0.9))
    await until(lambda: events.named("voice.written"))
    assert events.named("voice.written") == [{"text": "stop"}]
    assert not assistant.history.all() and not hasattr(assistant.brain, "prepared")


async def test_closing_the_window_stops_listening(talk):
    talk.press()
    talk.detach()
    assert talk.phase == "ready" and not talk.mic_wanted
    with pytest.raises(ValueError, match="dashboard"):
        talk.press()


async def test_approval_is_announced_but_never_answered_by_voice(assistant, talk):
    talk.engines.transcriber.texts = ["make a folder"]
    gate = assistant.gate

    async def ask_first(turn):
        from arai.permissions.gate import Action, Level

        yield "Sure."
        await gate.check(Action("x", Level.CHANGES, "Create a folder", "C:\\x"))
        yield " Done."

    assistant.brain.reply = ask_first
    talk.press()
    talk.release()
    feed(talk, sound(SPEECH, 1), sound(QUIET, 0.9))
    await until(lambda: len(talk.engines.speaker.said) == 2)
    assert talk.engines.speaker.said[1] == "I need your approval to create a folder."
    assert gate.pending()
    gate.answer(gate.pending()[0]["id"], "denied")
    await until(lambda: "Done." in talk.engines.speaker.said)
    await asyncio.sleep(0)


@pytest.mark.parametrize(
    ("text", "is_stop"),
    [
        ("Stop.", True),
        ("Please stop talking now.", True),
        ("Tama na.", True),
        ("Okay, stop it", True),
        ("Stop the timer", False),
        ("How do I stop a motor?", False),
        ("Cancel culture", False),
    ],
)
def test_orders_to_stop(text, is_stop):
    assert bool(STOP_WORDS.fullmatch(text)) == is_stop


@pytest.mark.parametrize(
    ("heard", "rest"),
    [
        ("Hey Array, what time is it?", "what time is it?"),
        ("Hey, Arai. Kumusta?", "Kumusta?"),
        ("Hey ARAI!", ""),
        ("Hey, a ray, open it", "open it"),
        ("Arrange my files", "Arrange my files"),
        ("Hey, are they here?", "Hey, are they here?"),
        ("Araw ng Kalayaan", "Araw ng Kalayaan"),
    ],
)
def test_name_is_removed_from_the_question(heard, rest):
    assert WAKE_WORDS.sub("", heard, count=1) == rest
