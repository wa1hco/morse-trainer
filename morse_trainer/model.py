# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings and profile values shared by the trainer and the database."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from morse_trainer.morse.code import KOCH_ORDER

STATION_CALL = "WA1HCO"

INSTANT = "instant"
GROUPS = "groups"
WORDS = "words"
COPY_BEHIND = "copy_behind"
MODES = (INSTANT, GROUPS, WORDS, COPY_BEHIND)


@dataclass
class Settings:
    station_call: str = STATION_CALL
    pitch_hz: int = 600
    volume: int = 70
    char_wpm: int = 20
    eff_wpm: int = 12
    ramp_ms: int = 5
    device: int | None = None
    device_name: str | None = None
    sync_folder: str | None = None
    koch_unlocked: int = 2
    auto_koch: bool = True
    auto_speed: bool = True
    mastery_threshold: float = 0.90
    speed_ceiling: int = 40
    copy_lag: int = 1
    session_size: int = 20
    group_length: int = 2
    auto_group_length: bool = True
    last_mode: str = INSTANT
    has_seen_welcome: bool = False

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, raw: dict | None) -> Settings:
        if not isinstance(raw, dict):
            return cls()
        known = {field: raw[field] for field in cls.__dataclass_fields__ if field in raw}
        try:
            draft = cls(**known)
        except (TypeError, ValueError):
            draft = cls()
        return clean_settings(draft)


@dataclass
class Profile:
    xp: int = 0
    level: int = 1
    streak: int = 0
    last_practice_date: str | None = None
    best_score: int = 0
    best_char_wpm: int = 0
    best_eff_wpm: int = 0
    best_combo: int = 0
    longest_streak: int = 0
    assessment_done: bool = False

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, raw: dict | None) -> Profile:
        if not isinstance(raw, dict):
            return cls()
        known = {field: raw[field] for field in cls.__dataclass_fields__ if field in raw}
        try:
            profile = cls(**known)
        except (TypeError, ValueError):
            return cls()
        profile.xp = max(0, int(profile.xp))
        profile.level = max(1, int(profile.level))
        profile.streak = max(0, int(profile.streak))
        profile.best_score = max(0, int(profile.best_score))
        profile.best_char_wpm = max(0, int(profile.best_char_wpm))
        profile.best_eff_wpm = max(0, int(profile.best_eff_wpm))
        profile.best_combo = max(0, int(profile.best_combo))
        profile.longest_streak = max(0, int(profile.longest_streak))
        profile.assessment_done = bool(profile.assessment_done)
        if profile.last_practice_date in ("", "None"):
            profile.last_practice_date = None
        return profile


@dataclass(frozen=True)
class AttemptRecord:
    char: str
    response: str
    correct: bool
    latency_s: float | None
    points: int


def clean_settings(settings: Settings) -> Settings:
    """Clamp a settings object so a bad save cannot break a session."""
    call = "".join(ch for ch in str(settings.station_call).upper() if ch.isalnum())
    settings.station_call = call[:12] or STATION_CALL
    settings.pitch_hz = _clamp_int(settings.pitch_hz, 300, 1200, 600)
    settings.volume = _clamp_int(settings.volume, 0, 100, 70)
    settings.char_wpm = _clamp_int(settings.char_wpm, 5, 60, 20)
    settings.eff_wpm = _clamp_int(settings.eff_wpm, 5, settings.char_wpm, min(12, settings.char_wpm))
    settings.ramp_ms = _clamp_int(settings.ramp_ms, 1, 15, 5)
    if settings.device is not None:
        try:
            settings.device = int(settings.device)
        except (TypeError, ValueError):
            settings.device = None
        else:
            if settings.device < 0:
                settings.device = None
    if settings.device_name is None:
        settings.device_name = None
    else:
        name = str(settings.device_name).strip()
        settings.device_name = name or None
    if settings.sync_folder is None:
        settings.sync_folder = None
    else:
        folder = str(settings.sync_folder).strip()
        settings.sync_folder = folder or None
    settings.koch_unlocked = _clamp_int(settings.koch_unlocked, 2, len(KOCH_ORDER), 2)
    try:
        threshold = float(settings.mastery_threshold)
    except (TypeError, ValueError):
        threshold = 0.90
    settings.mastery_threshold = min(0.99, max(0.70, threshold))
    settings.speed_ceiling = _clamp_int(settings.speed_ceiling, 15, 60, 40)
    settings.copy_lag = _clamp_int(settings.copy_lag, 1, 8, 1)
    settings.session_size = _clamp_int(settings.session_size, 10, 100, 20)
    settings.group_length = _clamp_int(settings.group_length, 2, 5, 2)
    settings.auto_koch = bool(settings.auto_koch)
    settings.auto_speed = bool(settings.auto_speed)
    settings.auto_group_length = bool(settings.auto_group_length)
    settings.has_seen_welcome = bool(settings.has_seen_welcome)
    if settings.last_mode not in MODES:
        settings.last_mode = INSTANT
    return settings


def _clamp_int(value: object, low: int, high: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))
