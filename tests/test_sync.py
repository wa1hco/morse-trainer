# SPDX-License-Identifier: GPL-3.0-or-later
"""Two computers share progress through a folder, including while one is away."""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

from morse_trainer.model import AttemptRecord, Settings
from morse_trainer.storage.db import Store
from morse_trainer.storage.sync import (
    SYNCED,
    UNAVAILABLE,
    atomic_write_json,
    streak_from_dates,
    synchronize,
)

OLD_SCHEMA = """
CREATE TABLE sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started TEXT NOT NULL,
    ended TEXT,
    mode TEXT NOT NULL,
    char_wpm INTEGER NOT NULL,
    eff_wpm INTEGER NOT NULL,
    answered INTEGER NOT NULL DEFAULT 0,
    correct INTEGER NOT NULL DEFAULT 0,
    score INTEGER NOT NULL DEFAULT 0,
    best_combo INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER,
    char TEXT NOT NULL,
    response TEXT,
    correct INTEGER NOT NULL,
    latency_ms INTEGER,
    created TEXT NOT NULL
);
"""


def _practice(store: Store, *, score: int, day: str, char_wpm: int = 20, eff_wpm: int = 12) -> None:
    session_id = store.begin_session("instant", char_wpm, eff_wpm)
    store.record_attempt(session_id, AttemptRecord("K", "K", True, 0.4, 10))
    store.finish_session(
        session_id,
        answered=10,
        correct=10,
        score=score,
        best_combo=4,
        today=date.fromisoformat(day),
    )
    store.conn.execute(
        "UPDATE sessions SET ended = ? WHERE id = ?",
        (f"{day}T20:00:00-05:00", session_id),
    )
    store.conn.commit()


def test_streak_counts_days_from_either_computer():
    streak, last, longest = streak_from_dates(
        [date(2026, 11, 28), date(2026, 11, 29), date(2026, 11, 27)]
    )
    assert (streak, last, longest) == (3, "2026-11-29", 3)
    gap_streak, gap_last, gap_longest = streak_from_dates(
        [date(2026, 11, 1), date(2026, 11, 2), date(2026, 11, 10)]
    )
    assert (gap_streak, gap_last, gap_longest) == (1, "2026-11-10", 2)


def test_offline_sessions_merge_without_duplicates(tmp_path: Path):
    share = tmp_path / "share"
    share.mkdir()
    desktop = Store(tmp_path / "desktop" / "progress.sqlite")
    laptop = Store(tmp_path / "laptop" / "progress.sqlite")
    desktop_settings = desktop.settings()
    desktop_settings.koch_unlocked = 9
    desktop_settings.char_wpm = 22
    desktop_settings.eff_wpm = 14
    desktop.save_settings(desktop_settings)
    _practice(desktop, score=100, day="2026-11-28", char_wpm=22, eff_wpm=14)
    _practice(desktop, score=50, day="2026-11-28", char_wpm=22, eff_wpm=14)
    desktop._set_meta("prefs_updated_at", "2026-11-28T21:00:00-05:00")

    laptop_settings = laptop.settings()
    laptop_settings.koch_unlocked = 6
    laptop_settings.char_wpm = 18
    laptop_settings.eff_wpm = 12
    laptop.save_settings(laptop_settings)
    _practice(laptop, score=250, day="2026-11-29", char_wpm=18, eff_wpm=12)
    laptop._set_meta("prefs_updated_at", "2026-11-29T21:00:00-05:00")

    first = synchronize(desktop, str(share))
    second = synchronize(laptop, str(share))
    again = synchronize(desktop, str(share))
    repeat = synchronize(laptop, str(share))

    assert first.available and second.available and again.available
    assert again.imported_sessions == 1
    assert repeat.imported_sessions == 0
    assert repeat.status == SYNCED
    for store in (desktop, laptop):
        sessions, attempts = store.finished_counts()
        assert sessions == 3
        assert attempts == 3
        profile = store.profile()
        assert profile.xp == 400
        assert profile.level == 2
        assert profile.streak == 2
        assert profile.last_practice_date == "2026-11-29"
        assert profile.longest_streak == 2
        assert profile.best_score == 250
        settings = store.settings()
        assert settings.koch_unlocked == 9
        assert (settings.char_wpm, settings.eff_wpm) == (18, 12)
        assert store.character_stats()["K"].attempts == 3
    desktop.close()
    laptop.close()


def test_reimport_is_idempotent(tmp_path: Path):
    share = tmp_path / "share"
    share.mkdir()
    origin = Store(tmp_path / "one" / "progress.sqlite")
    _practice(origin, score=80, day="2026-11-01")
    synchronize(origin, str(share))
    before = origin.finished_counts()
    report = synchronize(origin, str(share))
    assert report.imported_sessions == 0
    assert report.imported_attempts == 0
    assert origin.finished_counts() == before
    origin.close()


def test_unreachable_folder_keeps_local_progress(tmp_path: Path):
    store = Store(tmp_path / "laptop" / "progress.sqlite")
    _practice(store, score=40, day="2026-12-01")
    missing = tmp_path / "not-mounted" / "share"
    report = synchronize(store, str(missing))
    assert report.available is False
    assert report.status == UNAVAILABLE
    assert store.finished_counts() == (1, 1)
    assert not missing.exists()
    store.close()


def test_partial_file_is_ignored(tmp_path: Path):
    share = tmp_path / "share"
    machines = share / "morse-trainer" / "machines"
    machines.mkdir(parents=True)
    (machines / "torn.json").write_text("{", encoding="utf-8")
    (machines / "other.json.tmp").write_text("not ready", encoding="utf-8")
    store = Store(tmp_path / "desktop" / "progress.sqlite")
    _practice(store, score=15, day="2026-11-02")
    report = synchronize(store, str(share))
    assert report.available
    assert report.imported_sessions == 0
    assert store.finished_counts() == (1, 1)
    written = [path for path in machines.glob("*.json") if path.name != "torn.json"]
    assert written
    assert all(json.loads(path.read_text(encoding="utf-8")).get("format") == 1 for path in written)
    store.close()


def test_existing_database_is_merged_not_replaced(tmp_path: Path):
    desktop_path = tmp_path / "desktop" / "progress.sqlite"
    desktop_path.parent.mkdir()
    connection = sqlite3.connect(desktop_path)
    connection.executescript(OLD_SCHEMA)
    for index in range(5):
        connection.execute(
            """
            INSERT INTO sessions (started, ended, mode, char_wpm, eff_wpm, answered, correct, score, best_combo)
            VALUES (?, ?, 'instant', 20, 12, 10, 9, 30, 2)
            """,
            (f"2026-10-0{index + 1}T12:00:00-05:00", f"2026-10-0{index + 1}T12:10:00-05:00"),
        )
    for index in range(94):
        connection.execute(
            """
            INSERT INTO attempts (session_id, char, response, correct, latency_ms, created)
            VALUES (?, 'S', 'H', 0, 500, ?)
            """,
            ((index % 5) + 1, f"2026-10-01T12:00:{index % 60:02d}-05:00"),
        )
    connection.commit()
    connection.close()

    desktop = Store(desktop_path)
    assert desktop.finished_counts() == (5, 94)
    share = tmp_path / "share"
    share.mkdir()
    synchronize(desktop, str(share))

    laptop = Store(tmp_path / "laptop" / "progress.sqlite")
    _practice(laptop, score=70, day="2026-10-20")
    synchronize(laptop, str(share))
    synchronize(desktop, str(share))

    assert desktop.finished_counts() == (6, 95)
    assert laptop.finished_counts() == (6, 95)
    assert desktop.character_stats()["S"].attempts == 94
    assert desktop.character_stats()["S"].confusions == 94
    assert desktop.profile().xp == 5 * 30 + 70
    desktop.close()
    laptop.close()


def test_second_copy_on_the_same_computer_does_not_write(tmp_path: Path):
    path = tmp_path / "progress.sqlite"
    first = Store(path)
    second = Store(path)
    assert first.writable
    assert not second.writable
    report = synchronize(second, str(tmp_path / "share"))
    assert report.status.startswith("Morse Trainer is already open")
    first.close()
    third = Store(path)
    assert third.writable
    second.close()
    third.close()


def test_sync_folder_setting_round_trip(tmp_path: Path):
    store = Store(tmp_path / "progress.sqlite")
    settings = store.settings()
    settings.sync_folder = "/media/share"
    store.save_settings(settings)
    assert store.settings().sync_folder == "/media/share"
    assert Settings.from_json({"sync_folder": "  "}).sync_folder is None
    store.close()


def test_atomic_write_replaces_an_existing_file(tmp_path: Path):
    path = tmp_path / "machine.json"
    atomic_write_json(path, {"format": 1, "n": 1})
    atomic_write_json(path, {"format": 1, "n": 2})
    assert json.loads(path.read_text(encoding="utf-8")) == {"format": 1, "n": 2}
    assert not path.with_name(path.name + ".tmp").exists()


def test_old_sync_payload_without_group_length_still_loads(tmp_path: Path):
    store = Store(tmp_path / "progress.sqlite")
    store._write_json(
        "settings",
        {"char_wpm": 18, "eff_wpm": 12, "koch_unlocked": 6, "copy_lag": 2},
    )
    share = tmp_path / "share"
    share.mkdir()
    machines = share / "morse-trainer" / "machines"
    machines.mkdir(parents=True)
    (machines / "other.json").write_text(
        json.dumps(
            {
                "format": 1,
                "machine_id": "other-machine",
                "hostname": "laptop",
                "exported_at": "2026-11-28T20:00:00-05:00",
                "reset_at": None,
                "koch_unlocked": 6,
                "char_wpm": 18,
                "eff_wpm": 12,
                "prefs_updated_at": "2026-11-28T20:00:00-05:00",
                "sessions": [],
                "attempts": [],
            }
        ),
        encoding="utf-8",
    )
    report = synchronize(store, str(share))
    loaded = store.settings()
    assert loaded.group_length == 2
    assert loaded.copy_lag == 2
    assert loaded.koch_unlocked == 6
    assert report.imported_sessions == 0
    store.close()
