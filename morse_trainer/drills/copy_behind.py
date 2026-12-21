# SPDX-License-Identifier: GPL-3.0-or-later
"""Copy-behind gate: keys count only once the tone is far enough ahead."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class CopyBehindState:
    """How far the sender is ahead of the keys.

    ``started`` is how many characters have begun to sound.
    A key for the next untyped character is accepted only when the sender
    is ``lag`` characters ahead of it (``started > typed + lag``), which
    means character index ``typed + lag`` has already started.

    When the stream has finished, the gate opens so the last ``lag``
    characters can still be copied.
    """

    sent: tuple[str, ...]
    lag: int
    started: int = 0
    typed: tuple[str, ...] = ()
    stream_complete: bool = False

    def __post_init__(self) -> None:
        if self.lag < 1:
            raise ValueError("lag must be at least 1")
        if self.started < 0:
            raise ValueError("started cannot be negative")

    def accepts_input(self) -> bool:
        if len(self.typed) >= len(self.sent):
            return False
        if self.stream_complete:
            return True
        return self.started > len(self.typed) + self.lag

    def mark_started(self, index: int) -> CopyBehindState:
        """Character ``index`` (0-based) has begun to sound."""
        if index < 0:
            return self
        return replace(self, started=max(self.started, index + 1))

    def mark_complete(self) -> CopyBehindState:
        return replace(self, stream_complete=True, started=max(self.started, len(self.sent)))

    def push(self, char: str) -> tuple[CopyBehindState, bool]:
        """Accept ``char`` if the gate is open. Returns the new state and whether it counted."""
        if not self.accepts_input():
            return self, False
        return replace(self, typed=self.typed + (char.upper(),)), True

    @property
    def held(self) -> int:
        """Characters that have started and have not been typed yet."""
        return max(0, self.started - len(self.typed))
