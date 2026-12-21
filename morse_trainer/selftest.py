# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless checks used by CI and by a frozen MorseTrainer.exe."""

from __future__ import annotations

import ctypes.util
import importlib.util
import os
import sys
from pathlib import Path

from morse_trainer import __version__
from morse_trainer.paths import resource_dir

_HOST_MARKERS = (
    "pulseaudio",
    "can't connect",
    "cannot connect",
    "unanticipated host error",
    "host error",
    "connection refused",
)
_MISSING_LIBRARY_MARKERS = (
    "portaudio library not found",
    "could not find portaudio",
    "cannot load library",
    "dll load failed",
    "no such file",
)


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

    Does not open a window. A missing audio server is allowed; a missing
    PortAudio library is not. Returns 0 on success.
    """
    failures: list[str] = []
    for module_name in ("PySide6", "numpy"):
        try:
            __import__(module_name)
        except Exception as exc:  # missing package or frozen import error
            failures.append(f"import {module_name} failed: {exc}")
    sounddevice_error = _check_sounddevice()
    if sounddevice_error:
        failures.append(sounddevice_error)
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


def _load_sounddevice():
    import sounddevice as sd

    return sd


def _check_sounddevice() -> str | None:
    try:
        sd = _load_sounddevice()
    except Exception as exc:
        if _library_missing(exc) or not _portaudio_library_available():
            return f"import sounddevice failed: {exc}"
        if _host_unavailable(exc):
            return None
        return f"import sounddevice failed: {exc}"
    try:
        sd.get_portaudio_version()
    except Exception as exc:
        if _host_unavailable(exc) and not _library_missing(exc):
            return None
        return f"PortAudio failed to load: {exc}"
    return None


def _host_unavailable(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in _HOST_MARKERS)


def _library_missing(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(marker in text for marker in _MISSING_LIBRARY_MARKERS)


def _portaudio_library_available() -> bool:
    if ctypes.util.find_library("portaudio"):
        return True
    roots: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    spec = importlib.util.find_spec("sounddevice")
    if spec is not None and spec.origin:
        roots.append(Path(spec.origin).resolve().parent)
    for root in roots:
        data = root / "_sounddevice_data" / "portaudio-binaries"
        if data.is_dir() and any(data.glob("libportaudio*.*")):
            return True
        if any(root.glob("libportaudio*.*")) or any(root.glob("*portaudio*.dll")):
            return True
        if meipass and root == Path(meipass):
            if any(root.rglob("libportaudio*.*")) or any(root.rglob("*portaudio*.dll")):
                return True
    return False


def _self_test_log_path() -> Path:
    override = os.environ.get("MORSE_TRAINER_SELF_TEST_LOG")
    if override:
        return Path(override)
    temp = os.environ.get("TEMP") or os.environ.get("TMP") or os.environ.get("TMPDIR")
    if temp:
        return Path(temp) / "MorseTrainer-self-test.log"
    return Path.cwd() / "MorseTrainer-self-test.log"
