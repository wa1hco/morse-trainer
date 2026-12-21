# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless checks used by CI and by a frozen MorseTrainer.exe."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from morse_trainer import __version__
from morse_trainer.paths import resource_dir


def emit(text: str) -> None:
    """Write a line even when a windowed build has no console."""
    stream = sys.stdout
    if stream is not None:
        try:
            print(text, file=stream)
            stream.flush()
            return
        except OSError:
            pass
    try:
        log_path = _self_test_log_path()
        previous = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
        log_path.write_text(previous + text + "\n", encoding="utf-8")
    except OSError:
        pass


def run_self_test() -> int:
    """Import the runtime pieces and confirm bundled resources are present.

    Does not open a window or a sound card. Returns 0 on success.
    """
    failures: list[str] = []
    for module_name in ("PySide6", "numpy", "sounddevice"):
        try:
            __import__(module_name)
        except Exception as exc:  # missing DLL, missing package, frozen import error
            failures.append(f"import {module_name} failed: {exc}")
    try:
        import sounddevice as sd

        sd.get_portaudio_version()
    except Exception as exc:
        failures.append(f"PortAudio failed to load: {exc}")
    icon = resource_dir() / "morse-trainer.png"
    if not icon.is_file():
        failures.append(f"bundled icon missing: {icon}")
    if failures:
        emit("Morse Trainer self-test failed")
        for line in failures:
            emit(line)
        return 1
    emit(f"Morse Trainer {__version__} self-test ok")
    emit(f"resources: {resource_dir()}")
    return 0


def _self_test_log_path() -> Path:
    override = os.environ.get("MORSE_TRAINER_SELF_TEST_LOG")
    if override:
        return Path(override)
    temp = os.environ.get("TEMP") or os.environ.get("TMP") or os.environ.get("TMPDIR")
    if temp:
        return Path(temp) / "MorseTrainer-self-test.log"
    return Path.cwd() / "MorseTrainer-self-test.log"
