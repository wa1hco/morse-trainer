# SPDX-License-Identifier: GPL-3.0-or-later
"""PARIS timing and Farnsworth spacing."""

from __future__ import annotations

import pytest

from morse_trainer.morse.code import pattern_for
from morse_trainer.morse.timing import (
    PARIS_UNITS,
    build_timeline,
    describe_speeds,
    dit_seconds,
    farnsworth_unit,
    paris_seconds,
)


def test_dit_length_matches_paris_standard():
    assert dit_seconds(20) == pytest.approx(0.06)
    assert dit_seconds(12) == pytest.approx(0.1)
    assert PARIS_UNITS == 50


def test_paris_at_equal_speeds_is_one_word():
    # 20 WPM is one standard word every 3 seconds, including the word gap.
    assert paris_seconds(20, 20) == pytest.approx(3.0)
    assert paris_seconds(10, 10) == pytest.approx(6.0)


def test_farnsworth_stretches_only_the_gaps():
    # 20 WPM characters at 10 WPM overall: PARIS lasts 6 seconds.
    assert paris_seconds(20, 10) == pytest.approx(6.0)
    timeline = build_timeline("PARIS", 20, 10)
    assert timeline.dit == pytest.approx(0.06)
    # Character bodies stay at the fast speed: 31 units.
    body = sum(span.end - span.start for span in timeline.spans)
    assert body == pytest.approx(31 * 0.06)
    assert timeline.char_gap == pytest.approx(3 * farnsworth_unit(20, 10))
    assert timeline.word_gap == pytest.approx(7 * farnsworth_unit(20, 10))


def test_farnsworth_unit_matches_dit_when_speeds_match():
    assert farnsworth_unit(18, 18) == pytest.approx(dit_seconds(18))
    assert farnsworth_unit(25, 25) == pytest.approx(dit_seconds(25))


def test_effective_speed_cannot_outrun_character_speed():
    clamped = build_timeline("K", 20, 30)
    natural = build_timeline("K", 20, 20)
    assert clamped.duration == pytest.approx(natural.duration)
    assert clamped.eff_wpm == pytest.approx(20)


def test_k_duration_is_nine_units():
    # K is dah dit dah: 3+1+1+1+3 = 9 units, no trailing gap.
    timeline = build_timeline("K", 20, 20)
    assert pattern_for("K") == "-.-"
    assert timeline.duration == pytest.approx(9 * dit_seconds(20))
    assert len(timeline.spans) == 1
    assert timeline.spans[0].char == "K"
    assert timeline.spans[0].end == pytest.approx(timeline.duration)


def test_word_gap_replaces_character_gap():
    words = build_timeline("KM U", 20, 20)
    tight = build_timeline("KMU", 20, 20)
    assert len(words.spans) == 3
    # The space costs a word gap instead of a character gap.
    assert words.duration - tight.duration == pytest.approx(words.word_gap - words.char_gap)


def test_unknown_symbols_are_skipped():
    timeline = build_timeline("K!M", 20, 20)
    assert [span.char for span in timeline.spans] == ["K", "M"]


def test_empty_text():
    timeline = build_timeline("   ", 20, 12)
    assert timeline.duration == 0
    assert timeline.spans == ()


def test_speed_sentence():
    assert "20 WPM" in describe_speeds(20, 12)
    assert "12 WPM" in describe_speeds(20, 12)
    assert describe_speeds(20, 20) == "Characters and spacing are both at 20 WPM."


def test_rejects_non_positive_speed():
    with pytest.raises(ValueError):
        dit_seconds(0)
    with pytest.raises(ValueError):
        farnsworth_unit(20, 0)
