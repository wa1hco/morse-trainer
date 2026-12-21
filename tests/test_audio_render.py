# SPDX-License-Identifier: GPL-3.0-or-later
"""Rendered tones start and end at silence, with no sound card required."""

from __future__ import annotations

import numpy as np

from morse_trainer.audio.render import render_sequence, synthesize_tone


def test_tone_edges_are_silent():
    tone = synthesize_tone(0.06, 600, 48000, 0.3, 0.005)
    assert tone.dtype == np.float32
    assert abs(float(tone[0])) < 1e-6
    assert abs(float(tone[-1])) < 1e-6
    assert float(np.max(np.abs(tone))) > 0.2


def test_short_tone_still_starts_and_ends_quiet():
    tone = synthesize_tone(0.008, 600, 48000, 0.3, 0.005)
    assert abs(float(tone[0])) < 1e-6
    assert abs(float(tone[-1])) < 1e-6


def test_sequence_matches_the_timeline_and_has_no_click_at_the_joins():
    rendered = render_sequence("KM", char_wpm=20, eff_wpm=20, pitch_hz=600, volume=80, ramp_ms=5)
    expected = int(round(rendered.duration * rendered.sample_rate))
    assert abs(len(rendered.samples) - expected) <= 2
    # The first and last samples of the whole buffer are the edges of tones
    # or, between characters, exact silence. Edges of each tone are ~0.
    assert abs(float(rendered.samples[0])) < 1e-5
    starts = [event for event in rendered.events if event.kind == "char_start"]
    ends = [event for event in rendered.events if event.kind == "char_end"]
    assert [event.char for event in starts] == ["K", "M"]
    assert len(ends) == 2
    gap_samples = rendered.samples[ends[0].sample : starts[1].sample]
    assert np.all(gap_samples == 0)


def test_pitch_is_about_right():
    sample_rate = 48000
    tone = synthesize_tone(0.1, 600, sample_rate, 0.3, 0.005)
    # Ignore the ramps and count zero crossings in the steady middle.
    middle = tone[int(0.01 * sample_rate) : int(0.09 * sample_rate)]
    signs = np.sign(middle)
    crossings = np.count_nonzero(np.diff(signs))
    # 600 Hz for 0.08 s is 48 cycles, 96 zero crossings, give or take.
    assert 80 < crossings < 112


def test_zero_volume_is_silent():
    rendered = render_sequence("K", char_wpm=20, eff_wpm=20, volume=0)
    assert np.all(rendered.samples == 0)
