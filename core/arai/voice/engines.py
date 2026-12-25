"""The four speech engines, all running on this PC's processor.

Each one sits behind a small class, so it can be replaced without touching the rest.
Audio is mono float32: 16 kHz coming in, 24 kHz going out.
"""

import os
import re
import threading
from collections import deque

import numpy as np
import sherpa_onnx
from numpy.typing import NDArray

from .languages import is_philippine
from .models import ModelStore
from .numbers import in_words
from .pronounce import pronounce

Samples = NDArray[np.float32]

RATE_IN = 16_000
RATE_OUT = 24_000
THREADS = max(2, min(6, (os.cpu_count() or 4) // 2))


class SpeechDetector:
    """Tells speech from silence and background noise (Silero VAD)."""

    WINDOW = 512

    def __init__(self, models: ModelStore):
        config = sherpa_onnx.VadModelConfig()
        config.silero_vad.model = os.fspath(models.path("silero_vad.onnx"))
        config.silero_vad.threshold = 0.5
        config.silero_vad.min_speech_duration = 0.2
        config.silero_vad.min_silence_duration = 0.25
        config.silero_vad.max_speech_duration = 60
        config.sample_rate = RATE_IN
        self._vad = sherpa_onnx.VoiceActivityDetector(config, buffer_size_in_seconds=90)
        self._rest = np.zeros(0, np.float32)

    def hear(self, samples: Samples) -> bool:
        """Whether someone is speaking now."""
        samples = np.concatenate([self._rest, samples])
        whole = len(samples) - len(samples) % self.WINDOW
        for start in range(0, whole, self.WINDOW):
            self._vad.accept_waveform(samples[start : start + self.WINDOW])
        self._rest = samples[whole:]
        while not self._vad.empty():
            self._vad.pop()
        return self._vad.is_speech_detected()

    def reset(self) -> None:
        self._vad.reset()
        self._rest = np.zeros(0, np.float32)


class WakeWord:
    """Listens for "Hey ARAI", which sounds like "hey array"."""

    # Raising the score, or lowering the threshold, hears it more easily but more often wrongly.
    # Measured on made-up voices in tests/test_voice_models.py.
    KEYWORD = "▁HE Y ▁A R RA Y :2.0 #0.1 @ARAI"
    # The model reads sound in steps of 320 ms and can miss the name when a step cuts it badly.
    # Four listeners, each a quarter step later than the last, catch most of what one misses.
    HEAD_STARTS = (0, 1280, 2560, 3840)

    def __init__(self, models: ModelStore):
        def model(part: str) -> str:
            return os.fspath(models.path(f"{part}-epoch-12-avg-2-chunk-16-left-64.onnx"))

        keywords = models.path("keywords.txt")
        keywords.write_text(self.KEYWORD + "\n", encoding="utf-8")
        self._spotter = sherpa_onnx.KeywordSpotter(
            tokens=os.fspath(models.path("tokens.txt")),
            encoder=model("encoder"),
            decoder=model("decoder"),
            joiner=model("joiner"),
            keywords_file=os.fspath(keywords),
            num_threads=1,
        )
        self.reset()

    def hear(self, samples: Samples) -> bool:
        for stream in self._streams:
            stream.accept_waveform(RATE_IN, samples)
            while self._spotter.is_ready(stream):
                self._spotter.decode_stream(stream)
                if self._spotter.get_result(stream):
                    self.reset()
                    return True
        return False

    def reset(self) -> None:
        self._streams = [self._spotter.create_stream() for _ in self.HEAD_STARTS]
        for stream, start in zip(self._streams, self.HEAD_STARTS, strict=True):
            stream.accept_waveform(RATE_IN, np.zeros(start, np.float32))


class Transcriber:
    """Speech to text (Whisper large-v3-turbo)."""

    # What Whisper writes for a cough or a hum, learned from video subtitles.
    INVENTED = re.compile(
        r"\W*(?:you|so|bye|thank you|thanks for watching|please subscribe|"
        r"subtitles by .*|\[.*\]|\(.*\))?\W*",
        re.IGNORECASE,
    )
    SHORT_SECONDS = 0.7

    def __init__(self, models: ModelStore):
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=os.fspath(models.path("turbo-encoder.int8.onnx")),
            decoder=os.fspath(models.path("turbo-decoder.int8.onnx")),
            tokens=os.fspath(models.path("turbo-tokens.txt")),
            language="tl",
            num_threads=THREADS,
        )

    # Whisper works on up to 30 seconds at a time.
    PART_SAMPLES = 28 * RATE_IN

    def write_down(self, samples: Samples, language: str, speech_seconds: float) -> str:
        """`language` is "tl" (Filipino, English or a mix) or "en".

        Letting Whisper guess goes badly: it takes Taglish for English and translates it. Told
        "tl", it writes Filipino properly and still leaves plain English as it is.
        """
        texts = []
        for part in split_at_quiet(samples, self.PART_SAMPLES):
            stream = self._recognizer.create_stream()
            stream.set_option("language", language)
            stream.accept_waveform(RATE_IN, part)
            self._recognizer.decode_stream(stream)
            texts.append(stream.result.text.strip())
        text = " ".join(text for text in texts if text)
        if speech_seconds < self.SHORT_SECONDS and self.INVENTED.fullmatch(text):
            return ""
        return text


class PhilippineTranscriber:
    """Speech to text for Filipino and Bisaya (Meta's Omnilingual ASR).

    Whisper knows no Bisaya. This model does, but it writes no capitals, punctuation or
    numbers, and spells English words the way they sound. So ARAI listens with both.
    """

    PART_SAMPLES = 28 * RATE_IN

    def __init__(self, models: ModelStore):
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_omnilingual_asr_ctc(
            model=os.fspath(models.path("omnilingual-model.int8.onnx")),
            tokens=os.fspath(models.path("omnilingual-tokens.txt")),
            num_threads=THREADS,
        )

    def write_down(self, samples: Samples) -> str:
        texts = []
        for part in split_at_quiet(samples, self.PART_SAMPLES):
            stream = self._recognizer.create_stream()
            stream.accept_waveform(RATE_IN, part)
            self._recognizer.decode_stream(stream)
            texts.append(stream.result.text.strip())
        return " ".join(text for text in texts if text)


def split_at_quiet(samples: Samples, longest: int) -> list[Samples]:
    """Cut long audio at its quietest moments, so no word is cut in half."""
    parts = []
    step = RATE_IN // 20
    while len(samples) > longest:
        window = samples[longest // 2 : longest]
        steps = window[: len(window) // step * step].reshape(-1, step)
        cut = longest // 2 + int(np.argmin((steps**2).mean(axis=1))) * step + step // 2
        parts.append(samples[:cut])
        samples = samples[cut:]
    return [*parts, samples]


class Kokoro:
    """Kokoro 82M: British and American voices."""

    def __init__(self, models: ModelStore):
        import onnxruntime
        from kokoro_onnx import Kokoro as Model

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = THREADS
        session = onnxruntime.InferenceSession(
            os.fspath(models.path("kokoro-v1.0.onnx")), options, ["CPUExecutionProvider"]
        )
        self._model = Model.from_session(session, os.fspath(models.path("voices-v1.0.bin")))

    def say(self, sentence: str, voice: str, speed: float) -> Samples:
        accent = "en-gb" if voice.startswith("b") else "en-us"
        phonemize = self._model.tokenizer.phonemize
        sounds = pronounce(sentence, lambda text: phonemize(text, accent))
        if not sounds.strip():
            return np.zeros(0, np.float32)
        audio, _ = self._model.create(sounds, voice, speed, accent, is_phonemes=True)
        return np.asarray(audio, np.float32)


class Supertonic:
    """Supertonic 3: more natural voices."""

    VOICES = ("f1", "f2", "f3", "f4", "f5", "m1", "m2", "m3", "m4", "m5")
    STEPS = 8

    def __init__(self, models: ModelStore):
        def file(name: str) -> str:
            return os.fspath(models.path(f"supertonic-{name}"))

        model = sherpa_onnx.OfflineTtsSupertonicModelConfig(
            duration_predictor=file("duration_predictor.int8.onnx"),
            text_encoder=file("text_encoder.int8.onnx"),
            vector_estimator=file("vector_estimator.int8.onnx"),
            vocoder=file("vocoder.int8.onnx"),
            tts_json=file("tts.json"),
            unicode_indexer=file("unicode_indexer.bin"),
            voice_style=file("voice.bin"),
        )
        self._model = sherpa_onnx.OfflineTts(
            sherpa_onnx.OfflineTtsConfig(
                model=sherpa_onnx.OfflineTtsModelConfig(supertonic=model, num_threads=THREADS)
            )
        )

    def say(self, sentence: str, voice: str, speed: float) -> Samples:
        how = sherpa_onnx.GenerationConfig()
        how.sid = self.VOICES.index(voice.removeprefix("st_"))
        how.speed = speed
        how.num_steps = self.STEPS
        if is_philippine(sentence):
            # It has no Filipino or Bisaya. Of what it has, a sister language that is spelled the
            # same way, Indonesian, comes out clearest. Only numbers need help.
            how.extra = {"lang": "id"}
            sentence = in_words(sentence)
        else:
            how.extra = {"lang": "en"}
        audio = self._model.generate(sentence, how)
        return resample(np.asarray(audio.samples, np.float32), audio.sample_rate, RATE_OUT)


def resample(samples: Samples, rate: int, wanted: int) -> Samples:
    """Convert a whole sentence to a lower sample rate."""
    length = len(samples) * wanted // rate
    if not length:
        return np.zeros(0, np.float32)
    spectrum = np.fft.rfft(samples)[: length // 2 + 1]
    return (np.fft.irfft(spectrum, length) * (length / len(samples))).astype(np.float32)


class Speaker:
    """ARAI's voice. Only the model that the chosen voice needs is in memory."""

    def __init__(self, models: ModelStore):
        self._models = models
        self._loading = threading.Lock()
        self._voice: Kokoro | Supertonic | None = None

    def prepare(self, voice: str) -> Kokoro | Supertonic:
        kind = Supertonic if voice.startswith("st_") else Kokoro
        with self._loading:
            if not isinstance(self._voice, kind):
                self._voice = None
                self._voice = kind(self._models)
            return self._voice

    def say(self, sentence: str, voice: str, speed: float) -> Samples:
        return self.prepare(voice).say(re.sub(r"\bARAI\b", "Array", sentence), voice, speed)


class Recent:
    """The last moments of audio, so the start of a sentence isn't lost."""

    def __init__(self, seconds: float):
        self._limit = int(seconds * RATE_IN)
        self._parts: deque[Samples] = deque()
        self._length = 0

    def add(self, samples: Samples) -> None:
        self._parts.append(samples)
        self._length += len(samples)
        while self._length - len(self._parts[0]) >= self._limit:
            self._length -= len(self._parts.popleft())

    def take(self) -> list[Samples]:
        parts = list(self._parts)
        self.clear()
        return parts

    def clear(self) -> None:
        self._parts.clear()
        self._length = 0
