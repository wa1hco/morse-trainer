# SPDX-License-Identifier: GPL-3.0-or-later
"""Levels, streaks, and the character grid."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget

from morse_trainer.scoring.score import level_title, xp_progress
from morse_trainer.storage.db import Store
from morse_trainer.ui.theme import mono_font
from morse_trainer.ui.widgets import MasteryGrid

_MODE_NAMES = {
    "instant": "Instant",
    "groups": "Groups",
    "words": "Calls",
    "copy_behind": "Copy behind",
    "assessment": "Listening check",
}


class ProgressPage(QWidget):
    def __init__(self, store: Store) -> None:
        super().__init__()
        self.store = store
        self._build()
        self.reload()

    def reload(self) -> None:
        profile = self.store.profile()
        settings = self.store.settings()
        level, into, span = xp_progress(profile.xp)
        self.level_value.setText(f"{level} · {level_title(level)}")
        self.xp_bar.setMaximum(max(1, span))
        self.xp_bar.setValue(into)
        self.xp_caption.setText(f"{into} / {span} XP to the next level")
        self.streak_value.setText(_streak_text(profile, date.today()))
        self.best_score.setText(str(profile.best_score) if profile.best_score else "—")
        if profile.best_char_wpm:
            self.best_speed.setText(f"{profile.best_char_wpm} / {profile.best_eff_wpm}")
        else:
            self.best_speed.setText("—")
        self.combo_value.setText(str(profile.best_combo) if profile.best_combo else "—")
        self.grid.set_stats(settings.koch_unlocked, self.store.character_stats())
        sessions = self.store.recent_sessions()
        if not sessions:
            self.sessions.setText("No sessions yet. Finish a drill and they will be listed here.")
            return
        lines = []
        for row in sessions:
            when = _short_when(row.started)
            name = _MODE_NAMES.get(row.mode, row.mode)
            percent = round(row.accuracy * 100)
            lines.append(
                f"{when}   {name}   {row.char_wpm}/{row.eff_wpm} WPM   "
                f"{percent}%   {row.score} pts"
            )
        self.sessions.setText("\n".join(lines))

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(12)

        tiles = QHBoxLayout()
        self.level_value = _tile(tiles, "Level")
        self.streak_value = _tile(tiles, "Streak")
        self.best_score = _tile(tiles, "Best score")
        self.best_speed = _tile(tiles, "Best speed")
        self.combo_value = _tile(tiles, "Best run")
        root.addLayout(tiles)

        xp_card = QFrame()
        xp_card.setObjectName("card")
        xp_layout = QVBoxLayout(xp_card)
        self.xp_caption = QLabel("")
        self.xp_caption.setObjectName("muted")
        self.xp_bar = QProgressBar()
        self.xp_bar.setTextVisible(False)
        self.xp_bar.setFixedHeight(10)
        self.xp_bar.setStyleSheet(
            "QProgressBar { background:#313846; border:none; border-radius:5px; }"
            "QProgressBar::chunk { background:#f0a202; border-radius:5px; }"
        )
        note = QLabel(
            "Correct characters earn points for speed, a quick answer, and a run of hits. "
            "Misses score nothing and break the run. They never subtract."
        )
        note.setWordWrap(True)
        note.setObjectName("muted")
        xp_layout.addWidget(self.xp_caption)
        xp_layout.addWidget(self.xp_bar)
        xp_layout.addWidget(note)
        root.addWidget(xp_card)

        grid_card = QFrame()
        grid_card.setObjectName("card")
        grid_layout = QVBoxLayout(grid_card)
        caption = QLabel("CHARACTERS")
        caption.setObjectName("section")
        legend = QLabel("Dim is still locked. Red needs work, green is solid, gold is mastered.")
        legend.setObjectName("muted")
        self.grid = MasteryGrid()
        grid_layout.addWidget(caption)
        grid_layout.addWidget(legend)
        grid_layout.addWidget(self.grid)
        root.addWidget(grid_card)

        log_card = QFrame()
        log_card.setObjectName("card")
        log_layout = QVBoxLayout(log_card)
        log_caption = QLabel("RECENT SESSIONS")
        log_caption.setObjectName("section")
        self.sessions = QLabel("")
        self.sessions.setFont(mono_font(12))
        self.sessions.setWordWrap(True)
        self.sessions.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        log_layout.addWidget(log_caption)
        log_layout.addWidget(self.sessions)
        root.addWidget(log_card)
        root.addStretch(1)


def _tile(layout: QHBoxLayout, caption: str) -> QLabel:
    card = QFrame()
    card.setObjectName("card")
    box = QVBoxLayout(card)
    box.setContentsMargins(12, 10, 12, 10)
    cap = QLabel(caption.upper())
    cap.setObjectName("section")
    value = QLabel("—")
    value.setFont(mono_font(15, bold=True))
    value.setWordWrap(True)
    box.addWidget(cap)
    box.addWidget(value)
    layout.addWidget(card)
    return value


def _streak_text(profile, today: date) -> str:
    if not profile.last_practice_date or profile.streak <= 0:
        return "No streak yet"
    try:
        last = date.fromisoformat(profile.last_practice_date)
    except ValueError:
        return "No streak yet"
    if last == today:
        return f"{profile.streak}-day streak"
    if last == today - timedelta(days=1):
        return f"{profile.streak}-day · keep it today"
    return "Ready to start again"


def _short_when(stamp: str) -> str:
    try:
        parsed = datetime.fromisoformat(stamp)
    except ValueError:
        return stamp[:16]
    return parsed.strftime("%b %d  %H:%M")
