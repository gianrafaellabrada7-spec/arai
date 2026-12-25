"""The speech models: what they are, and downloading them once with a check of every byte."""

import hashlib
import logging
import shutil
import tarfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

log = logging.getLogger(__name__)

SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
WAKE = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
PHILIPPINE = "sherpa-onnx-omnilingual-asr-1600-languages-1B-ctc-int8-2025-11-12"
SUPERTONIC = "sherpa-onnx-supertonic-3-tts-int8-2026-05-11"


@dataclass(frozen=True)
class Download:
    url: str
    sha256: str
    size: int
    # What to keep from an archive, or the file itself.
    keep: tuple[str, ...]
    # Put before the names from an archive, where another one uses the same names.
    prefix: str = ""

    @property
    def files(self) -> tuple[str, ...]:
        return tuple(self.prefix + name for name in self.keep)


DOWNLOADS = (
    Download(
        f"{SHERPA}/asr-models/silero_vad.onnx",
        "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6",
        643_854,
        ("silero_vad.onnx",),
    ),
    Download(
        f"{SHERPA}/kws-models/{WAKE}.tar.bz2",
        "f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a",
        17_626_723,
        (
            "encoder-epoch-12-avg-2-chunk-16-left-64.onnx",
            "decoder-epoch-12-avg-2-chunk-16-left-64.onnx",
            "joiner-epoch-12-avg-2-chunk-16-left-64.onnx",
            "tokens.txt",
        ),
    ),
    Download(
        f"{KOKORO}/voices-v1.0.bin",
        "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
        28_214_398,
        ("voices-v1.0.bin",),
    ),
    Download(
        f"{KOKORO}/kokoro-v1.0.onnx",
        "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
        325_532_387,
        ("kokoro-v1.0.onnx",),
    ),
    Download(
        f"{SHERPA}/asr-models/sherpa-onnx-whisper-turbo.tar.bz2",
        "b11acbbcd660b44a8e0df33724feb5aaa709cf65668f2823d59f656312544f22",
        563_790_207,
        ("turbo-encoder.int8.onnx", "turbo-decoder.int8.onnx", "turbo-tokens.txt"),
    ),
    Download(
        f"{SHERPA}/asr-models/{PHILIPPINE}.tar.bz2",
        "27c270dfe9bc1abb35fef62c396b373577ffc55a272cb039d08487c27b0ecfaa",
        786_404_815,
        ("model.int8.onnx", "tokens.txt"),
        "omnilingual-",
    ),
    Download(
        f"{SHERPA}/tts-models/{SUPERTONIC}.tar.bz2",
        "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427",
        128_774_318,
        (
            "duration_predictor.int8.onnx",
            "text_encoder.int8.onnx",
            "vector_estimator.int8.onnx",
            "vocoder.int8.onnx",
            "tts.json",
            "unicode_indexer.bin",
            "voice.bin",
        ),
        "supertonic-",
    ),
)
TOTAL_BYTES = sum(item.size for item in DOWNLOADS)


class Cancelled(Exception):
    pass


class SetupError(Exception):
    """A download problem, explained for the user."""


class ModelStore:
    def __init__(self, folder: Path, downloads: tuple[Download, ...] = DOWNLOADS):
        self.folder = folder
        self.downloads = downloads

    def path(self, name: str) -> Path:
        return self.folder / name

    def _missing(self) -> list[Download]:
        return [
            item
            for item in self.downloads
            if not all(self.path(name).is_file() for name in item.files)
        ]

    def ready(self) -> bool:
        return not self._missing()

    def installed_bytes(self) -> int:
        return sum(item.size for item in self.downloads) - self.missing_bytes()

    def missing_bytes(self) -> int:
        return sum(item.size for item in self._missing())

    def remove(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)

    def install(self, progress: Callable[[int], None], cancel: threading.Event) -> None:
        """Fetch what is missing, picking up where an earlier try stopped. Runs in a thread."""
        self.folder.mkdir(parents=True, exist_ok=True)
        # An archive and what comes out of it are on the drive together for a moment.
        needed = 2 * self.missing_bytes()
        if shutil.disk_usage(self.folder).free < needed:
            raise SetupError(f"Voice needs {needed / 1e9:.1f} GB of free space on this drive.")
        done = 0
        for item in self.downloads:
            if not all(self.path(name).is_file() for name in item.files):
                self._fetch(item, lambda got, before=done: progress(before + got), cancel)
            done += item.size
            progress(done)

    def _fetch(
        self, item: Download, progress: Callable[[int], None], cancel: threading.Event
    ) -> None:
        name = item.url.rsplit("/", 1)[1]
        part = self.path(f"{name}.part")
        try:
            self._download(item, part, progress, cancel)
        except httpx.HTTPError as error:
            log.warning("Downloading %s failed: %s", name, error)
            raise SetupError(
                "The download stopped. Check your internet connection and try again. "
                "It will continue from where it was."
            ) from error
        if _sha256(part) != item.sha256:
            part.unlink()
            raise SetupError("A downloaded file was damaged, so I threw it away. Try again.")
        if name in item.keep:
            part.replace(self.path(name))
            return
        self._unpack(part, item, cancel)
        part.unlink()

    def _download(
        self,
        item: Download,
        part: Path,
        progress: Callable[[int], None],
        cancel: threading.Event,
    ) -> None:
        got = part.stat().st_size if part.exists() else 0
        if got > item.size:
            part.unlink()
            got = 0
        if got == item.size:
            return
        headers = {"Range": f"bytes={got}-"} if got else {}
        timeout = httpx.Timeout(30)
        with httpx.stream(
            "GET", item.url, headers=headers, follow_redirects=True, timeout=timeout
        ) as response:
            response.raise_for_status()
            if got and response.status_code != 206:
                got = 0  # The server sent the whole file again.
            with part.open("ab" if got else "wb") as file:
                for block in response.iter_bytes(1 << 20):
                    if cancel.is_set():
                        raise Cancelled
                    file.write(block)
                    got += len(block)
                    progress(min(got, item.size))

    def _unpack(self, archive: Path, item: Download, cancel: threading.Event) -> None:
        with tarfile.open(archive, "r|bz2") as members:
            for member in members:
                if cancel.is_set():
                    raise Cancelled
                name = member.name.rsplit("/", 1)[-1]
                if not member.isfile() or name not in item.keep or member.name.count("/") != 1:
                    continue
                source = members.extractfile(member)
                assert source is not None
                name = item.prefix + name
                unfinished = self.path(f"{name}.part")
                with unfinished.open("wb") as file:
                    shutil.copyfileobj(source, file, 1 << 20)
                unfinished.replace(self.path(name))


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
