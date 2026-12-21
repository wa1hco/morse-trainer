# SPDX-License-Identifier: GPL-3.0-or-later
"""SQLite progress. The file is created on first launch; nothing to configure.

The database stays on this computer. Sharing with another computer is done
by exporting JSON files, never by opening this file on a network drive.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows has no fcntl; a same-process set still blocks a second copy.
    fcntl = None  # type: ignore[assignment]

from morse_trainer.adaptive.selector import CharMemory, is_confusable_pair
from morse_trainer.model import (
    AttemptRecord,
    Profile,
    Settings,
    clean_settings,
)
from morse_trainer.morse.code import MORSE
from morse_trainer.paths import data_dir
from morse_trainer.scoring.score import level_for_xp, qualifies_for_streak, update_streak

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS character_stats (
    char TEXT PRIMARY KEY,
    attempts INTEGER NOT NULL,
    correct INTEGER NOT NULL,
    latency_sum_s REAL NOT NULL,
    latency_n INTEGER NOT NULL,
    confusions INTEGER NOT NULL,
    recent_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started TEXT NOT NULL,
    ended TEXT,
    mode TEXT NOT NULL,
    char_wpm INTEGER NOT NULL,
    eff_wpm INTEGER NOT NULL,
    answered INTEGER NOT NULL DEFAULT 0,
    correct INTEGER NOT NULL DEFAULT 0,
    score INTEGER NOT NULL DEFAULT 0,
    best_combo INTEGER NOT NULL DEFAULT 0,
    uid TEXT,
    origin TEXT,
    after_koch INTEGER,
    after_char_wpm INTEGER,
    after_eff_wpm INTEGER
);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER,
    char TEXT NOT NULL,
    response TEXT,
    correct INTEGER NOT NULL,
    latency_ms INTEGER,
    created TEXT NOT NULL,
    uid TEXT,
    session_uid TEXT
);
"""

# One process may hold each database. A second open in this process is refused
# even where file locks would otherwise allow it.
_PROCESS_LOCKS: set[str] = set()


@dataclass(frozen=True)
class CharacterStat:
    char: str
    attempts: int
    correct: int
    latency_sum_s: float
    latency_n: int
    confusions: int
    recent: tuple[tuple[bool, float | None], ...]

    @property
    def recent_accuracy(self) -> float | None:
        if not self.recent:
            return None
        return sum(1 for ok, _lat in self.recent if ok) / len(self.recent)

    @property
    def overall_accuracy(self) -> float | None:
        if self.attempts <= 0:
            return None
        return self.correct / self.attempts

    @property
    def median_latency(self) -> float | None:
        latencies = sorted(lat for ok, lat in self.recent if ok and lat is not None)
        if not latencies:
            return None
        mid = len(latencies) // 2
        if len(latencies) % 2:
            return float(latencies[mid])
        return (latencies[mid - 1] + latencies[mid]) / 2.0


@dataclass(frozen=True)
class SessionRow:
    id: int
    started: str
    mode: str
    char_wpm: int
    eff_wpm: int
    answered: int
    correct: int
    score: int

    @property
    def accuracy(self) -> float:
        if self.answered <= 0:
            return 0.0
        return self.correct / self.answered


class Store:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (data_dir() / "progress.sqlite")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock_fd: int | None = None
        self._lock_key = str(self.path.resolve())
        self.writable = self._acquire_lock()
        if self.writable:
            self.conn = sqlite3.connect(self.path)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA foreign_keys = ON")
            self._init()
        else:
            # Path.as_uri() is required on Windows, where a raw "file:C:\..." URI fails.
            self.conn = sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)
            self.conn.row_factory = sqlite3.Row

    def close(self) -> None:
        self.conn.close()
        if self._lock_fd is None:
            return
        if fcntl is not None:
            try:
                fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
            except OSError:
                pass
        os.close(self._lock_fd)
        _PROCESS_LOCKS.discard(self._lock_key)
        self._lock_fd = None
        self.writable = False

    def _acquire_lock(self) -> bool:
        if self._lock_key in _PROCESS_LOCKS:
            return False
        lock_path = self.path.with_name(self.path.name + ".lock")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
        if fcntl is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(fd)
                return False
        _PROCESS_LOCKS.add(self._lock_key)
        self._lock_fd = fd
        return True

    def _init(self) -> None:
        self.conn.executescript(_SCHEMA)
        self._migrate()
        if self._get_meta("settings") is None:
            self.save_settings(Settings())
        if self._get_meta("profile") is None:
            self.save_profile(Profile())
        self._ensure_machine_id()
        self.conn.commit()

    def _migrate(self) -> None:
        """Add sync columns to a database created by an older version."""
        self._add_columns(
            "sessions",
            {
                "uid": "TEXT",
                "origin": "TEXT",
                "after_koch": "INTEGER",
                "after_char_wpm": "INTEGER",
                "after_eff_wpm": "INTEGER",
            },
        )
        self._add_columns("attempts", {"uid": "TEXT", "session_uid": "TEXT"})
        origin = self._ensure_machine_id()
        missing = self.conn.execute(
            "SELECT id FROM sessions WHERE uid IS NULL OR uid = ''"
        ).fetchall()
        for row in missing:
            self.conn.execute(
                "UPDATE sessions SET uid = ?, origin = COALESCE(origin, ?) WHERE id = ?",
                (str(uuid.uuid4()), origin, row["id"]),
            )
        self.conn.execute(
            """
            UPDATE attempts
            SET session_uid = (
                SELECT uid FROM sessions WHERE sessions.id = attempts.session_id
            )
            WHERE (session_uid IS NULL OR session_uid = '')
              AND session_id IS NOT NULL
            """
        )
        missing_attempts = self.conn.execute(
            "SELECT id FROM attempts WHERE uid IS NULL OR uid = ''"
        ).fetchall()
        for row in missing_attempts:
            self.conn.execute(
                "UPDATE attempts SET uid = ? WHERE id = ?",
                (str(uuid.uuid4()), row["id"]),
            )
        self.conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS sessions_uid ON sessions(uid)")
        self.conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS attempts_uid ON attempts(uid)")

    def _add_columns(self, table: str, columns: dict[str, str]) -> None:
        existing = {row[1] for row in self.conn.execute(f"PRAGMA table_info({table})")}
        for name, declaration in columns.items():
            if name not in existing:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")

    def machine_id(self) -> str:
        return self._ensure_machine_id()

    def _ensure_machine_id(self) -> str:
        current = self._get_meta("machine_id")
        if current:
            return current
        created = str(uuid.uuid4())
        self._set_meta("machine_id", created)
        return created

    def settings(self) -> Settings:
        return clean_settings(Settings.from_json(self._read_json("settings")))

    def save_settings(self, settings: Settings) -> None:
        if not self.writable:
            return
        previous = self.settings()
        cleaned = clean_settings(settings)
        self._write_json("settings", cleaned.to_json())
        changed = (
            previous.koch_unlocked != cleaned.koch_unlocked
            or previous.char_wpm != cleaned.char_wpm
            or previous.eff_wpm != cleaned.eff_wpm
        )
        if changed:
            self._set_meta("prefs_updated_at", _now())

    def profile(self) -> Profile:
        return Profile.from_json(self._read_json("profile"))

    def save_profile(self, profile: Profile) -> None:
        if not self.writable:
            return
        self._write_json("profile", profile.to_json())

    def character_stats(self) -> dict[str, CharacterStat]:
        rows = self.conn.execute("SELECT * FROM character_stats").fetchall()
        stats: dict[str, CharacterStat] = {}
        for row in rows:
            stats[row["char"]] = _stat_from_row(row)
        return stats

    def memories(self) -> dict[str, CharMemory]:
        memories: dict[str, CharMemory] = {}
        for char, stat in self.character_stats().items():
            memories[char] = CharMemory(stat.recent, stat.confusions)
        return memories

    def begin_session(self, mode: str, char_wpm: int, eff_wpm: int) -> int:
        if not self.writable:
            raise RuntimeError("Morse Trainer is already open on this computer.")
        now = _now()
        cur = self.conn.execute(
            """
            INSERT INTO sessions (started, mode, char_wpm, eff_wpm, uid, origin)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (now, mode, int(char_wpm), int(eff_wpm), str(uuid.uuid4()), self.machine_id()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def record_attempt(self, session_id: int | None, attempt: AttemptRecord) -> None:
        if not self.writable:
            return
        latency_ms = None if attempt.latency_s is None else int(round(attempt.latency_s * 1000))
        self.conn.execute(
            """
            INSERT INTO attempts
                (session_id, char, response, correct, latency_ms, created, uid, session_uid)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                attempt.char,
                attempt.response,
                1 if attempt.correct else 0,
                latency_ms,
                _now(),
                str(uuid.uuid4()),
                self._session_uid(session_id),
            ),
        )
        confused = (not attempt.correct) and is_confusable_pair(attempt.char, attempt.response)
        if attempt.char in MORSE:
            self._update_character(attempt, confused)
        self.conn.commit()

    def finish_session(
        self,
        session_id: int,
        *,
        answered: int,
        correct: int,
        score: int,
        best_combo: int,
        decision_unlocked: int | None = None,
        decision_char_wpm: int | None = None,
        decision_eff_wpm: int | None = None,
        decision_group_length: int | None = None,
        today: date | None = None,
    ) -> Profile:
        self.conn.execute(
            """
            UPDATE sessions
            SET ended = ?, answered = ?, correct = ?, score = ?, best_combo = ?
            WHERE id = ?
            """,
            (_now(), answered, correct, score, best_combo, session_id),
        )
        profile = self.profile()
        today = today or date.today()
        streak, last = update_streak(
            profile.last_practice_date,
            today,
            profile.streak,
            qualifies_for_streak(answered),
        )
        profile.streak = streak
        profile.last_practice_date = last
        profile.xp += max(0, score)
        profile.level = level_for_xp(profile.xp)
        profile.best_score = max(profile.best_score, score)
        profile.best_combo = max(profile.best_combo, best_combo)
        profile.longest_streak = max(profile.longest_streak, profile.streak)
        if answered >= 10 and correct / answered >= 0.90 if answered else False:
            row = self.conn.execute(
                "SELECT char_wpm, eff_wpm FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
            if row is not None:
                profile.best_char_wpm = max(profile.best_char_wpm, int(row["char_wpm"]))
                profile.best_eff_wpm = max(profile.best_eff_wpm, int(row["eff_wpm"]))
        self.save_profile(profile)
        if decision_unlocked is not None:
            settings = self.settings()
            settings.koch_unlocked = decision_unlocked
            if decision_char_wpm is not None:
                settings.char_wpm = decision_char_wpm
            if decision_eff_wpm is not None:
                settings.eff_wpm = decision_eff_wpm
            if decision_group_length is not None:
                settings.group_length = decision_group_length
            self.save_settings(settings)
        current = self.settings()
        self.conn.execute(
            """
            UPDATE sessions
            SET after_koch = ?, after_char_wpm = ?, after_eff_wpm = ?
            WHERE id = ?
            """,
            (current.koch_unlocked, current.char_wpm, current.eff_wpm, session_id),
        )
        self.conn.commit()
        return self.profile()

    def delete_session(self, session_id: int) -> None:
        self.conn.execute("DELETE FROM attempts WHERE session_id = ?", (session_id,))
        self.conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        self.conn.commit()

    def recent_sessions(self, limit: int = 8) -> list[SessionRow]:
        rows = self.conn.execute(
            """
            SELECT id, started, mode, char_wpm, eff_wpm, answered, correct, score
            FROM sessions
            WHERE ended IS NOT NULL AND answered > 0
            ORDER BY ended DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            SessionRow(
                id=int(row["id"]),
                started=row["started"],
                mode=row["mode"],
                char_wpm=int(row["char_wpm"]),
                eff_wpm=int(row["eff_wpm"]),
                answered=int(row["answered"]),
                correct=int(row["correct"]),
                score=int(row["score"]),
            )
            for row in rows
        ]

    def reset_progress(self) -> None:
        """Clear scores and lesson history. Tone settings stay."""
        settings = self.settings()
        fresh = Settings()
        fresh.station_call = settings.station_call
        fresh.pitch_hz = settings.pitch_hz
        fresh.volume = settings.volume
        fresh.ramp_ms = settings.ramp_ms
        fresh.device = settings.device
        fresh.device_name = settings.device_name
        fresh.speed_ceiling = settings.speed_ceiling
        fresh.mastery_threshold = settings.mastery_threshold
        fresh.copy_lag = settings.copy_lag
        fresh.session_size = settings.session_size
        fresh.group_length = settings.group_length
        fresh.auto_group_length = settings.auto_group_length
        fresh.auto_koch = settings.auto_koch
        fresh.auto_speed = settings.auto_speed
        fresh.has_seen_welcome = True
        fresh.sync_folder = settings.sync_folder
        self._set_meta("reset_at", _now())
        self.conn.execute("DELETE FROM attempts")
        self.conn.execute("DELETE FROM sessions")
        self.conn.execute("DELETE FROM character_stats")
        self.save_settings(fresh)
        self.save_profile(Profile())
        self.conn.commit()

    def _update_character(self, attempt: AttemptRecord, confused: bool) -> None:
        row = self.conn.execute(
            "SELECT * FROM character_stats WHERE char = ?",
            (attempt.char,),
        ).fetchone()
        if row is None:
            stat = CharacterStat(attempt.char, 0, 0, 0.0, 0, 0, ())
        else:
            stat = _stat_from_row(row)
        attempts = stat.attempts + 1
        correct = stat.correct + (1 if attempt.correct else 0)
        latency_sum = stat.latency_sum_s
        latency_n = stat.latency_n
        if attempt.correct and attempt.latency_s is not None:
            latency_sum += attempt.latency_s
            latency_n += 1
        confusions = stat.confusions + (1 if confused else 0)
        recent_list = list(stat.recent) + [(attempt.correct, attempt.latency_s)]
        recent_list = recent_list[-30:]
        payload = [[1 if ok else 0, lat] for ok, lat in recent_list]
        self.conn.execute(
            """
            INSERT INTO character_stats
                (char, attempts, correct, latency_sum_s, latency_n, confusions, recent_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(char) DO UPDATE SET
                attempts = excluded.attempts,
                correct = excluded.correct,
                latency_sum_s = excluded.latency_sum_s,
                latency_n = excluded.latency_n,
                confusions = excluded.confusions,
                recent_json = excluded.recent_json
            """,
            (
                attempt.char,
                attempts,
                correct,
                latency_sum,
                latency_n,
                confusions,
                json.dumps(payload),
            ),
        )

    def _read_json(self, key: str) -> dict | None:
        raw = self._get_meta(key)
        if raw is None:
            return None
        try:
            loaded = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return loaded if isinstance(loaded, dict) else None

    def _write_json(self, key: str, payload: dict) -> None:
        self.conn.execute(
            """
            INSERT INTO meta (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, json.dumps(payload)),
        )
        self.conn.commit()

    def _get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        return str(row["value"])

    def _set_meta(self, key: str, value: str) -> None:
        self.conn.execute(
            """
            INSERT INTO meta (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
        self.conn.commit()

    def _session_uid(self, session_id: int | None) -> str | None:
        if session_id is None:
            return None
        row = self.conn.execute(
            "SELECT uid FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if row is None or not row["uid"]:
            return None
        return str(row["uid"])

    def finished_counts(self) -> tuple[int, int]:
        sessions = self.conn.execute(
            "SELECT COUNT(*) FROM sessions WHERE ended IS NOT NULL"
        ).fetchone()[0]
        attempts = self.conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
        return int(sessions), int(attempts)

    def export_rows(self) -> tuple[list[dict], list[dict]]:
        """Finished sessions that started on this computer, and their attempts."""
        origin = self.machine_id()
        sessions = [
            _session_dict(row)
            for row in self.conn.execute(
                """
                SELECT uid, origin, started, ended, mode, char_wpm, eff_wpm,
                       answered, correct, score, best_combo,
                       after_koch, after_char_wpm, after_eff_wpm
                FROM sessions
                WHERE origin = ? AND ended IS NOT NULL AND uid IS NOT NULL
                ORDER BY started, uid
                """,
                (origin,),
            )
        ]
        attempts = [
            _attempt_dict(row)
            for row in self.conn.execute(
                """
                SELECT a.uid, a.session_uid, a.char, a.response, a.correct,
                       a.latency_ms, a.created
                FROM attempts AS a
                JOIN sessions AS s ON s.uid = a.session_uid
                WHERE s.origin = ? AND s.ended IS NOT NULL AND a.uid IS NOT NULL
                ORDER BY a.created, a.uid
                """,
                (origin,),
            )
        ]
        return sessions, attempts

    def history_rows(self) -> tuple[list[dict], list[dict]]:
        sessions = [
            _session_dict(row)
            for row in self.conn.execute(
                """
                SELECT uid, origin, started, ended, mode, char_wpm, eff_wpm,
                       answered, correct, score, best_combo,
                       after_koch, after_char_wpm, after_eff_wpm
                FROM sessions
                WHERE ended IS NOT NULL AND uid IS NOT NULL
                ORDER BY ended, uid
                """
            )
        ]
        attempts = [
            _attempt_dict(row)
            for row in self.conn.execute(
                """
                SELECT uid, session_uid, char, response, correct, latency_ms, created
                FROM attempts
                WHERE uid IS NOT NULL
                ORDER BY created, uid
                """
            )
        ]
        return sessions, attempts

    def insert_remote_session(self, session: dict) -> bool:
        uid = str(session.get("uid") or "")
        if not uid:
            return False
        cur = self.conn.execute(
            """
            INSERT OR IGNORE INTO sessions (
                uid, origin, started, ended, mode, char_wpm, eff_wpm,
                answered, correct, score, best_combo,
                after_koch, after_char_wpm, after_eff_wpm
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uid,
                session.get("origin") or "",
                session.get("started") or "",
                session.get("ended"),
                session.get("mode") or "instant",
                int(session.get("char_wpm") or 20),
                int(session.get("eff_wpm") or 12),
                int(session.get("answered") or 0),
                int(session.get("correct") or 0),
                int(session.get("score") or 0),
                int(session.get("best_combo") or 0),
                session.get("after_koch"),
                session.get("after_char_wpm"),
                session.get("after_eff_wpm"),
            ),
        )
        return cur.rowcount == 1

    def insert_remote_attempt(self, attempt: dict) -> bool:
        uid = str(attempt.get("uid") or "")
        if not uid:
            return False
        session_uid = attempt.get("session_uid") or None
        session_id = None
        if session_uid:
            row = self.conn.execute(
                "SELECT id FROM sessions WHERE uid = ?",
                (session_uid,),
            ).fetchone()
            if row is not None:
                session_id = int(row["id"])
        cur = self.conn.execute(
            """
            INSERT OR IGNORE INTO attempts (
                session_id, char, response, correct, latency_ms, created, uid, session_uid
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                str(attempt.get("char") or ""),
                str(attempt.get("response") or ""),
                1 if attempt.get("correct") else 0,
                attempt.get("latency_ms"),
                attempt.get("created") or "",
                uid,
                session_uid,
            ),
        )
        return cur.rowcount == 1

    def drop_reset_history(self, origin: str, reset_at: str) -> None:
        self.conn.execute(
            """
            DELETE FROM attempts
            WHERE session_uid IN (
                SELECT uid FROM sessions WHERE origin = ? AND started < ?
            )
            """,
            (origin, reset_at),
        )
        self.conn.execute(
            "DELETE FROM sessions WHERE origin = ? AND started < ?",
            (origin, reset_at),
        )

    def replace_character_stats(self, stats: list[CharacterStat]) -> None:
        self.conn.execute("DELETE FROM character_stats")
        for stat in stats:
            payload = [[1 if ok else 0, lat] for ok, lat in stat.recent]
            self.conn.execute(
                """
                INSERT INTO character_stats
                    (char, attempts, correct, latency_sum_s, latency_n, confusions, recent_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    stat.char,
                    stat.attempts,
                    stat.correct,
                    stat.latency_sum_s,
                    stat.latency_n,
                    stat.confusions,
                    json.dumps(payload),
                ),
            )
        self.conn.commit()


def _stat_from_row(row: sqlite3.Row) -> CharacterStat:
    try:
        raw = json.loads(row["recent_json"])
    except (json.JSONDecodeError, TypeError):
        raw = []
    recent: list[tuple[bool, float | None]] = []
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, (list, tuple)) or not item:
                continue
            ok = bool(item[0])
            lat = item[1] if len(item) > 1 else None
            recent.append((ok, None if lat is None else float(lat)))
    return CharacterStat(
        char=row["char"],
        attempts=int(row["attempts"]),
        correct=int(row["correct"]),
        latency_sum_s=float(row["latency_sum_s"]),
        latency_n=int(row["latency_n"]),
        confusions=int(row["confusions"]),
        recent=tuple(recent),
    )


def _session_dict(row: sqlite3.Row) -> dict:
    return {
        "uid": row["uid"],
        "origin": row["origin"],
        "started": row["started"],
        "ended": row["ended"],
        "mode": row["mode"],
        "char_wpm": int(row["char_wpm"]),
        "eff_wpm": int(row["eff_wpm"]),
        "answered": int(row["answered"]),
        "correct": int(row["correct"]),
        "score": int(row["score"]),
        "best_combo": int(row["best_combo"]),
        "after_koch": row["after_koch"],
        "after_char_wpm": row["after_char_wpm"],
        "after_eff_wpm": row["after_eff_wpm"],
    }


def _attempt_dict(row: sqlite3.Row) -> dict:
    return {
        "uid": row["uid"],
        "session_uid": row["session_uid"],
        "char": row["char"],
        "response": row["response"],
        "correct": bool(row["correct"]),
        "latency_ms": row["latency_ms"],
        "created": row["created"],
    }


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
