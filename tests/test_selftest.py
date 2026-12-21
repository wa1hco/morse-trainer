# SPDX-License-Identifier: GPL-3.0-or-later
"""--version and --self-test exit without opening a window."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from morse_trainer import __version__
from morse_trainer.app import main
from morse_trainer.selftest import run_self_test

ROOT = Path(__file__).resolve().parents[1]


def test_self_test_succeeds_from_source():
    assert run_self_test() == 0


def test_self_test_flag_exits_zero():
    with pytest.raises(SystemExit) as caught:
        main(["--self-test"])
    assert caught.value.code == 0


def test_version_flag_prints_version(capsys):
    with pytest.raises(SystemExit) as caught:
        main(["--version"])
    assert caught.value.code == 0
    assert capsys.readouterr().out.strip() == __version__


def test_self_test_allows_a_missing_audio_host(monkeypatch):
    def boom():
        raise OSError(
            "Error initializing PortAudio: Unanticipated host error "
            "[PaErrorCode -9999]: 'PulseAudio_Initialize: Can't connect to server'"
        )

    monkeypatch.setattr("morse_trainer.selftest._load_sounddevice", boom)
    monkeypatch.setattr("morse_trainer.selftest._portaudio_library_available", lambda: True)
    assert run_self_test() == 0


def test_self_test_fails_when_portaudio_library_is_missing(monkeypatch):
    def boom():
        raise OSError("PortAudio library not found")

    monkeypatch.setattr("morse_trainer.selftest._load_sounddevice", boom)
    monkeypatch.setattr("morse_trainer.selftest._portaudio_library_available", lambda: False)
    assert run_self_test() == 1


def test_module_self_test_does_not_need_a_display():
    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONPATH"] = str(ROOT)
    result = subprocess.run(
        [sys.executable, "-m", "morse_trainer", "--self-test"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "self-test ok" in result.stdout
