# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn a Morse timeline into a click-free tone buffer."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from morse_trainer.morse.timing import Timeline, build_timeline

DEFAULT_SAMPLE_RATE = 48000


@dataclass(frozen=True)
class ScheduledEvent:
    time: float
    sample: int
    kind: str  # char_start, char_end, tone_on, tone_off
    index: int
    char: str


@dataclass(frozen=True)
class RenderedSequence:
    samples: np.ndarray
    sample_rate: int
    events: tuple[ScheduledEvent, ...]
    start_times: tuple[float, ...]
    end_times: tuple[float, ...]
    duration: float


def amplitude_from_volume(volume: int) -> float:
    """Map a 0–100 slider to a peak amplitude that stays well under clipping."""
    slider = max(0, min(100, int(volume))) / 100.0
    return float(0.40 * (slider ** 1.2))


def synthesize_tone(
    duration: float,
    pitch_hz: float,
    sample_rate: int,
    amplitude: float,
    ramp_s: float,
) -> np.ndarray:
    """Sine burst with a raised-cosine rise and fall so the edges are silent."""
    count = max(0, int(round(duration * sample_rate)))
    if count == 0 or amplitude <= 0 or pitch_hz <= 0:
        return np.zeros(count, dtype=np.float32)
    times = np.arange(count, dtype=np.float64) / sample_rate
    wave = np.sin(2.0 * np.pi * pitch_hz * times)
    ramp_n = int(round(max(0.0, ramp_s) * sample_rate))
    ramp_n = max(0, min(ramp_n, count // 2))
    if ramp_n > 0:
        ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, ramp_n)))
        wave[:ramp_n] *= ramp
        wave[-ramp_n:] *= ramp[::-1]
    return (wave * amplitude).astype(np.float32)


def _silence(duration: float, sample_rate: int) -> np.ndarray:
    return np.zeros(max(0, int(round(duration * sample_rate))), dtype=np.float32)


def render_sequence(
    text: str,
    *,
    char_wpm: float,
    eff_wpm: float,
    pitch_hz: float = 600,
    volume: int = 70,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    ramp_ms: float = 5,
) -> RenderedSequence:
    timeline = build_timeline(text, char_wpm, eff_wpm)
    return render_timeline(
        timeline,
        pitch_hz=pitch_hz,
        volume=volume,
        sample_rate=sample_rate,
        ramp_ms=ramp_ms,
    )


def render_timeline(
    timeline: Timeline,
    *,
    pitch_hz: float,
    volume: int,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    ramp_ms: float = 5,
) -> RenderedSequence:
    amplitude = amplitude_from_volume(volume)
    ramp_s = max(0.0, float(ramp_ms) / 1000.0)
    pieces: list[np.ndarray] = []
    for segment in timeline.segments:
        if segment.kind == "gap":
            pieces.append(_silence(segment.duration, sample_rate))
        else:
            pieces.append(
                synthesize_tone(segment.duration, pitch_hz, sample_rate, amplitude, ramp_s)
            )
    if pieces:
        samples = np.concatenate(pieces)
    else:
        samples = np.zeros(0, dtype=np.float32)

    events: list[tuple[float, int, str, int, str]] = []
    for span in timeline.spans:
        events.append((span.start, 0, "char_start", span.index, span.char))
        events.append((span.end, 3, "char_end", span.index, span.char))
    for segment in timeline.segments:
        if segment.kind == "gap":
            continue
        # Tie the tone to the character that owns this instant.
        owner = _span_at(timeline, segment.start)
        index = owner.index if owner is not None else -1
        char = owner.char if owner is not None else ""
        events.append((segment.start, 1, "tone_on", index, char))
        events.append((segment.end, 2, "tone_off", index, char))
    events.sort(key=lambda item: (item[0], item[1]))
    scheduled = tuple(
        ScheduledEvent(
            time=item[0],
            sample=int(round(item[0] * sample_rate)),
            kind=item[2],
            index=item[3],
            char=item[4],
        )
        for item in events
    )
    return RenderedSequence(
        samples=samples,
        sample_rate=sample_rate,
        events=scheduled,
        start_times=tuple(span.start for span in timeline.spans),
        end_times=tuple(span.end for span in timeline.spans),
        duration=timeline.duration,
    )


def _span_at(timeline: Timeline, instant: float):
    for span in timeline.spans:
        if span.start - 1e-9 <= instant <= span.end + 1e-9:
            return span
    return None
