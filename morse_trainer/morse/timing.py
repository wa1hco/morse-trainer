# SPDX-License-Identifier: GPL-3.0-or-later
"""PARIS timing and Farnsworth spacing.

A standard word is PARIS plus the word gap that follows it: 50 units.
At ``W`` words per minute one unit lasts ``1.2 / W`` seconds.

Farnsworth keeps dits, dahs, and the gaps inside a character at the
character speed, and stretches only the 19 gap units of PARIS (four
3-unit character gaps and one 7-unit word gap) so the whole word lasts
``60 / effective_wpm`` seconds. When the two speeds are equal the
Farnsworth unit collapses to a normal unit.
"""

from __future__ import annotations

from dataclasses import dataclass

from morse_trainer.morse.code import normalize_char, pattern_for

# Units inside PARIS that stay at character speed, and units that stretch.
PARIS_ELEMENT_UNITS = 31
PARIS_GAP_UNITS = 19
PARIS_UNITS = PARIS_ELEMENT_UNITS + PARIS_GAP_UNITS  # 50


@dataclass(frozen=True)
class Segment:
    """One sounding element or one silence in a timeline."""

    kind: str  # "dit", "dah", or "gap"
    start: float
    duration: float

    @property
    def end(self) -> float:
        return self.start + self.duration


@dataclass(frozen=True)
class CharSpan:
    """When one character sounds, not including the gap after it."""

    char: str
    index: int
    start: float
    end: float


@dataclass(frozen=True)
class Timeline:
    char_wpm: float
    eff_wpm: float
    dit: float
    farnsworth_unit: float
    char_gap: float
    word_gap: float
    segments: tuple[Segment, ...]
    spans: tuple[CharSpan, ...]
    duration: float


def dit_seconds(char_wpm: float) -> float:
    if char_wpm <= 0:
        raise ValueError("character speed must be positive")
    return 1.2 / float(char_wpm)


def farnsworth_unit(char_wpm: float, eff_wpm: float) -> float:
    """Seconds for one stretched gap unit.

    ``t_fdit = (60 / eff - 31 * t_dit) / 19``. Effective speed is clamped
    so it cannot run faster than the character speed (that would shrink
    gaps below a normal unit, or make them negative).
    """
    if eff_wpm <= 0:
        raise ValueError("effective speed must be positive")
    eff = min(float(eff_wpm), float(char_wpm))
    dit = dit_seconds(char_wpm)
    return (60.0 / eff - PARIS_ELEMENT_UNITS * dit) / PARIS_GAP_UNITS


def describe_speeds(char_wpm: float, eff_wpm: float) -> str:
    """One plain sentence for the speed controls."""
    char_i = int(round(char_wpm))
    eff_i = int(round(min(eff_wpm, char_wpm)))
    if eff_i >= char_i:
        return f"Characters and spacing are both at {char_i} WPM."
    return (
        f"Each character sounds at {char_i} WPM. "
        f"Extra space stretches the pace to {eff_i} WPM."
    )


def _words(text: str) -> list[list[str]]:
    words: list[list[str]] = []
    current: list[str] = []
    for raw in text:
        if raw.isspace():
            if current:
                words.append(current)
                current = []
            continue
        key = normalize_char(raw)
        if key is None:
            continue
        current.append(key)
    if current:
        words.append(current)
    return words


def build_timeline(text: str, char_wpm: float, eff_wpm: float) -> Timeline:
    """Timeline for ``text``. Spaces separate words. Unknown symbols are skipped.

    No trailing word gap is added. PARIS timing checks add ``word_gap``
    themselves, because the standard word includes the space after it.
    """
    dit = dit_seconds(char_wpm)
    unit = farnsworth_unit(char_wpm, eff_wpm)
    eff = min(float(eff_wpm), float(char_wpm))
    char_gap = 3.0 * unit
    word_gap = 7.0 * unit
    dah = 3.0 * dit

    segments: list[Segment] = []
    spans: list[CharSpan] = []
    t = 0.0
    index = 0
    for word_i, word in enumerate(_words(text)):
        if word_i:
            segments.append(Segment("gap", t, word_gap))
            t += word_gap
        for char_i, ch in enumerate(word):
            if char_i:
                segments.append(Segment("gap", t, char_gap))
                t += char_gap
            start = t
            pattern = pattern_for(ch)
            for elem_i, symbol in enumerate(pattern):
                if elem_i:
                    segments.append(Segment("gap", t, dit))
                    t += dit
                duration = dit if symbol == "." else dah
                kind = "dit" if symbol == "." else "dah"
                segments.append(Segment(kind, t, duration))
                t += duration
            spans.append(CharSpan(ch, index, start, t))
            index += 1

    return Timeline(
        char_wpm=float(char_wpm),
        eff_wpm=eff,
        dit=dit,
        farnsworth_unit=unit,
        char_gap=char_gap,
        word_gap=word_gap,
        segments=tuple(segments),
        spans=tuple(spans),
        duration=t,
    )


def paris_seconds(char_wpm: float, eff_wpm: float) -> float:
    """Duration of the standard word PARIS including its trailing word gap."""
    timeline = build_timeline("PARIS", char_wpm, eff_wpm)
    return timeline.duration + timeline.word_gap
