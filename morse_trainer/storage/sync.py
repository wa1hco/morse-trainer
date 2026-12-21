# SPDX-License-Identifier: GPL-3.0-or-later
"""Share progress through a folder without putting the database on the share.

Each computer keeps its own SQLite file. It writes one JSON document for
itself into the sync folder and reads the documents written by the others.
A half-written file is ignored. Writing uses a temporary name and then
rename, so a reader sees the previous file or the finished one.
"""

from __future__ import annotations

import json
import os
import socket
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from morse_trainer.adaptive.selector import is_confusable_pair
from morse_trainer.model import Profile, Settings
from morse_trainer.morse.code import KOCH_ORDER, MORSE
from morse_trainer.scoring.score import level_for_xp
from morse_trainer.storage.db import CharacterStat, Store, _now

FORMAT = 1
SYNC_DIRNAME = "morse-trainer"
UNAVAILABLE = "Sync folder is not available. This computer will catch up when it is."
SYNCED = "Synced."
ALREADY_OPEN = "Morse Trainer is already open on this computer."


@dataclass(frozen=True)
class SyncReport:
    available: bool
    status: str
    imported_sessions: int = 0
    imported_attempts: int = 0


def synchronize(store: Store, folder: str | None) -> SyncReport:
    """Import other computers, rebuild totals, then export this computer."""
    if not store.writable:
        return SyncReport(False, ALREADY_OPEN)
    if not folder:
        return SyncReport(True, "")
    root = Path(folder)
    try:
        if not root.is_dir():
            return SyncReport(False, UNAVAILABLE)
        os.listdir(root)
        machines = root / SYNC_DIRNAME / "machines"
        machines.mkdir(parents=True, exist_ok=True)
    except OSError:
        return SyncReport(False, UNAVAILABLE)
    try:
        payloads = read_machine_files(machines)
        imported_sessions, imported_attempts = import_payloads(store, payloads)
        rebuild(store, payloads)
        export_machine(store, machines)
    except OSError:
        return SyncReport(False, UNAVAILABLE)
    if imported_sessions:
        noun = "session" if imported_sessions == 1 else "sessions"
        status = f"Synced. Brought in {imported_sessions} {noun} from the other computer."
    else:
        status = SYNCED
    return SyncReport(True, status, imported_sessions, imported_attempts)


def read_machine_files(machines: Path) -> list[dict]:
    found: list[dict] = []
    if not machines.is_dir():
        return found
    for path in sorted(machines.glob("*.json")):
        if not path.is_file() or path.name.endswith(".tmp"):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("format") == FORMAT and data.get("machine_id"):
            found.append(data)
    return found


def import_payloads(store: Store, payloads: list[dict]) -> tuple[int, int]:
    resets = _reset_marks(store, payloads)
    for origin, stamp in resets.items():
        store.drop_reset_history(origin, stamp)
    blocked: set[str] = set()
    for payload in payloads:
        for session in payload.get("sessions") or []:
            if isinstance(session, dict) and session.get("uid") and _blocked(session, resets):
                blocked.add(str(session["uid"]))
    sessions = 0
    attempts = 0
    for payload in payloads:
        for session in payload.get("sessions") or []:
            if not isinstance(session, dict) or _blocked(session, resets):
                continue
            if store.insert_remote_session(session):
                sessions += 1
        for attempt in payload.get("attempts") or []:
            if not isinstance(attempt, dict):
                continue
            if str(attempt.get("session_uid") or "") in blocked:
                continue
            if store.insert_remote_attempt(attempt):
                attempts += 1
    store.conn.commit()
    return sessions, attempts


def rebuild(store: Store, payloads: list[dict]) -> None:
    """XP, streak, character totals, and the lesson come from the whole history."""
    sessions, attempts = store.history_rows()
    previous = store.profile()
    store.save_profile(profile_from_history(sessions, previous))
    store.replace_character_stats(stats_from_attempts(attempts))
    settings = store.settings()
    koch, char_wpm, eff_wpm = merged_training(
        settings,
        store._get_meta("prefs_updated_at"),
        store.machine_id(),
        sessions,
        payloads,
    )
    if (settings.koch_unlocked, settings.char_wpm, settings.eff_wpm) != (koch, char_wpm, eff_wpm):
        settings.koch_unlocked = koch
        settings.char_wpm = char_wpm
        settings.eff_wpm = eff_wpm
        store.save_settings(settings)


def export_machine(store: Store, machines: Path) -> None:
    sessions, attempts = store.export_rows()
    settings = store.settings()
    document = {
        "format": FORMAT,
        "machine_id": store.machine_id(),
        "hostname": socket.gethostname(),
        "exported_at": _now(),
        "reset_at": store._get_meta("reset_at"),
        "koch_unlocked": settings.koch_unlocked,
        "char_wpm": settings.char_wpm,
        "eff_wpm": settings.eff_wpm,
        "prefs_updated_at": store._get_meta("prefs_updated_at") or "",
        "sessions": sessions,
        "attempts": attempts,
    }
    safe_id = "".join(ch for ch in store.machine_id() if ch.isalnum() or ch == "-")
    atomic_write_json(machines / f"{safe_id}.json", document)


def atomic_write_json(path: Path, payload: dict) -> None:
    """Write a finished file, then rename it into place."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    with temporary.open("w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    # os.replace overwrites the destination on Windows; os.rename does not.
    os.replace(temporary, path)


def profile_from_history(sessions: list[dict], previous: Profile) -> Profile:
    finished = [session for session in sessions if session.get("ended")]
    xp = sum(max(0, int(session.get("score") or 0)) for session in finished)
    streak, last, longest = streak_from_dates(practice_dates(finished))
    best_score = max((int(session.get("score") or 0) for session in finished), default=0)
    best_combo = max((int(session.get("best_combo") or 0) for session in finished), default=0)
    best_char = 0
    best_eff = 0
    for session in finished:
        answered = int(session.get("answered") or 0)
        if answered < 10:
            continue
        correct = int(session.get("correct") or 0)
        if correct / answered < 0.90:
            continue
        best_char = max(best_char, int(session.get("char_wpm") or 0))
        best_eff = max(best_eff, int(session.get("eff_wpm") or 0))
    return Profile(
        xp=xp,
        level=level_for_xp(xp),
        streak=streak,
        last_practice_date=last,
        best_score=best_score,
        best_char_wpm=best_char,
        best_eff_wpm=best_eff,
        best_combo=best_combo,
        longest_streak=longest,
        assessment_done=previous.assessment_done,
    )


def practice_dates(sessions: list[dict]) -> list[date]:
    found: list[date] = []
    for session in sessions:
        if int(session.get("answered") or 0) < 10:
            continue
        stamp = str(session.get("ended") or session.get("started") or "")
        try:
            found.append(date.fromisoformat(stamp[:10]))
        except ValueError:
            continue
    return found


def streak_from_dates(days: list[date]) -> tuple[int, str | None, int]:
    """Current run, the last practice day, and the longest run.

    The current run is the consecutive days that end on the latest day
    anyone practiced, on either computer.
    """
    ordered = sorted(set(days))
    if not ordered:
        return 0, None, 0
    runs: list[int] = []
    length = 1
    for previous, current in zip(ordered, ordered[1:]):
        if current == previous + timedelta(days=1):
            length += 1
        else:
            runs.append(length)
            length = 1
    runs.append(length)
    return runs[-1], ordered[-1].isoformat(), max(runs)


def stats_from_attempts(attempts: list[dict]) -> list[CharacterStat]:
    buckets: dict[str, list[tuple[bool, float | None, bool]]] = {}
    for attempt in attempts:
        char = str(attempt.get("char") or "")
        if char not in MORSE:
            continue
        correct = bool(attempt.get("correct"))
        latency_ms = attempt.get("latency_ms")
        latency_s = None if latency_ms is None else float(latency_ms) / 1000.0
        response = str(attempt.get("response") or "")
        confused = (not correct) and is_confusable_pair(char, response)
        buckets.setdefault(char, []).append((correct, latency_s, confused))
    stats: list[CharacterStat] = []
    for char, events in buckets.items():
        recent = tuple((ok, latency) for ok, latency, _confused in events[-30:])
        stats.append(
            CharacterStat(
                char=char,
                attempts=len(events),
                correct=sum(1 for ok, _latency, _confused in events if ok),
                latency_sum_s=sum(
                    latency for ok, latency, _confused in events if ok and latency is not None
                ),
                latency_n=sum(1 for ok, latency, _confused in events if ok and latency is not None),
                confusions=sum(1 for _ok, _latency, confused in events if confused),
                recent=recent,
            )
        )
    return stats


def merged_training(
    local: Settings,
    local_prefs_at: str | None,
    local_origin: str,
    sessions: list[dict],
    payloads: list[dict],
) -> tuple[int, int, int]:
    """Koch level never goes backwards. Speeds follow the newest decision."""
    koch = local.koch_unlocked
    speeds: list[tuple[str, int, int]] = []
    local_stamp = local_prefs_at or ""
    if not local_stamp:
        local_ended = [
            str(session.get("ended") or "")
            for session in sessions
            if session.get("origin") == local_origin and session.get("ended")
        ]
        local_stamp = max(local_ended, default="")
    if local_stamp:
        speeds.append((local_stamp, local.char_wpm, local.eff_wpm))
    for payload in payloads:
        try:
            koch = max(koch, int(payload.get("koch_unlocked") or 0))
        except (TypeError, ValueError):
            pass
        stamp = str(payload.get("prefs_updated_at") or "")
        if not stamp:
            continue
        try:
            speeds.append((stamp, int(payload["char_wpm"]), int(payload["eff_wpm"])))
        except (KeyError, TypeError, ValueError):
            continue
    for session in sessions:
        after_koch = session.get("after_koch")
        if after_koch is not None:
            try:
                koch = max(koch, int(after_koch))
            except (TypeError, ValueError):
                pass
        ended = str(session.get("ended") or "")
        if ended and session.get("after_char_wpm") is not None and session.get("after_eff_wpm") is not None:
            try:
                speeds.append((ended, int(session["after_char_wpm"]), int(session["after_eff_wpm"])))
            except (TypeError, ValueError):
                pass
    koch = max(2, min(len(KOCH_ORDER), koch))
    if not speeds:
        return koch, local.char_wpm, min(local.eff_wpm, local.char_wpm)
    _stamp, char_wpm, eff_wpm = max(speeds, key=lambda item: item[0])
    char_wpm = max(5, min(60, char_wpm))
    eff_wpm = max(5, min(char_wpm, eff_wpm))
    return koch, char_wpm, eff_wpm


def _reset_marks(store: Store, payloads: list[dict]) -> dict[str, str]:
    marks: dict[str, str] = {}
    local_reset = store._get_meta("reset_at")
    if local_reset:
        marks[store.machine_id()] = local_reset
    for payload in payloads:
        origin = str(payload.get("machine_id") or "")
        stamp = payload.get("reset_at")
        if not origin or not stamp:
            continue
        text = str(stamp)
        if origin not in marks or text > marks[origin]:
            marks[origin] = text
    return marks


def _blocked(session: dict, resets: dict[str, str]) -> bool:
    origin = str(session.get("origin") or "")
    stamp = resets.get(origin)
    started = str(session.get("started") or "")
    return bool(stamp and started and started < stamp)
