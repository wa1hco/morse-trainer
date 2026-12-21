# SPDX-License-Identifier: GPL-3.0-or-later
"""Progress survives closing and reopening the database."""

from __future__ import annotations

from datetime import date

from morse_trainer.model import AttemptRecord, Settings, clean_settings
from morse_trainer.storage.db import Store


def test_readonly_second_open_uses_a_windows_safe_uri(tmp_path):
    path = tmp_path / "progress.sqlite"
    first = Store(path)
    second = Store(path)
    assert first.writable
    assert not second.writable
    assert second.settings().station_call == "WA1HCO"
    first.close()
    second.close()


def test_settings_and_attempts_round_trip(tmp_path):
    path = tmp_path / "progress.sqlite"
    store = Store(path)
    settings = store.settings()
    assert settings.station_call == "WA1HCO"
    assert settings.koch_unlocked == 2
    assert settings.group_length == 2
    assert settings.copy_lag == 1
    assert settings.auto_group_length is True
    settings.char_wpm = 22
    settings.eff_wpm = 15
    settings.pitch_hz = 650
    settings.group_length = 4
    store.save_settings(settings)

    session_id = store.begin_session("instant", 22, 15)
    store.record_attempt(
        session_id,
        AttemptRecord("K", "K", True, 0.42, 50),
    )
    store.record_attempt(
        session_id,
        AttemptRecord("M", "K", False, 0.8, 0),
    )
    profile = store.finish_session(
        session_id,
        answered=10,
        correct=9,
        score=50,
        best_combo=1,
        decision_unlocked=3,
        decision_char_wpm=22,
        decision_eff_wpm=15,
        today=date(2026, 11, 28),
    )
    store.close()

    again = Store(path)
    loaded = again.settings()
    assert loaded.char_wpm == 22
    assert loaded.eff_wpm == 15
    assert loaded.pitch_hz == 650
    assert loaded.koch_unlocked == 3
    assert loaded.group_length == 4
    stats = again.character_stats()
    assert stats["K"].correct == 1
    assert stats["K"].recent_accuracy == 1
    assert stats["M"].attempts == 1
    assert stats["M"].correct == 0
    # K is not a look-alike of M, so this miss is not stored as a confusion.
    assert stats["M"].confusions == 0
    assert profile.xp == 50
    assert profile.streak == 1
    assert again.profile().xp == 50
    sessions = again.recent_sessions()
    assert len(sessions) == 1
    assert sessions[0].score == 50
    again.close()


def test_confusion_is_remembered(tmp_path):
    store = Store(tmp_path / "progress.sqlite")
    session_id = store.begin_session("instant", 20, 12)
    store.record_attempt(session_id, AttemptRecord("S", "H", False, 0.5, 0))
    stats = store.character_stats()
    assert stats["S"].confusions == 1
    memory = store.memories()["S"]
    assert memory.confusions == 1
    assert memory.recent == ((False, 0.5),)
    store.close()


def test_reset_clears_progress_and_keeps_the_tone(tmp_path):
    store = Store(tmp_path / "progress.sqlite")
    settings = store.settings()
    settings.pitch_hz = 700
    settings.volume = 40
    store.save_settings(settings)
    session_id = store.begin_session("groups", 20, 12)
    store.record_attempt(session_id, AttemptRecord("K", "M", False, None, 0))
    store.finish_session(
        session_id,
        answered=10,
        correct=9,
        score=100,
        best_combo=4,
        today=date(2026, 11, 28),
    )
    store.reset_progress()
    fresh = store.settings()
    assert fresh.pitch_hz == 700
    assert fresh.volume == 40
    assert fresh.koch_unlocked == 2
    assert fresh.char_wpm == 20
    assert store.profile().xp == 0
    assert store.character_stats() == {}
    assert store.recent_sessions() == []
    store.close()


def test_bad_settings_are_clamped(tmp_path):
    store = Store(tmp_path / "progress.sqlite")
    settings = Settings(char_wpm=5, eff_wpm=40, koch_unlocked=0, pitch_hz=10, last_mode="nope")
    store.save_settings(settings)
    loaded = store.settings()
    assert loaded.char_wpm == 5
    assert loaded.eff_wpm == 5
    assert loaded.koch_unlocked == 2
    assert loaded.pitch_hz == 300
    assert loaded.last_mode == "instant"
    store.close()


def test_old_settings_without_group_length_stay_compatible(tmp_path):
    store = Store(tmp_path / "progress.sqlite")
    store._write_json(
        "settings",
        {
            "station_call": "WA1HCO",
            "char_wpm": 20,
            "eff_wpm": 12,
            "copy_lag": 2,
            "session_size": 20,
            "koch_unlocked": 4,
        },
    )
    loaded = store.settings()
    assert loaded.group_length == 2
    assert loaded.auto_group_length is True
    assert loaded.copy_lag == 2
    assert loaded.koch_unlocked == 4
    store.close()


def test_group_length_is_clamped():
    cleaned = clean_settings(Settings(group_length=9, copy_lag=0))
    assert cleaned.group_length == 5
    assert cleaned.copy_lag == 1
