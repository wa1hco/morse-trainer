# SPDX-License-Identifier: GPL-3.0-or-later
"""Device choice, including the case with no sound card."""

from __future__ import annotations

import os

import pytest

from morse_trainer.audio.devices import pick_output_device


def test_prefers_the_default_output():
    devices = [
        {"max_output_channels": 0, "name": "mic"},
        {"max_output_channels": 2, "name": "speakers"},
    ]
    assert pick_output_device(devices, 1) == 1


def test_skips_a_default_that_cannot_play():
    devices = [
        {"max_output_channels": 0, "name": "mic"},
        {"max_output_channels": 2, "name": "speakers"},
    ]
    assert pick_output_device(devices, 0) == 1


def test_none_when_nothing_can_play():
    devices = [{"max_output_channels": 0, "name": "mic"}]
    assert pick_output_device(devices, None) is None
    assert pick_output_device([], -1) is None


# The machine that reported this: no host default, HDMI listed first, and the
# real desktop sinks further down the PortAudio list.
LAPTOP = [
    {"name": "HDA NVidia: HDMI 0", "max_output_channels": 2},
    {"name": "HDA NVidia: HDMI 1", "max_output_channels": 2},
    {"name": "HDA NVidia: DisplayPort 0", "max_output_channels": 2},
    {"name": "HDA Intel PCH: ALC289 Analog", "max_output_channels": 2},
    {"name": "default", "max_output_channels": 2},
    {"name": "pulse", "max_output_channels": 2},
    {"name": "pipewire", "max_output_channels": 2},
]


def test_laptop_without_a_host_default_uses_the_desktop_sink():
    assert pick_output_device(LAPTOP, None) == 4
    assert pick_output_device(LAPTOP, -1) == 4


def test_hdmi_host_default_is_skipped_when_a_desktop_sink_exists():
    assert pick_output_device(LAPTOP, 0) == 4


def test_pipewire_beats_pulse_when_default_is_absent():
    devices = [
        {"name": "HDA NVidia: HDMI 0", "max_output_channels": 2},
        {"name": "pulse", "max_output_channels": 2},
        {"name": "pipewire", "max_output_channels": 2},
    ]
    assert pick_output_device(devices, None) == 2


def test_alsa_default_with_a_card_suffix_still_counts():
    devices = [
        {"name": "HDA NVidia: HDMI 0", "max_output_channels": 2},
        {"name": "default:CARD=PCH", "max_output_channels": 2},
    ]
    assert pick_output_device(devices, None) == 1


def test_analog_output_beats_hdmi_when_there_is_no_desktop_sink():
    devices = LAPTOP[:4]
    assert pick_output_device(devices, None) == 3
    assert pick_output_device(devices, 0) == 3


def test_hdmi_is_used_when_it_is_the_only_output():
    devices = LAPTOP[:2]
    assert pick_output_device(devices, None) == 0
    assert pick_output_device(devices, 1) == 1


def test_windows_host_default_is_kept_when_it_is_not_hdmi():
    devices = [
        {"name": "Digital Output (HDMI)", "max_output_channels": 2},
        {"name": "Speakers (Realtek)", "max_output_channels": 2},
    ]
    assert pick_output_device(devices, 1) == 1
    assert pick_output_device(devices, 0) == 1
    assert pick_output_device(devices, None) == 1


def test_windows_speakers_are_preferred_over_hdmi_when_there_is_no_default():
    devices = [
        {"name": "Digital Output (HDMI)", "max_output_channels": 2},
        {"name": "Speakers (Realtek(R) Audio)", "max_output_channels": 2},
        {"name": "Headset (USB Audio Device)", "max_output_channels": 2},
    ]
    assert pick_output_device(devices, None) == 1


def test_query_still_runs_when_stderr_cannot_be_redirected(monkeypatch):
    from morse_trainer.audio import devices

    def boom(_fd):
        raise OSError("stderr is not available")

    monkeypatch.setattr(devices.os, "dup", boom)
    assert devices._without_portaudio_noise(lambda: "ok") == "ok"


def test_frozen_build_uses_exe_wording_when_portaudio_is_missing(monkeypatch):
    from morse_trainer.audio.devices import FROZEN_PORTAUDIO_HELP, _portaudio_help

    monkeypatch.setattr("morse_trainer.audio.devices.sys.frozen", True, raising=False)
    assert _portaudio_help() == FROZEN_PORTAUDIO_HELP


def test_saved_choice_follows_the_name_when_indexes_move():
    from morse_trainer.audio.devices import match_saved_device

    renumbered = [
        {"name": "pipewire", "max_output_channels": 2},
        {"name": "HDA Intel PCH: ALC289 Analog", "max_output_channels": 2},
        {"name": "HDA NVidia: HDMI 0", "max_output_channels": 2},
    ]
    assert match_saved_device(renumbered, 2, "HDA Intel PCH: ALC289 Analog") == 1


def test_an_explicit_hdmi_choice_is_remembered():
    from morse_trainer.audio.devices import match_saved_device

    assert match_saved_device(LAPTOP, 0, "HDA NVidia: HDMI 0") == 0


def test_a_missing_saved_name_does_not_reuse_the_old_index():
    from morse_trainer.audio.devices import match_saved_device

    assert match_saved_device(LAPTOP, 0, "Headphones that were unplugged") is None


def test_device_name_is_stored_with_settings():
    from morse_trainer.model import Settings

    settings = Settings.from_json({"device": 4, "device_name": "default"})
    assert settings.device == 4
    assert settings.device_name == "default"
    blank = Settings.from_json({"device": -1, "device_name": "  "})
    assert blank.device is None
    assert blank.device_name is None


def _output_available() -> bool:
    # Probing PortAudio on a headless runner prints ALSA errors that are not
    # failures. Skip cleanly unless someone asks for a live device test.
    if os.environ.get("CI") or os.environ.get("MORSE_TRAINER_SKIP_AUDIO"):
        return False
    if not os.environ.get("MORSE_TRAINER_AUDIO_TEST"):
        return False
    try:
        from morse_trainer.audio.devices import list_output_devices

        return bool(list_output_devices())
    except Exception:
        return False


@pytest.mark.skipif(not _output_available(), reason="No audio output device in this environment")
def test_live_device_can_play_a_short_tone():
    import time

    from PySide6.QtCore import QCoreApplication

    from morse_trainer.audio.engine import TonePlayer

    app = QCoreApplication.instance() or QCoreApplication([])
    player = TonePlayer()
    done = {"ok": False, "error": ""}

    def _finished():
        done["ok"] = True

    def _failed(message: str):
        done["error"] = message

    player.finished.connect(_finished)
    player.failed.connect(_failed)
    ends = player.play_text(
        "K",
        char_wpm=20,
        eff_wpm=20,
        pitch_hz=600,
        volume=30,
        ramp_ms=5,
        device=None,
    )
    assert ends, done["error"]
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline and not done["ok"] and not done["error"]:
        app.processEvents()
        time.sleep(0.02)
    player.stop()
    assert done["ok"] and not done["error"]
