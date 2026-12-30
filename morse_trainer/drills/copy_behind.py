# SPDX-License-Identifier: GPL-3.0-or-later
"""Copy-behind gate: keys count only once the tone is far enough ahead."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class CopyBehindState:
    """How far the sender is ahead of the keys.

    ``started`` is how many characters have begun to sound.
    A key for the next untyped character is committed only when the sender
    is ``lag`` characters ahead of it (``started > typed + lag``), which
    means character index ``typed + lag`` has already started.

    A key for a character that has already started, but whose lag is not
    yet satisfied, is held in ``pending`` and committed in order when the
    gate opens. That keeps a fast typist in sync instead of dropping the
    key. A key for a character that has not started is rejected.

    When the stream has finished, the gate opens so the last ``lag``
    characters can still be copied.
    """

    sent: tuple[str, ...]
    lag: int
    started: int = 0
    typed: tuple[str, ...] = ()
    pending: tuple[tuple[str, float], ...] = ()
    stream_complete: bool = False

    def __post_init__(self) -> None:
        if self.lag < 1:
            raise ValueError("lag must be at least 1")
        if self.started < 0:
            raise ValueError("started cannot be negative")

    def accounted(self) -> int:
        """Characters already typed or waiting in the pending queue."""
        return len(self.typed) + len(self.pending)

    def accepts_input(self) -> bool:
        if len(self.typed) >= len(self.sent):
            return False
        if self.stream_complete:
            return True
        return self.started > len(self.typed) + self.lag

    def can_queue(self) -> bool:
        """True when the next unaccounted character has already started."""
        if self.accounted() >= len(self.sent):
            return False
        if self.stream_complete:
            return True
        return self.started > self.accounted()

    def mark_started(self, index: int) -> CopyBehindState:
        """Character ``index`` (0-based) has begun to sound."""
        if index < 0:
            return self
        return replace(self, started=max(self.started, index + 1))

    def mark_complete(self) -> CopyBehindState:
        return replace(self, stream_complete=True, started=max(self.started, len(self.sent)))

    def push(self, char: str) -> tuple[CopyBehindState, bool]:
        """Commit ``char`` if the lag gate is open. Returns the new state and whether it counted."""
        if not self.accepts_input():
            return self, False
        return replace(self, typed=self.typed + (char.upper(),)), True

    def queue(self, char: str, when: float) -> tuple[CopyBehindState, bool]:
        """Hold ``char`` until the lag gate opens. The character must already have started."""
        if not self.can_queue():
            return self, False
        pending = self.pending + ((char.upper(), when),)
        return replace(self, pending=pending), True

    def drain(self) -> tuple[CopyBehindState, tuple[tuple[str, float], ...]]:
        """Commit pending keys, in order, for as long as the lag gate stays open."""
        committed: list[tuple[str, float]] = []
        state = self
        while state.pending and state.accepts_input():
            char, when = state.pending[0]
            state = replace(state, typed=state.typed + (char,), pending=state.pending[1:])
            committed.append((char, when))
        return state, tuple(committed)

    @property
    def display(self) -> str:
        """Typed characters plus any keys still waiting for the lag gate."""
        held = "".join(char for char, _when in self.pending)
        return "".join(self.typed) + held

    @property
    def held(self) -> int:
        """Characters that have started and have not been typed or queued yet."""
        return max(0, self.started - self.accounted())
