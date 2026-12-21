# SPDX-License-Identifier: GPL-3.0-or-later
"""Small painted pieces: the sidetone lamp and the mastery grid."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from morse_trainer.morse.code import KOCH_ORDER
from morse_trainer.storage.db import CharacterStat
from morse_trainer.ui.theme import mono_font

_CELL = {
    "locked": ("#222833", "#66707e", "#2c3340"),
    "empty": ("#2c3544", "#d5d8de", "#3d4858"),
    "low": ("#6b3034", "#ffe4e1", "#8a4448"),
    "mid": ("#6d5422", "#fff1cc", "#8a6c30"),
    "good": ("#1d5a44", "#e5fff4", "#2e7a5c"),
    "mastered": ("#f0a202", "#1c1404", "#ffd27a"),
}


def mastery_state(unlocked: bool, stat: CharacterStat | None) -> str:
    if not unlocked:
        return "locked"
    if stat is None or stat.attempts < 3:
        return "empty"
    accuracy = stat.recent_accuracy if stat.recent else stat.overall_accuracy
    if accuracy is None:
        return "empty"
    if accuracy < 0.70:
        return "low"
    if accuracy < 0.90:
        return "mid"
    median = stat.median_latency
    if accuracy >= 0.97 and stat.attempts >= 8 and (median is None or median <= 1.0):
        return "mastered"
    return "good"


def _tooltip(char: str, unlocked: bool, stat: CharacterStat | None) -> str:
    note = ""
    if char == "=":
        note = " BT, the break."
    if not unlocked:
        return f"{char} is not in the lesson yet.{note}"
    if stat is None or stat.attempts == 0:
        return f"{char} — no copies yet.{note}"
    recent = stat.recent_accuracy
    recent_text = f"{recent * 100:.0f}%" if recent is not None else "—"
    overall = stat.overall_accuracy
    overall_text = f"{overall * 100:.0f}%" if overall is not None else "—"
    if stat.median_latency is None:
        speed = "no timing yet"
    else:
        speed = f"{stat.median_latency * 1000:.0f} ms"
    return (
        f"{char} — recent {recent_text} over {len(stat.recent) or stat.attempts}, "
        f"overall {overall_text}, {speed}.{note}"
    )


class SidetoneLamp(QWidget):
    """A round indicator that follows the tone, the way a sidetone lamp does."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._on = False
        self.setFixedSize(156, 156)

    def set_on(self, on: bool) -> None:
        if self._on != on:
            self._on = on
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 — Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = self.rect().adjusted(8, 8, -8, -8)
        center = bounds.center()
        bezel = QRadialGradient(center, bounds.width() / 2)
        bezel.setColorAt(0.72, QColor("#3a3120" if self._on else "#2a3140"))
        bezel.setColorAt(1.0, QColor("#1a1e28"))
        painter.setBrush(bezel)
        painter.setPen(QColor("#4a4030" if self._on else "#313846"))
        painter.drawEllipse(bounds)

        core = bounds.adjusted(28, 28, -28, -28)
        glow = QRadialGradient(core.center(), core.width() / 2)
        if self._on:
            glow.setColorAt(0.0, QColor("#fff1c2"))
            glow.setColorAt(0.45, QColor("#f0a202"))
            glow.setColorAt(1.0, QColor("#a86b08"))
        else:
            glow.setColorAt(0.0, QColor("#3a4254"))
            glow.setColorAt(1.0, QColor("#232833"))
        painter.setBrush(glow)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(core)


class MasteryGrid(QWidget):
    """Color-coded Koch characters. Gold is mastered, red still needs work."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cells: dict[str, QLabel] = {}
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(6)
        layout.setVerticalSpacing(6)
        columns = 14
        for index, char in enumerate(KOCH_ORDER):
            label = QLabel(char)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setFixedSize(36, 32)
            label.setFont(mono_font(12, bold=True))
            self._cells[char] = label
            layout.addWidget(label, index // columns, index % columns)
        layout.setRowStretch(layout.rowCount(), 1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.set_stats(2, {})

    def set_stats(self, unlocked: int, stats: dict[str, CharacterStat]) -> None:
        open_chars = set(KOCH_ORDER[:unlocked])
        for char, label in self._cells.items():
            stat = stats.get(char)
            state = mastery_state(char in open_chars, stat)
            fill, ink, border = _CELL[state]
            label.setStyleSheet(
                f"background:{fill}; color:{ink}; border:1px solid {border};"
                "border-radius:7px; font-weight:600;"
            )
            label.setToolTip(_tooltip(char, char in open_chars, stat))


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 16, 18, 16)
        self.body.setSpacing(10)
