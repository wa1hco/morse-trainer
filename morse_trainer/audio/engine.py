# SPDX-License-Identifier: GPL-3.0-or-later
"""Play a rendered Morse buffer and report when each character is heard."""

from __future__ import annotations

import logging
import threading
import time

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

from morse_trainer.audio.devices import (
    DEVICE_PROBLEM_HELP,
    AudioError,
    resolve_output_device,
)
from morse_trainer.audio.render import RenderedSequence, render_sequence

log = logging.getLogger(__name__)


class TonePlayer(QObject):
    """Low-latency playback. Signals are emitted on the UI thread."""

    audio_event = Signal(str, int)  # kind, character index
    finished = Signal()
    failed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._audio: np.ndarray | None = None
        self._events: list = []
        self._emitted = 0
        self._pos = 0
        self._musical = 0
        self._lock = threading.Lock()
        self._stream = None
        self._token = 0
        self._start_perf = 0.0
        self._latency = 0.0
        self._sample_rate = 48000
        self._start_times: list[float] = []
        self._end_times: list[float] = []
        self._finished_sent = False
        self._duration = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(8)
        self._timer.timeout.connect(self._poll)

    def play_text(
        self,
        text: str,
        *,
        char_wpm: float,
        eff_wpm: float,
        pitch_hz: float,
        volume: int,
        ramp_ms: float,
        device: int | None,
        device_name: str | None = None,
    ) -> list[float] | None:
        """Start playback. Returns heard end-times, or None if it could not start."""
        try:
            rendered = render_sequence(
                text,
                char_wpm=char_wpm,
                eff_wpm=eff_wpm,
                pitch_hz=pitch_hz,
                volume=volume,
                ramp_ms=ramp_ms,
            )
            device_index = resolve_output_device(device, device_name)
        except AudioError as exc:
            self.failed.emit(exc.friendly)
            return None
        except Exception:
            log.exception("Could not prepare Morse audio")
            self.failed.emit(DEVICE_PROBLEM_HELP)
            return None
        if rendered.samples.size == 0:
            self.failed.emit("There was nothing to play.")
            return None
        if not self._start_stream(rendered, device_index):
            return None
        return list(self._end_times)

    @property
    def start_times(self) -> list[float]:
        return list(self._start_times)

    def stop(self) -> None:
        self._token += 1
        self._timer.stop()
        self._close_stream()
        self._finished_sent = True

    def sync(self) -> None:
        """Emit any character events that should already have been heard."""
        if self._timer.isActive():
            self._poll()

    def _start_stream(self, rendered: RenderedSequence, device_index: int) -> bool:
        import sounddevice as sd

        self.stop()
        self._token += 1
        pad = int(rendered.sample_rate * 0.20)
        audio = np.concatenate(
            [rendered.samples, np.zeros(pad, dtype=np.float32)]
        )
        self._audio = audio
        self._events = list(rendered.events)
        self._emitted = 0
        self._pos = 0
        self._musical = int(rendered.samples.size)
        self._sample_rate = rendered.sample_rate
        self._duration = float(rendered.duration)
        self._finished_sent = False
        try:
            stream = sd.OutputStream(
                samplerate=rendered.sample_rate,
                channels=1,
                dtype="float32",
                device=device_index,
                latency="low",
                callback=self._callback,
            )
            stream.start()
        except Exception:
            log.exception("Opening the audio device failed")
            self.failed.emit(DEVICE_PROBLEM_HELP)
            self._audio = None
            return False
        self._stream = stream
        latency = stream.latency
        if isinstance(latency, (tuple, list)):
            latency = latency[-1]
        try:
            self._latency = float(latency or 0.0)
        except (TypeError, ValueError):
            self._latency = 0.0
        self._start_perf = time.perf_counter()
        self._start_times = [
            self._start_perf + stamp + self._latency for stamp in rendered.start_times
        ]
        self._end_times = [
            self._start_perf + stamp + self._latency for stamp in rendered.end_times
        ]
        self._timer.start()
        self._poll()
        return True

    def _callback(self, outdata, frames, _time_info, status) -> None:
        import sounddevice as sd

        if status:
            log.debug("audio status: %s", status)
        with self._lock:
            audio = self._audio
            if audio is None:
                outdata.fill(0)
                raise sd.CallbackStop()
            start = self._pos
            end = start + frames
            chunk = audio[start:end]
            count = len(chunk)
            if count:
                outdata[:count, 0] = chunk
            if count < frames:
                outdata[count:, 0] = 0
                self._pos = len(audio)
                raise sd.CallbackStop()
            self._pos = end

    def _poll(self) -> None:
        with self._lock:
            pos = self._pos
        heard = time.perf_counter() - self._start_perf - self._latency
        while (
            self._emitted < len(self._events)
            and self._events[self._emitted].sample <= pos
            and self._events[self._emitted].time <= heard + 1e-9
        ):
            event = self._events[self._emitted]
            self._emitted += 1
            self.audio_event.emit(event.kind, event.index)
        if (
            not self._finished_sent
            and pos >= self._musical > 0
            and heard >= self._duration
            and self._emitted >= len(self._events)
        ):
            self._finished_sent = True
            self.finished.emit()

    def _close_stream(self) -> None:
        stream = self._stream
        self._stream = None
        if stream is None:
            return
        try:
            stream.abort()
        except Exception:
            log.debug("aborting audio stream", exc_info=True)
        try:
            stream.close()
        except Exception:
            log.debug("closing audio stream", exc_info=True)
