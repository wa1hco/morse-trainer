# SPDX-License-Identifier: GPL-3.0-or-later
"""Find an output device without making the operator name one."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass


NO_DEVICE_HELP = (
    "No audio output device was found. Plug in speakers or headphones, "
    "wait a moment, and press Start again. If you use a USB headset or a "
    "radio interface, choose it under Settings, in the Advanced section."
)

PORTAUDIO_HELP = (
    "The audio support for Morse Trainer is not available. "
    "Double-click Install Morse Trainer in the scripts folder so it can "
    "add the missing pieces, then open Morse Trainer again."
)

FROZEN_PORTAUDIO_HELP = (
    "The audio support inside Morse Trainer could not be loaded. "
    "Download MorseTrainer.exe again and open that copy."
)

DEVICE_PROBLEM_HELP = (
    "The sound card could not be opened. Plug in speakers or headphones, "
    "wait a moment, and try again. You can also pick a different device "
    "under Settings, in the Advanced section."
)


class AudioError(Exception):
    def __init__(self, friendly: str) -> None:
        super().__init__(friendly)
        self.friendly = friendly


@dataclass(frozen=True)
class OutputDevice:
    index: int
    name: str
    is_default: bool


# PortAudio names for the desktop's current sink. "default" tracks whatever
# PipeWire or Pulse is using, so it follows headphones when they are plugged in.
SYSTEM_SINK_NAMES = ("default", "pipewire", "pulse", "sysdefault")

_DISPLAY_MARKERS = ("hdmi", "displayport", "display port")


def is_display_output(name: str) -> bool:
    """True for HDMI and DisplayPort ports, which are often silent on a laptop."""
    text = name.lower()
    return any(marker in text for marker in _DISPLAY_MARKERS)


def pick_output_device(devices: list[dict], default_output: int | None) -> int | None:
    """Choose an output for Automatic.

    On Linux the desktop sink is a device named ``default``, ``pipewire``,
    or ``pulse``. That follows the volume applet, so it wins over a raw
    sound-card port. Otherwise the host API default is used when it is not
    an HDMI or DisplayPort port. Those display outputs are used only when
    nothing else can play — PortAudio often lists a silent HDMI port first
    and reports no default.
    """
    playable = _playable(devices)
    if not playable:
        return None
    ordinary = [
        (index, device)
        for index, device in playable
        if not is_display_output(_device_name(device, index))
    ]
    pool = ordinary or playable
    for sink in SYSTEM_SINK_NAMES:
        for index, device in pool:
            if _is_named_sink(_device_name(device, index), sink):
                return index
    if default_output is not None and any(index == int(default_output) for index, _device in pool):
        return int(default_output)
    for index, device in pool:
        name = _device_name(device, index).casefold()
        if any(word in name for word in ("analog", "speaker", "headphone", "headset")):
            return index
    return pool[0][0]


def match_saved_device(
    devices: list[dict],
    saved_index: int | None,
    saved_name: str | None,
) -> int | None:
    """Find the output the operator picked, even if PortAudio renumbered it.

    A saved name wins, including an HDMI port they chose on purpose.
    A name that has disappeared does not fall back to whatever now sits
    at the old index.
    """
    playable = _playable(devices)
    if saved_name:
        named = [
            index
            for index, device in playable
            if _device_name(device, index) == saved_name
        ]
        if saved_index in named:
            return saved_index
        if named:
            return named[0]
        return None
    if saved_index is None:
        return None
    for index, _device in playable:
        if index == saved_index:
            return index
    return None


def list_output_devices() -> list[OutputDevice]:
    """Devices the sound library can see. Raises AudioError with plain wording."""
    raw, host_default = _query_output_raw()
    automatic = pick_output_device(raw, host_default)
    found: list[OutputDevice] = []
    for index, device in _playable(raw):
        name = _device_name(device, index)
        found.append(OutputDevice(index, name, index == automatic))
    return found


def resolve_output_device(preferred: int | None, preferred_name: str | None = None) -> int:
    """Return a device index, or raise AudioError.

    An explicit choice is kept, looked up by name when the index has moved.
    Automatic selection otherwise follows :func:`pick_output_device`.
    """
    raw, host_default = _query_output_raw()
    if preferred is not None or preferred_name:
        saved = match_saved_device(raw, preferred, preferred_name)
        if saved is not None:
            return saved
    picked = pick_output_device(raw, host_default)
    if picked is None:
        raise AudioError(NO_DEVICE_HELP)
    return picked


def _query_output_raw() -> tuple[list[dict], int | None]:
    try:
        import sounddevice as sd
    except Exception as exc:  # portaudio missing, or the binding failed
        raise AudioError(_portaudio_help()) from exc

    def _query():
        return sd.query_devices(), sd.default.device

    try:
        raw, default = _without_portaudio_noise(_query)
    except Exception as exc:
        raise AudioError(NO_DEVICE_HELP) from exc
    return list(raw), _default_output_index(default)


def _playable(devices: list[dict]) -> list[tuple[int, dict]]:
    return [
        (index, device)
        for index, device in enumerate(devices)
        if int(device.get("max_output_channels", 0) or 0) > 0
    ]


def _device_name(device: dict, index: int) -> str:
    name = str(device.get("name", f"Device {index}")).strip()
    return name or f"Device {index}"


def _is_named_sink(name: str, sink: str) -> bool:
    folded = name.casefold()
    return folded == sink or folded.startswith(sink + ":") or folded.startswith(sink + " ")


def _default_output_index(default: object) -> int | None:
    if isinstance(default, (tuple, list)):
        if len(default) < 2:
            return None
        value = default[1]
    else:
        value = default
    try:
        index = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if index < 0:
        return None
    return index


def _portaudio_help() -> str:
    if getattr(sys, "frozen", False):
        return FROZEN_PORTAUDIO_HELP
    return PORTAUDIO_HELP


def _without_portaudio_noise(func):
    """PortAudio writes ALSA warnings to stderr even when the call succeeds.

    A windowed Windows build may have no usable stderr handle. In that case
    the query still runs; hiding warnings is optional.
    """
    try:
        saved = os.dup(2)
        devnull = os.open(os.devnull, os.O_WRONLY)
    except OSError:
        return func()
    try:
        os.dup2(devnull, 2)
    except OSError:
        os.close(saved)
        os.close(devnull)
        return func()
    try:
        return func()
    finally:
        try:
            os.dup2(saved, 2)
        except OSError:
            pass
        os.close(saved)
        os.close(devnull)
