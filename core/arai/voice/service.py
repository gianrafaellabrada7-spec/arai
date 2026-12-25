"""ARAI Voice: decides when to listen, what was said, and what to say.

The dashboard window owns the microphone and the loudspeaker, because the web view removes
ARAI's own voice from what the microphone hears. This service tells it when to open the
microphone, and it never opens it for any other reason than the ones in `mic_wanted`.
"""

import asyncio
import contextlib
import gc
import logging
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np

from .engines import (
    RATE_IN,
    PhilippineTranscriber,
    Recent,
    Samples,
    Speaker,
    SpeechDetector,
    Transcriber,
    WakeWord,
)
from .languages import is_bisaya
from .models import TOTAL_BYTES, Cancelled, ModelStore, SetupError
from .pronounce import SpeechText

if TYPE_CHECKING:
    from ..assistant import Assistant

log = logging.getLogger(__name__)

HOLD_SECONDS = 0.4  # A shorter press means "listen until I stop talking".
END_SILENCE_SECONDS = 0.8
DRAFT_SILENCE_SECONDS = 0.3  # Start writing down what was said while making sure it ended.
NOTHING_SAID_SECONDS = 6
# An ongoing conversation ends by itself after this long without anyone talking.
CONVERSATION_QUIET_SECONDS = 300
SHORTEST_WORD_SECONDS = 0.2
LONGEST_SECONDS = 120
INTERRUPT_SECONDS = 0.35
MIC_START_SECONDS = 8
KEEP_BEFORE_SECONDS = 2.0
AUDIO_PIECE = 24_000  # One second, so stopping takes effect quickly.

WAKE_WORDS = re.compile(
    r"^\W*(?:hey|hi|hay|hei|he|okay|ok)\W+(?:arr?[ae][yi]|arr?ai|a\W?ray|ara|aria)\b\W*"
    r"|^\W*(?:array|arai)[,.!?]+\s*",
    re.IGNORECASE,
)
STOP_WORDS = re.compile(
    r"\W*(?:(?:please|ok|okay|sige)\W+)?"
    r"(?:stop|cancel|never ?mind|be quiet|quiet|shut up|tama na|hinto|tigil)"
    r"(?:\W+(?:it|that|talking|now|please|na|muna|arai|array))*\W*",
    re.IGNORECASE,
)

GOODBYE = re.compile(
    r"\W*(?:(?:ok|okay|sige|alright|thanks|thank you|salamat)\W+)*"
    r"(?:(?:good)?bye(?:\W*bye)?|babay|paalam|that'?s (?:all|it)|that will be all"
    r"|end (?:the |this )?conversation|stop listening|(?:yun|iyon) lang|(?:mao|kana) ra(?: na)?)"
    r"(?:\W+(?:for now|thanks|thank you|salamat|po|muna|arai|array))*\W*",
    re.IGNORECASE,
)


@dataclass
class Engines:
    detector: SpeechDetector
    wake: WakeWord
    transcriber: Transcriber
    philippine: PhilippineTranscriber
    speaker: Speaker


def load_engines(models: ModelStore) -> Engines:
    return Engines(
        SpeechDetector(models),
        WakeWord(models),
        Transcriber(models),
        PhilippineTranscriber(models),
        Speaker(models),
    )


@dataclass(frozen=True)
class Heard:
    text: str
    # The other listener's version, when they differ. It goes to the brain to help it guess.
    other: str = ""

    def without_name(self) -> "Heard":
        return Heard(WAKE_WORDS.sub("", self.text, count=1), WAKE_WORDS.sub("", self.other, 1))


@dataclass
class Recording:
    """One stretch of listening."""

    by_wake_word: bool = False
    held: bool = False
    # Only write down what was said, for the hearing check in Settings.
    check: bool = False
    # Part of an ongoing conversation, where the user may take their time.
    patient: bool = False
    # Started by talking over ARAI.
    interrupting: bool = False
    pressed_at: float = 0.0
    parts: list[Samples] = field(default_factory=list)
    length: int = 0
    speech: int = 0
    silence: int = 0
    # Writing it down early, and how much speech that covers.
    draft: "asyncio.Task[Heard] | None" = None
    draft_speech: int = 0

    def add(self, samples: Samples, speaking: bool) -> None:
        self.parts.append(samples)
        self.length += len(samples)
        if speaking:
            self.speech += len(samples)
            self.silence = 0
        else:
            self.silence += len(samples)

    def forget_beginning(self) -> None:
        """While nothing is said, keep only the last moments."""
        while self.length - len(self.parts[0]) >= KEEP_BEFORE_SECONDS * RATE_IN:
            self.length -= len(self.parts.pop(0))


class Timing:
    """How long each part of answering took, to show where any waiting comes from."""

    def __init__(self) -> None:
        self._last = 0.0
        self.seconds: dict[str, float] = {}

    def start(self) -> None:
        self._last = asyncio.get_running_loop().time()
        self.seconds = {}

    def mark(self, step: str) -> None:
        """The first time a step is reached, note how long it took."""
        if step not in self.seconds:
            now = asyncio.get_running_loop().time()
            self.seconds[step] = round(now - self._last, 2)
            self._last = now


class Voice:
    def __init__(
        self,
        assistant: "Assistant",
        broadcast: Callable[[str, dict], None],
        models: ModelStore,
        load: Callable[[ModelStore], Engines] = load_engines,
    ):
        self.assistant = assistant
        self.broadcast = broadcast
        self.models = models
        self._load = load
        # Set while a window that can record and play sound is connected.
        self.send_audio: Callable[[bytes], None] | None = None
        self.phase = "off"
        self.problem = ""
        self.muted = False
        # In an ongoing conversation, ARAI listens again after every reply.
        self.conversing = False
        self._last_exchange = 0.0
        self.mic_open = False  # What the window says is really happening.
        self.conversation_id: str | None = None
        self._engines: Engines | None = None
        self._engine_lock = asyncio.Lock()
        self._recording: Recording | None = None
        self._recent = Recent(KEEP_BEFORE_SECONDS)
        self._interrupting = 0
        self._speech_id = 0
        self._speech: asyncio.Task | None = None
        self._sentences: asyncio.Queue[str | None] | None = None
        self._played = asyncio.Event()
        self._reply_id: str | None = None
        self._writing: SpeechText | None = None
        self._timing = Timing()
        self._last_timing: dict[str, float] = {}
        self._tasks: set[asyncio.Task] = set()
        self._setup: asyncio.Task | None = None
        self._cancel_setup = threading.Event()
        self._setup_bytes = models.installed_bytes()

    # What the windows see

    @property
    def settings(self) -> Any:
        return self.assistant.settings.current

    @property
    def mic_wanted(self) -> bool:
        """The only reasons for the microphone to be open."""
        if self._engines is None or self.send_audio is None:
            return False
        if self.phase == "listening" or self.conversing:
            return True
        if self.muted:
            return False
        return self.settings.wake_word or (
            self.phase == "speaking" and self.settings.voice_interrupt
        )

    def status(self) -> dict:
        installing = self._setup is not None and not self._setup.done()
        return {
            "installed": self.models.ready(),
            "installing": installing,
            "installed_mb": self._setup_bytes // 1_000_000,
            "total_mb": TOTAL_BYTES // 1_000_000,
            "phase": self.phase,
            "mic_wanted": self.mic_wanted,
            "mic_open": self.mic_open,
            "muted": self.muted,
            "conversing": self.conversing,
            "problem": self.problem,
            "last_timing": self._last_timing,
        }

    def _changed(self) -> None:
        self.broadcast("voice.changed", self.status())

    def _set_phase(self, phase: str) -> None:
        self.phase = phase
        self._changed()

    def _start(self, work: Any) -> asyncio.Task:
        task = asyncio.create_task(work)
        self._tasks.add(task)

        def finished(done: asyncio.Task) -> None:
            self._tasks.discard(done)
            if not done.cancelled() and (error := done.exception()):
                log.error("Voice failed", exc_info=error)
                self.broadcast("notice", {"text": "Voice hit a problem. The log has the details."})
                self._rest()

        task.add_done_callback(finished)
        return task

    def _rest(self) -> None:
        """Back to waiting. This also ends an ongoing conversation."""
        self._recording = None
        self.conversing = False
        self._set_phase("ready" if self._engines else "off")

    def _start_conversation(self) -> None:
        self.conversing = self.settings.keep_talking
        self._last_exchange = asyncio.get_running_loop().time()

    def _next_turn(self) -> None:
        """The user's turn again in an ongoing conversation. Otherwise, back to waiting."""
        if self.conversing and self._engines and self.send_audio:
            self._forget_audio()
            self._listen(Recording(patient=True))
        else:
            self._rest()

    # Getting the models

    def install(self) -> None:
        if self._setup is None or self._setup.done():
            self._cancel_setup = threading.Event()
            self.problem = ""
            self._setup = asyncio.create_task(self._install())
            self._changed()

    async def _install(self) -> None:
        loop = asyncio.get_running_loop()
        shown = -1

        def progress(done: int) -> None:
            nonlocal shown
            if done // 5_000_000 != shown:
                shown = done // 5_000_000
                loop.call_soon_threadsafe(show, done)

        def show(done: int) -> None:
            self._setup_bytes = done
            self._changed()

        try:
            await asyncio.to_thread(self.models.install, progress, self._cancel_setup)
        except Cancelled:
            pass
        except SetupError as error:
            self.problem = str(error)
        except Exception:
            log.exception("Setting up voice failed")
            self.problem = "Voice setup failed. The log has the details."
        self._setup = None
        self._changed()
        if self.settings.voice_enabled and self._engines is None and self.models.ready():
            await self.apply_settings()

    def cancel_install(self) -> None:
        self._cancel_setup.set()

    def remove(self) -> None:
        if self.settings.voice_enabled:
            raise ValueError("Turn voice off first.")
        self._cancel_setup.set()
        self.models.remove()
        self._setup_bytes = 0
        self._changed()

    # On and off

    async def apply_settings(self) -> None:
        """Load or free the engines to match the settings."""
        async with self._engine_lock:
            if self.settings.voice_enabled and self._engines is None:
                if not self.models.ready():
                    size = f"{self.models.missing_bytes() // 1_000_000} MB"
                    self.problem = (
                        f"This version of ARAI hears and speaks better, but needs {size} of new "
                        "voice files. Voice is off until you download them in Settings."
                        if self.models.installed_bytes()
                        else "The voice files are missing. Download them again."
                    )
                    self._changed()
                    return
                self.problem = ""
                self._set_phase("loading")
                try:
                    engines = await asyncio.to_thread(self._load, self.models)
                    await asyncio.to_thread(engines.speaker.prepare, self.settings.voice_name)
                    self._engines = engines
                except Exception:
                    log.exception("Loading the voice engines failed")
                    self.problem = "Voice couldn't start. The log has the details."
                self._rest()
            elif not self.settings.voice_enabled and self._engines is not None:
                self.hush()
                self._engines = None
                self._recent.clear()
                self._rest()
                gc.collect()
            else:
                if self.conversing and not self.settings.keep_talking:
                    if self.phase in ("answering", "speaking"):
                        self.conversing = False  # ARAI may finish its sentence.
                    else:
                        self.quiet()
                elif self.settings.keep_talking and self.phase in ("answering", "speaking"):
                    self.conversing = True  # The user just asked for this aloud.
                if self._engines is not None:
                    voice = self.settings.voice_name
                    await asyncio.to_thread(self._engines.speaker.prepare, voice)
                self._changed()

    def attach(self, send_audio: Callable[[bytes], None]) -> None:
        self.send_audio = send_audio
        self._changed()

    def detach(self) -> None:
        self.send_audio = None
        self.mic_open = False
        self.hush()
        if self._engines:
            self._rest()

    def mute(self, on: bool) -> None:
        if on:
            self.shut_off()
            return
        self.muted = False
        self._changed()

    def mute_after_reply(self) -> None:
        """Close the microphone now, but let ARAI finish what it is saying."""
        self.muted = True
        self.conversing = False
        self._changed()

    def quiet(self) -> None:
        """Drop whatever is being said or heard right now."""
        self.hush()
        if self._engines and (self.phase != "ready" or self.conversing):
            self._rest()

    def shut_off(self) -> None:
        """Stop listening and speaking now, and keep the microphone closed until told otherwise."""
        self.muted = True
        self._forget_audio()
        self.hush()
        if self._engines:
            self._rest()

    def _forget_audio(self) -> None:
        self._recent.clear()
        self._interrupting = 0
        if self._engines:
            self._engines.detector.reset()
            self._engines.wake.reset()

    # Listening

    def press(self, check: bool = False) -> None:
        """The talk button or shortcut went down."""
        if self._engines is None:
            raise ValueError("Turn on voice in Settings first.")
        if self.send_audio is None:
            raise ValueError("Voice needs the dashboard, which isn't running.")
        if self._recording:
            self._finish_listening()
            return
        if check:
            self.conversing = False
        else:
            self._start_conversation()
        self._forget_audio()
        now = asyncio.get_running_loop().time()
        self._listen(Recording(held=True, pressed_at=now, check=check))

    def release(self) -> None:
        recording = self._recording
        if recording is None or not recording.held:
            return
        recording.held = False
        if asyncio.get_running_loop().time() - recording.pressed_at >= HOLD_SECONDS:
            self._finish_listening()

    def _listen(self, recording: Recording) -> None:
        self.hush()
        self._recording = recording
        self._set_phase("listening")
        if not recording.check:
            self._start(self.assistant.prepare_brain())
        self._start(self._check_microphone(recording))

    async def _check_microphone(self, recording: Recording) -> None:
        await asyncio.sleep(MIC_START_SECONDS)
        if self._recording is recording and not recording.length:
            self.mic_failed("No sound is coming from the microphone.")

    def mic_changed(self, is_open: bool) -> None:
        self.mic_open = is_open
        self._changed()

    def mic_failed(self, problem: str) -> None:
        self.broadcast("notice", {"text": problem})
        if self._recording:
            self._rest()

    def feed(self, pcm: bytes) -> None:
        """A moment of sound from the microphone."""
        if self._engines is None or not self.mic_wanted:
            return
        samples = np.frombuffer(pcm, "<i2").astype(np.float32) / 32768
        speaking = self._engines.detector.hear(samples)
        if self._recording:
            self._record(self._recording, samples, speaking)
            return
        self._recent.add(samples)
        if self.phase == "transcribing":
            return
        if self.settings.wake_word and self._engines.wake.hear(samples):
            self._interrupting = 0
            self._start_conversation()
            self._listen_with_recent(by_wake_word=True)
        elif self.phase == "speaking" and self.settings.voice_interrupt:
            self._interrupting = self._interrupting + len(samples) if speaking else 0
            if self._interrupting >= INTERRUPT_SECONDS * RATE_IN:
                self._interrupting = 0
                self._listen_with_recent(by_wake_word=False)

    def _listen_with_recent(self, by_wake_word: bool) -> None:
        recording = Recording(by_wake_word=by_wake_word, interrupting=not by_wake_word)
        for part in self._recent.take():
            recording.add(part, False)
        recording.speech = int(INTERRUPT_SECONDS * RATE_IN)
        recording.silence = 0
        self._listen(recording)

    def _record(self, recording: Recording, samples: Samples, speaking: bool) -> None:
        recording.add(samples, speaking)
        if recording.length >= LONGEST_SECONDS * RATE_IN:
            self._finish_listening()
        elif recording.held:
            return
        elif recording.speech and recording.silence >= END_SILENCE_SECONDS * RATE_IN:
            self._finish_listening()
        elif recording.speech and recording.silence >= DRAFT_SILENCE_SECONDS * RATE_IN:
            self._start_draft(recording)
        elif recording.patient and not recording.speech:
            recording.forget_beginning()
            quiet = asyncio.get_running_loop().time() - self._last_exchange
            if quiet >= CONVERSATION_QUIET_SECONDS:
                self._rest()
                self.broadcast("notice", {"text": "The conversation ended, because it was quiet."})
        elif not recording.speech and recording.length >= NOTHING_SAID_SECONDS * RATE_IN:
            self._rest()

    def _finish_listening(self) -> None:
        recording, self._recording = self._recording, None
        if recording is None or not recording.speech:
            self._rest()
            return
        if recording.patient and recording.speech < SHORTEST_WORD_SECONDS * RATE_IN:
            self._next_turn()
            return
        self._timing.start()
        self._set_phase("transcribing")
        self._start(self._understand(recording))

    async def _write_down(self, recording: Recording) -> Heard:
        if self._engines is None:
            return Heard("")
        sound = np.concatenate(recording.parts)
        language = self.settings.voice_language
        main = asyncio.to_thread(
            self._engines.transcriber.write_down, sound, language, recording.speech / RATE_IN
        )
        if language == "en":
            return Heard(await main)
        text, other = await asyncio.gather(
            main, asyncio.to_thread(self._engines.philippine.write_down, sound)
        )
        if not text:
            return Heard("")  # Only noise, which the other listener would make words of.
        return Heard(other, text) if is_bisaya(other) else Heard(text, other)

    def _start_draft(self, recording: Recording) -> None:
        """Usually the user has finished, and then the text is ready the moment that is sure."""
        if recording.draft is None or (
            recording.draft.done() and recording.draft_speech != recording.speech
        ):
            recording.draft_speech = recording.speech
            recording.draft = self._start(self._write_down(recording))

    async def _understand(self, recording: Recording) -> None:
        if recording.draft and recording.draft_speech == recording.speech:
            heard = await recording.draft
        else:
            heard = await self._write_down(recording)
        self._timing.mark("understand")
        if self.phase != "transcribing" or self._recording:
            return  # Stopped, or listening again, in the meantime.
        if recording.check:
            self._rest()
            self.broadcast("voice.written", {"text": heard.text})
            return
        if recording.by_wake_word:
            heard = heard.without_name()
            if not heard.text:
                # Only the name so far. What was said since then is in `_recent`.
                following = Recording(patient=self.conversing)
                for part in self._recent.take():
                    following.add(part, False)
                self._listen(following)
                return
        elif self.conversing and heard.without_name().text:
            heard = heard.without_name()

        def said(words: re.Pattern[str]) -> bool:
            return bool(words.fullmatch(heard.text) or words.fullmatch(heard.other))

        if not heard.text:
            self._next_turn()
        elif said(STOP_WORDS):
            if recording.interrupting:
                self._next_turn()  # Only this reply should stop.
            else:
                self._rest()
            await self.assistant.stop()
        elif self.conversing and said(GOODBYE):
            self._rest()
            await self.assistant.stop()
            self._say_only("Talk to you later.")
        else:
            await self._ask(heard)

    async def _ask(self, heard: Heard) -> None:
        self._last_exchange = asyncio.get_running_loop().time()
        await self.assistant.stop()
        chat = self.conversation_id
        if chat is not None and not self.assistant.history.exists(chat):
            chat = None
        self._begin_speech()
        self._writing = SpeechText()
        self._set_phase("answering")
        sent = self.assistant.send(heard.text, chat, spoken=True, heard_also=heard.other)
        self._reply_id = sent["reply_id"]
        self.conversation_id = sent["conversation_id"]
        self.broadcast("voice.heard", {"conversation_id": self.conversation_id, "text": heard.text})

    # Speaking

    def on_event(self, event: str, data: dict) -> None:
        """Follow the reply to a spoken question."""
        if self._writing is None or self._sentences is None:
            return
        if event == "message.delta" and data["id"] == self._reply_id:
            self._timing.mark("think")
            self._say(self._writing.add(data["text"]))
        elif event == "approval.requested":
            title = data["title"][:1].lower() + data["title"][1:]
            self._say([*self._writing.finish(), f"I need your approval to {title}."])
        elif event == "message.added" and data["id"] == self._reply_id:
            rest = self._writing.finish()
            if data["status"] == "failed":
                rest = [data["text"].rsplit("\n\n", 1)[-1]]
            self._writing = None
            self._reply_id = None
            if data["status"] != "stopped":
                self._say(rest)
            self._sentences.put_nowait(None)

    def _say(self, sentences: list[str]) -> None:
        for sentence in sentences:
            if self._sentences is not None:
                self._sentences.put_nowait(sentence)

    def preview(self) -> None:
        if self._engines is None:
            raise ValueError("Turn on voice first.")
        if self.phase != "ready":
            raise ValueError("ARAI is busy with something else.")
        self._say_only("Hello, I'm ARAI. Kumusta?")

    def _say_only(self, sentence: str) -> None:
        self._begin_speech()
        if self._sentences:
            self._sentences.put_nowait(sentence)
            self._sentences.put_nowait(None)

    def _begin_speech(self) -> None:
        self.hush()
        self._speech_id += 1
        self._played.clear()
        self._sentences = asyncio.Queue()
        self._speech = self._start(self._speak(self._speech_id, self._sentences))

    async def _speak(self, speech_id: int, sentences: asyncio.Queue[str | None]) -> None:
        seconds = 0.0
        while (sentence := await sentences.get()) is not None:
            engines = self._engines
            if engines is None:
                return
            audio = await asyncio.to_thread(
                engines.speaker.say, sentence, self.settings.voice_name, self.settings.voice_speed
            )
            if speech_id != self._speech_id or self.send_audio is None:
                return
            if self.phase != "speaking" and len(audio):
                self._forget_audio()
                self._timing.mark("speak")
                if "think" in self._timing.seconds:
                    self._last_timing = self._timing.seconds
                    log.info("Spoken answer took %s", self._last_timing)
                self._set_phase("speaking")
            seconds += len(audio) / AUDIO_PIECE
            pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
            for start in range(0, len(pcm), AUDIO_PIECE):
                piece = pcm[start : start + AUDIO_PIECE]
                self.send_audio(speech_id.to_bytes(4, "little") + piece.tobytes())
        self.broadcast("voice.speech_end", {"id": speech_id})
        if seconds:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._played.wait(), seconds + 10)
        self._sentences = None
        self._speech = None
        self._last_exchange = asyncio.get_running_loop().time()
        if self.phase in ("speaking", "answering", "ready"):
            self._next_turn()

    def played(self, speech_id: int) -> None:
        if speech_id == self._speech_id:
            self._played.set()

    def hush(self) -> None:
        """Stop talking at once. The written reply carries on."""
        speech, self._speech = self._speech, None
        self._writing = None
        self._reply_id = None
        self._sentences = None
        if speech is None:
            return
        self._speech_id += 1
        speech.cancel()
        self.broadcast("voice.hush", {})
        if self.phase in ("speaking", "answering"):
            self._set_phase("ready")

    async def close(self) -> None:
        self._cancel_setup.set()
        self.hush()
        for task in list(self._tasks):
            task.cancel()
        if self._setup is not None:
            await asyncio.wait({self._setup}, timeout=5)
        self._engines = None
