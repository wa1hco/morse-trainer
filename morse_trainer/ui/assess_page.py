# SPDX-License-Identifier: GPL-3.0-or-later
"""A short listening check that recommends a starting lesson and speed."""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from morse_trainer.adaptive.assessment import AssessmentRunner
from morse_trainer.audio.engine import TonePlayer
from morse_trainer.model import AttemptRecord
from morse_trainer.morse.code import normalize_char
from morse_trainer.scoring.score import points_for_answer
from morse_trainer.storage.db import Store
from morse_trainer.ui.theme import mono_font
from morse_trainer.ui.widgets import SidetoneLamp


class AssessmentPage(QWidget):
    hint_changed = Signal(str)
    busy_changed = Signal(bool)
    finished = Signal()
    progress_changed = Signal()

    def __init__(self, store: Store, player: TonePlayer) -> None:
        super().__init__()
        self.store = store
        self.player = player
        self.runner: AssessmentRunner | None = None
        self.session_id: int | None = None
        self.score = 0
        self.combo = 0
        self.answered = 0
        self.correct_n = 0
        self.best_combo = 0
        self._end_time: float | None = None
        self._waiting = False
        self._build()

    @property
    def capture_keys(self) -> bool:
        return self.runner is not None and self.runner.phase == "running" and not self._waiting

    @property
    def is_busy(self) -> bool:
        return self.runner is not None and self.runner.phase in ("running", "between")

    def reload(self) -> None:
        if self.runner is None:
            self._show_intro()

    def handle_key(self, event) -> bool:
        if not self.capture_keys or self.runner is None:
            return False
        if event.key() == Qt.Key.Key_Escape:
            self._leave()
            return True
        text = event.text()
        key = normalize_char(text) if text else None
        if key is None:
            return True
        self._answer(key)
        return True

    def on_audio_event(self, kind: str, _index: int) -> None:
        if kind == "tone_on":
            self.lamp.set_on(True)
        elif kind == "tone_off":
            self.lamp.set_on(False)

    def on_audio_finished(self) -> None:
        self.lamp.set_on(False)

    def on_audio_failed(self, message: str) -> None:
        self.banner.setText(message)
        self.banner.show()
        self._waiting = True

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        self.title = QLabel("Listening check")
        self.title.setObjectName("title")
        self.body = QLabel("")
        self.body.setWordWrap(True)
        self.body.setObjectName("muted")
        self.banner = QLabel("")
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(
            "background:#3a2426; color:#ffe4e1; border:1px solid #8a4448;"
            "border-radius:10px; padding:10px 12px;"
        )
        self.banner.hide()
        self.lamp = SidetoneLamp()
        self.heard = QLabel(" ")
        self.heard.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.heard.setFont(mono_font(36))
        self.round_label = QLabel("")
        self.round_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.round_label.setObjectName("status")
        buttons = QHBoxLayout()
        self.primary = QPushButton("Begin")
        self.primary.setObjectName("primary")
        self.primary.clicked.connect(self._primary)
        self.secondary = QPushButton("Back")
        self.secondary.clicked.connect(self._leave)
        buttons.addWidget(self.secondary)
        buttons.addWidget(self.primary)
        layout.addWidget(self.title)
        layout.addWidget(self.body)
        layout.addWidget(self.banner)
        lamp_row = QHBoxLayout()
        lamp_row.addStretch(1)
        lamp_row.addWidget(self.lamp)
        lamp_row.addStretch(1)
        layout.addLayout(lamp_row)
        layout.addWidget(self.round_label)
        layout.addWidget(self.heard)
        layout.addLayout(buttons)
        root.addWidget(card)
        self._show_intro()

    def _show_intro(self) -> None:
        self.runner = None
        self.lamp.set_on(False)
        self.heard.hide()
        self.round_label.hide()
        self.body.setText(
            "You'll hear single characters for a few short rounds. "
            "Type what you hear. Nothing is marked right or wrong until the end, "
            "and then Morse Trainer suggests a lesson and a speed."
        )
        self.primary.setText("Begin")
        self.primary.show()
        self.secondary.setText("Back")
        self.hint_changed.emit("Enter begins the listening check.")
        self.busy_changed.emit(False)

    def _primary(self) -> None:
        if self.runner is None:
            self._begin()
            return
        if self.runner.phase == "done":
            self._accept()

    def _begin(self) -> None:
        self.banner.hide()
        self.runner = AssessmentRunner()
        self.score = 0
        self.combo = 0
        self.best_combo = 0
        self.answered = 0
        self.correct_n = 0
        self.session_id = self.store.begin_session("assessment", 20, 10)
        self.heard.show()
        self.round_label.show()
        self.primary.hide()
        self.secondary.setText("Leave check")
        self.busy_changed.emit(True)
        self._start_round()

    def _start_round(self) -> None:
        if self.runner is None or self.runner.phase == "done":
            return
        self._waiting = False
        self.runner.begin_round()
        done = len(self.runner.rounds)
        self.round_label.setText(
            f"Round {done + 1} · {self.runner.char_wpm} WPM characters, "
            f"{self.runner.eff_wpm} WPM overall"
        )
        self.hint_changed.emit("Type what you hear. Esc leaves the check.")
        self._play_current()

    def _play_current(self) -> None:
        if self.runner is None:
            return
        char = self.runner.current_char()
        if char is None:
            return
        settings = self.store.settings()
        self.heard.setText(" ")
        ends = self.player.play_text(
            char,
            char_wpm=self.runner.char_wpm,
            eff_wpm=self.runner.eff_wpm,
            pitch_hz=settings.pitch_hz,
            volume=settings.volume,
            ramp_ms=settings.ramp_ms,
            device=settings.device,
            device_name=settings.device_name,
        )
        self._end_time = ends[0] if ends else None

    def _answer(self, key: str) -> None:
        assert self.runner is not None
        expected = self.runner.current_char() or ""
        when = time.perf_counter()
        latency = None if self._end_time is None else max(0.0, when - self._end_time)
        correct = key == expected
        points, self.combo = points_for_answer(correct, self.runner.char_wpm, latency, self.combo)
        self.best_combo = max(self.best_combo, self.combo)
        self.score += points
        self.answered += 1
        if correct:
            self.correct_n += 1
        if self.session_id is not None:
            self.store.record_attempt(
                self.session_id,
                AttemptRecord(expected, key, correct, latency, points),
            )
        self.heard.setText(key)
        previous = (self.runner.char_wpm, self.runner.eff_wpm)
        round_done = self.runner.answer(key)
        if not round_done:
            QTimer.singleShot(180, self._play_current)
            return
        self.player.stop()
        self.lamp.set_on(False)
        if self.runner.phase == "done":
            self._show_result()
            return
        self._waiting = True
        newer = (self.runner.char_wpm, self.runner.eff_wpm)
        if newer[1] > previous[1] or newer[0] > previous[0]:
            note = "Next round is a little quicker."
        elif newer[1] < previous[1] or newer[0] < previous[0]:
            note = "Next round eases the spacing."
        else:
            note = "Same pace, another set."
        self.round_label.setText(note)
        QTimer.singleShot(800, self._start_round)

    def _show_result(self) -> None:
        assert self.runner is not None
        plan = self.runner.recommendation()
        self._plan = plan
        weak = ", ".join(plan.weak_chars[:8]) if plan.weak_chars else "none standing out"
        self.body.setText(f"{plan.summary}\n\nCharacters to keep an eye on: {weak}.")
        self.round_label.setText("That's the check")
        self.heard.hide()
        self.primary.setText("Use this plan")
        self.primary.show()
        self.secondary.setText("Keep my current settings")
        self.hint_changed.emit("Use this plan, or keep the speeds you already had.")
        self.busy_changed.emit(False)

    def _accept(self) -> None:
        plan = getattr(self, "_plan", None)
        if plan is not None:
            settings = self.store.settings()
            settings.koch_unlocked = plan.unlocked_count
            settings.char_wpm = plan.char_wpm
            settings.eff_wpm = min(plan.eff_wpm, plan.char_wpm)
            settings.has_seen_welcome = True
            self.store.save_settings(settings)
        self._finish(mark_done=True)
        self.finished.emit()

    def _leave(self) -> None:
        if self.runner is not None and self.runner.phase == "done":
            self._finish(mark_done=True)
            self.finished.emit()
            return
        self.player.stop()
        if self.session_id is not None:
            if self.answered == 0:
                self.store.delete_session(self.session_id)
            else:
                self._finish(mark_done=False)
        self.runner = None
        self.session_id = None
        self.finished.emit()

    def _finish(self, mark_done: bool) -> None:
        if self.session_id is None:
            return
        self.store.finish_session(
            self.session_id,
            answered=self.answered,
            correct=self.correct_n,
            score=self.score,
            best_combo=self.best_combo,
        )
        if mark_done:
            profile = self.store.profile()
            profile.assessment_done = True
            self.store.save_profile(profile)
            settings = self.store.settings()
            settings.has_seen_welcome = True
            self.store.save_settings(settings)
        self.session_id = None
        self.runner = None
        self.progress_changed.emit()
