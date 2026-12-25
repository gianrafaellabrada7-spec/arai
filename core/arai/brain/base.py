"""What every brain must provide, so one can be swapped for another."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Literal, Protocol

FailureKind = Literal["offline", "signed_out", "limit", "billing", "not_ready", "other"]


@dataclass(frozen=True)
class Turn:
    conversation_id: str
    text: str
    reply_id: str
    # Saved messages before this one, oldest first.
    history: list[dict] = field(default_factory=list)
    memories: list[str] = field(default_factory=list)
    local_time: str = ""
    # The user spoke, and the reply will be read aloud.
    spoken: bool = False
    # What a second speech recognizer made of the same words.
    heard_also: str = ""


class BrainError(Exception):
    """A failure the user should see, in words they can act on."""

    def __init__(self, message: str, kind: FailureKind = "other"):
        super().__init__(message)
        self.kind = kind


class Brain(Protocol):
    def reply(self, turn: Turn) -> AsyncIterator[str]:
        """Yield the answer as it is written. Raises BrainError if it can't finish."""
        ...

    async def prepare(self) -> None:
        """Get ready, so the next reply starts sooner. Sends nothing."""
        ...

    async def stop(self) -> None:
        """End the current reply early."""
        ...

    async def close(self) -> None:
        """Release everything, including anything remembered from earlier turns."""
        ...
