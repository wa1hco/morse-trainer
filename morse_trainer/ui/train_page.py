# SPDX-License-Identifier: GPL-3.0-or-later
"""The practice screen: pick a drill, listen, type."""

from __future__ import annotations

import random
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from morse_trainer.audio.engine import TonePlayer
from morse_trainer.drills.engine import DrillEngine, DrillEvent
from morse_trainer.model import COPY_BEHIND, GROUPS, INSTANT, WORDS, Settings
from morse_trainer.morse.timing import describe_speeds
from morse_trainer.scoring.score import level_title
from morse_trainer.storage.db import Store
from morse_trainer.ui.theme import mono_font
from morse_trainer.ui.widgets import MasteryGrid, SidetoneLamp

_MODES = (
    (INSTANT, "Instant", "F1", "One character. Reaction time is measured."),
    (GROUPS, "Groups", "F2", "Short groups, from 2 characters up to 5. A session counts groups."),
    (WORDS, "Calls", "F3", "Callsigns, 5NN, serials, and sections. A session counts callsigns."),
    (
        COPY_BEHIND,
        "Copy behind",
        "F4",
        "Intermediate. Short bursts, staying one character behind. Best after 3–5 character groups feel comfortable.",
    ),
)

_PROGRESS_CAPTIONS = {
    GROUPS: "GROUPS",
    WORDS: "CALLS",
}


_HINTS = {
    INSTANT: "Type the character. Enter replays. Esc stops.",
    GROUPS: "Type the group. Enter submits early. Backspace undoes. Esc stops.",
    WORDS: "Type the call or exchange, then Enter. Backspace undoes. Esc stops.",
    COPY_BEHIND: "Wait until the tone is ahead, then type. Short bursts, then a pause. Esc stops.",
}


class TrainPage(QWidget):
    hint_changed = Signal(str)
    busy_changed = Signal(bool)
    open_assessment = Signal()
    progress_changed = Signal()

    def __init__(self, store: Store, player: TonePlayer) -> None:
        super().__init__()
        self.store = store
        self.player = player
        self.mode = INSTANT
        self.engine: DrillEngine | None = None
        self.session_id: int | None = None
        self._run_id = 0
        self._closing = False
        self._summary_visible = False
        self._copy_audio_live = False
        self._build()
        self.reload()

    @property
    def capture_keys(self) -> bool:
        return self.engine is not None and self.engine.running

    @property
    def is_busy(self) -> bool:
        return self.capture_keys

    def reload(self) -> None:
        settings = self.store.settings()
        self._load_controls(settings)
        self._refresh_mastery()
        self.welcome.setVisible(not settings.has_seen_welcome)
        if self.engine is None and not self._summary_visible:
            self._show_idle()

    def set_mode(self, mode: str) -> None:
        if self.capture_keys:
            return
        self.mode = mode
        for key, button in self._mode_buttons.items():
            button.setChecked(key == mode)
        self.lag_row.setVisible(mode == COPY_BEHIND)
        self.group_row.setVisible(mode == GROUPS)
        self.copy_note.setVisible(mode == COPY_BEHIND)
        self.copied_caption.setText(_PROGRESS_CAPTIONS.get(mode, "COPIED"))
        self._save_controls()
        self.hint_changed.emit(
            "F1–F4 pick a drill. Enter starts." if not self.capture_keys else self._hint_for_mode()
        )
        self._update_speed_sentence()

    def handle_key(self, event) -> bool:
        if not self.capture_keys or self.engine is None:
            return False
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.stop_drill()
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._apply(self.engine.handle_enter(time.perf_counter()))
            return True
        if key == Qt.Key.Key_Backspace:
            self._apply(self.engine.handle_backspace())
            return True
        text = event.text()
        if text:
            if self.mode == COPY_BEHIND:
                self.player.sync()
            self._apply(self.engine.handle_character(text, time.perf_counter()))
        return True

    def on_audio_event(self, kind: str, index: int) -> None:
        if self.engine is None or not self.engine.running:
            return
        if self.mode == COPY_BEHIND and not self._copy_audio_live:
            return
        if kind == "tone_on":
            self.lamp.set_on(True)
        elif kind == "tone_off":
            self.lamp.set_on(False)
        elif kind == "char_start":
            events = self.engine.note_started(index)
            if self.mode == COPY_BEHIND:
                if not self._apply_copy_events(events):
                    self._show_hold()

    def on_audio_finished(self) -> None:
        if self.engine is None or not self.engine.running:
            return
        self.lamp.set_on(False)
        if self.mode == COPY_BEHIND:
            if not self._copy_audio_live:
                return
            self._copy_audio_live = False
            events = self.engine.note_stream_complete()
            self.status.setText("Tone finished — clear what you're holding")
            if not self._apply_copy_events(events):
                self._show_hold()

    def on_audio_failed(self, message: str) -> None:
        self.banner.setText(message)
        self.banner.show()
        if self.engine is not None and self.engine.answered == 0:
            self._abort()
        elif self.engine is not None and self.engine.running:
            self.stop_drill()

    def start_drill(self) -> None:
        if not self.store.writable:
            self.feedback.setText("Morse Trainer is already open on this computer.")
            return
        if self.capture_keys:
            self.stop_drill()
            return
        self._save_controls()
        self._dismiss_welcome()
        settings = self.store.settings()
        self.engine = DrillEngine(
            self.mode,
            settings,
            self.store.memories(),
            random.Random(),
        )
        self.session_id = self.store.begin_session(self.mode, settings.char_wpm, settings.eff_wpm)
        self.engine.start()
        self._run_id += 1
        self._closing = False
        self.banner.hide()
        self._summary_visible = False
        self._set_running(True)
        self.score_value.setText("0")
        self.combo_value.setText("0 in a row")
        self.accuracy_value.setText(self.engine.progress_count)
        self.feedback.setText("")
        if self.mode == WORDS and not self.engine.using_real_words:
            self.feedback.setText(
                "Calls need more of the alphabet, so this round uses your current letters."
            )
        self._play_current()

    def stop_drill(self) -> None:
        if self.engine is None or self._closing:
            return
        summary = self.engine.stop()
        self._close_session(summary)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 4)
        root.setSpacing(12)

        self.welcome = QFrame()
        self.welcome.setObjectName("banner")
        welcome_box = QVBoxLayout(self.welcome)
        welcome_box.setContentsMargins(14, 12, 14, 12)
        welcome_text = QLabel(
            "First time here? A short listening check finds a fair speed. "
            "Or start the Koch lessons at K and M."
        )
        welcome_text.setWordWrap(True)
        actions = QHBoxLayout()
        check = QPushButton("Check my speed")
        check.clicked.connect(self._open_check)
        begin = QPushButton("Start with K and M")
        begin.clicked.connect(self._start_lessons)
        actions.addWidget(check)
        actions.addWidget(begin)
        actions.addStretch(1)
        welcome_box.addWidget(welcome_text)
        welcome_box.addLayout(actions)
        root.addWidget(self.welcome)

        self.banner = QLabel("")
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(
            "background:#3a2426; color:#ffe4e1; border:1px solid #8a4448;"
            "border-radius:10px; padding:10px 12px;"
        )
        self.banner.hide()
        root.addWidget(self.banner)

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self._build_controls(), 0)
        body.addWidget(self._build_stage(), 1)
        root.addLayout(body, 1)

        grid_card = QFrame()
        grid_card.setObjectName("card")
        grid_layout = QVBoxLayout(grid_card)
        grid_layout.setContentsMargins(16, 12, 16, 12)
        caption = QLabel("CHARACTERS")
        caption.setObjectName("section")
        self.grid = MasteryGrid()
        grid_layout.addWidget(caption)
        grid_layout.addWidget(self.grid)
        root.addWidget(grid_card)

    def _build_controls(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(340)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        title = QLabel("DRILL")
        title.setObjectName("section")
        layout.addWidget(title)

        self._mode_buttons: dict[str, QPushButton] = {}
        self._modes = QButtonGroup(self)
        self._modes.setExclusive(True)
        for mode, label, shortcut, detail in _MODES:
            button = QPushButton(f"{label}    {shortcut}")
            button.setObjectName("mode")
            button.setCheckable(True)
            button.setToolTip(detail)
            button.clicked.connect(lambda _checked=False, chosen=mode: self.set_mode(chosen))
            self._modes.addButton(button)
            self._mode_buttons[mode] = button
            layout.addWidget(button)
        self._mode_buttons[INSTANT].setChecked(True)

        layout.addWidget(self._speed_row("Character speed", "char"))
        layout.addWidget(self._speed_row("Overall speed", "eff"))
        self.speed_sentence = QLabel("")
        self.speed_sentence.setObjectName("muted")
        self.speed_sentence.setWordWrap(True)
        layout.addWidget(self.speed_sentence)
        speed_note = QLabel(
            "Character speed stays where you set it. Automatic speed only tightens spacing, up to character speed."
        )
        speed_note.setObjectName("muted")
        speed_note.setWordWrap(True)
        layout.addWidget(speed_note)

        self.group_row = QWidget()
        group_layout = QHBoxLayout(self.group_row)
        group_layout.setContentsMargins(0, 0, 0, 0)
        group_layout.addWidget(QLabel("Group length"))
        self.group_box = QComboBox()
        for length in (2, 3, 4, 5):
            self.group_box.addItem(f"{length} characters", length)
        self.group_box.currentIndexChanged.connect(self._save_controls)
        group_layout.addWidget(self.group_box)
        self.group_row.hide()
        layout.addWidget(self.group_row)

        self.lag_row = QWidget()
        lag_layout = QHBoxLayout(self.lag_row)
        lag_layout.setContentsMargins(0, 0, 0, 0)
        lag_layout.addWidget(QLabel("Characters behind"))
        self.lag_box = QSpinBox()
        self.lag_box.setRange(1, 8)
        self.lag_box.valueChanged.connect(self._save_controls)
        lag_layout.addWidget(self.lag_box)
        self.lag_row.hide()
        layout.addWidget(self.lag_row)
        self.copy_note = QLabel(
            "Copy behind is an intermediate drill. Use it once 3–5 character groups feel comfortable. "
            "Start with 1 behind. Keys wait until the tone is ahead — that pause is normal. "
            "A key typed a moment early is held, not thrown away."
        )
        self.copy_note.setObjectName("muted")
        self.copy_note.setWordWrap(True)
        self.copy_note.hide()
        layout.addWidget(self.copy_note)

        layout.addWidget(self._slider_row("Pitch", "pitch", 300, 1200, "Hz"))
        layout.addWidget(self._slider_row("Volume", "volume", 0, 100, ""))

        self.start_button = QPushButton("Start")
        self.start_button.setObjectName("primary")
        self.start_button.setDefault(True)
        self.start_button.clicked.connect(self.start_drill)
        layout.addWidget(self.start_button)
        layout.addStretch(1)
        return card

    def _speed_row(self, label: str, name: str) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(label))
        box = QSpinBox()
        box.setRange(5, 60)
        box.setSuffix(" WPM")
        box.valueChanged.connect(self._speeds_changed)
        layout.addWidget(box)
        setattr(self, f"{name}_box", box)
        return row

    def _slider_row(self, label: str, name: str, low: int, high: int, suffix: str) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(label))
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(low, high)
        value = QLabel("")
        value.setMinimumWidth(52)
        slider.valueChanged.connect(lambda number, lab=value, end=suffix: lab.setText(f"{number}{end}"))
        slider.valueChanged.connect(self._save_controls)
        layout.addWidget(slider, 1)
        layout.addWidget(value)
        setattr(self, f"{name}_slider", slider)
        setattr(self, f"{name}_value", value)
        return row

    def _build_stage(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)
        self.lamp = SidetoneLamp()
        lamp_row = QHBoxLayout()
        lamp_row.addStretch(1)
        lamp_row.addWidget(self.lamp)
        lamp_row.addStretch(1)
        layout.addLayout(lamp_row)
        self.status = QLabel("Ready when you are")
        self.status.setObjectName("status")
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status)
        self.answer = QLabel(" ")
        self.answer.setObjectName("answer")
        self.answer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.answer.setFont(mono_font(36))
        self.answer.setTextFormat(Qt.TextFormat.RichText)
        self.answer.setWordWrap(True)
        layout.addWidget(self.answer)
        self.feedback = QLabel("")
        self.feedback.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.feedback.setWordWrap(True)
        self.feedback.setObjectName("muted")
        self.feedback.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.feedback)

        stats = QHBoxLayout()
        self.score_value = self._stat(stats, "Score")
        self.combo_value = self._stat(stats, "Run")
        self.copied_caption, self.accuracy_value = self._stat(stats, "Copied", keep_caption=True)
        layout.addLayout(stats)

        self.again = QPushButton("Again")
        self.again.setObjectName("primary")
        self.again.clicked.connect(self.start_drill)
        self.again.hide()
        layout.addWidget(self.again)
        layout.addStretch(1)
        return card

    def _stat(
        self,
        layout: QHBoxLayout,
        caption: str,
        keep_caption: bool = False,
    ) -> QLabel | tuple[QLabel, QLabel]:
        box = QVBoxLayout()
        cap = QLabel(caption.upper())
        cap.setObjectName("section")
        cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value = QLabel("—")
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value.setFont(mono_font(16, bold=True))
        box.addWidget(cap)
        box.addWidget(value)
        layout.addLayout(box)
        if keep_caption:
            return cap, value
        return value

    def _speeds_changed(self) -> None:
        if self.char_box.value() < self.eff_box.value():
            self.eff_box.setValue(self.char_box.value())
        self.eff_box.setMaximum(self.char_box.value())
        self._update_speed_sentence()
        self._save_controls()

    def _update_speed_sentence(self) -> None:
        self.speed_sentence.setText(describe_speeds(self.char_box.value(), self.eff_box.value()))

    def _load_controls(self, settings: Settings) -> None:
        widgets = (
            self.char_box,
            self.eff_box,
            self.pitch_slider,
            self.volume_slider,
            self.lag_box,
            self.group_box,
        )
        for widget in widgets:
            widget.blockSignals(True)
        self.char_box.setValue(settings.char_wpm)
        self.eff_box.setMaximum(settings.char_wpm)
        self.eff_box.setValue(settings.eff_wpm)
        self.pitch_slider.setValue(settings.pitch_hz)
        self.volume_slider.setValue(settings.volume)
        self.pitch_value.setText(f"{settings.pitch_hz}Hz")
        self.volume_value.setText(str(settings.volume))
        self.lag_box.setValue(settings.copy_lag)
        index = self.group_box.findData(settings.group_length)
        self.group_box.setCurrentIndex(index if index >= 0 else 0)
        for widget in widgets:
            widget.blockSignals(False)
        self.set_mode(settings.last_mode if settings.last_mode else INSTANT)
        self._update_speed_sentence()

    def _save_controls(self) -> None:
        if self.capture_keys:
            return
        settings = self.store.settings()
        settings.char_wpm = self.char_box.value()
        settings.eff_wpm = min(self.eff_box.value(), settings.char_wpm)
        settings.pitch_hz = self.pitch_slider.value()
        settings.volume = self.volume_slider.value()
        settings.copy_lag = self.lag_box.value()
        chosen = self.group_box.currentData()
        if chosen is not None:
            settings.group_length = int(chosen)
        settings.last_mode = self.mode
        self.store.save_settings(settings)

    def _set_running(self, running: bool) -> None:
        self.start_button.setText("Stop" if running else "Start")
        for button in self._mode_buttons.values():
            button.setEnabled(not running)
        self.char_box.setEnabled(not running)
        self.eff_box.setEnabled(not running)
        self.pitch_slider.setEnabled(not running)
        self.volume_slider.setEnabled(not running)
        self.lag_box.setEnabled(not running)
        self.group_box.setEnabled(not running)
        if running:
            self.again.hide()
        self.busy_changed.emit(running)
        self.hint_changed.emit(self._hint_for_mode() if running else "F1–F4 pick a drill. Enter starts.")

    def _show_idle(self) -> None:
        self.lamp.set_on(False)
        self.status.setText("Ready when you are")
        self.answer.setText(" ")
        self.again.hide()
        self._summary_visible = False
        if not self.feedback.text():
            self.feedback.setText("Press Start, then type what you hear.")

    def _play_current(self) -> None:
        if self.engine is None or self.engine.current is None:
            return
        settings = self.engine.settings
        self.status.setText(self._listening_status())
        self.answer.setText(self.engine.buffer or " ")
        self._copy_audio_live = self.mode == COPY_BEHIND
        ends = self.player.play_text(
            self.engine.current.text,
            char_wpm=settings.char_wpm,
            eff_wpm=settings.eff_wpm,
            pitch_hz=settings.pitch_hz,
            volume=settings.volume,
            ramp_ms=settings.ramp_ms,
            device=settings.device,
            device_name=settings.device_name,
        )
        if ends is None:
            return
        self.banner.hide()
        self.engine.arm_times(self.player.start_times, ends)
        self.engine.resume_input()
        if self.mode == COPY_BEHIND:
            self._show_hold()

    def _apply(self, event: DrillEvent) -> None:
        if self.engine is None:
            return
        if event.replay and self.engine.current is not None:
            self._play_current()
            return
        if event.hold:
            self._show_hold()
            if not self.engine.accepting:
                self.feedback.setText("Wait for the next burst.")
            else:
                lag = self.engine.settings.copy_lag
                self.feedback.setText(
                    f"Waiting — stay {lag} behind. That character has not started yet, so the key did not count."
                )
            return
        if event.buffered and not event.accepted:
            self._show_copy_answer()
            self._show_hold()
            lag = self.engine.settings.copy_lag
            self.feedback.setText(
                f"Held — stay {lag} behind. That key will count when the tone gets ahead."
            )
            return
        if event.buffer:
            self.answer.setText(event.buffer)
        if event.new_attempts and self.session_id is not None:
            for attempt in event.new_attempts:
                self.store.record_attempt(self.session_id, attempt)
            self._refresh_mastery()
        self.score_value.setText(str(self.engine.score))
        self.combo_value.setText(f"{self.engine.combo} in a row")
        self.accuracy_value.setText(self.engine.progress_count)
        if event.item_complete and not event.session_complete:
            self._copy_audio_live = False
            self.engine.pause_input()
            self._show_reveal(event)
            delay = 320 if event.correct else 780
            run_id = self._run_id
            QTimer.singleShot(delay, lambda rid=run_id: self._advance(rid))
        elif event.session_complete:
            self._copy_audio_live = False
            self._show_reveal(event)
            run_id = self._run_id
            QTimer.singleShot(420, lambda rid=run_id: self._finish_if_current(rid))
        elif self.mode == COPY_BEHIND and (event.accepted or event.buffered):
            self._show_copy_answer(event.correct)
            self._show_hold()

    def _show_reveal(self, event: DrillEvent) -> None:
        if not event.reveal:
            return
        if self.mode == INSTANT:
            typed = event.new_attempts[-1].response if event.new_attempts else ""
            if event.correct:
                self.answer.setText(f'<span style="color:#3cba8b">{event.reveal}</span>')
                self.feedback.setText("Got it")
            else:
                self.answer.setText(
                    f'<span style="color:#e15b4c">{typed or "·"}</span>'
                    f'  <span style="color:#9aa3b2">was {event.reveal}</span>'
                )
                self.feedback.setText("That's the one to keep")
            return
        if self.mode == COPY_BEHIND:
            self.answer.setText(_colored_marks(event.reveal, event.marks))
        else:
            self.answer.setText(_colored(event.reveal, event.new_attempts))
        misses = sum(1 for mark in event.marks if not mark)
        if self.mode == COPY_BEHIND:
            self.feedback.setText("Clean burst" if misses == 0 else f"{misses} to revisit")
        else:
            self.feedback.setText("Clean group" if misses == 0 else f"{misses} to revisit")

    def _apply_copy_events(self, events: tuple[DrillEvent, ...]) -> bool:
        """Apply keys released by the lag gate. True if a burst finished."""
        finished = False
        for event in events:
            self._apply(event)
            if event.item_complete:
                finished = True
        return finished

    def _show_copy_answer(self, correct: bool | None = None) -> None:
        if self.engine is None:
            return
        typed = self.engine.copy_typed
        pending = self.engine.copy_pending
        if not typed and not pending:
            self.answer.setText(" ")
            return
        parts: list[str] = []
        if typed:
            color = "#3cba8b" if correct else "#e15b4c" if correct is False else "#e8eef7"
            parts.append(f'<span style="color:{color}">{typed}</span>')
        if pending:
            parts.append(f'<span style="color:#e0b15a">{pending}</span>')
        self.answer.setText("".join(parts))

    def _show_hold(self) -> None:
        if self.engine is None:
            return
        lag = self.engine.settings.copy_lag
        burst = self.engine.copy_chunk_label
        pending = self.engine.copy_pending
        if self.engine.copy_ready:
            self.status.setText(f"Type now · {burst}" if burst else "Type now")
            ready = "Ready. Type the character you are holding."
        else:
            self.status.setText(f"Wait · {lag} behind" + (f" · {burst}" if burst else ""))
            ready = f"Waiting. Stay {lag} behind — keys count once the tone is ahead."
        if not self.engine.buffer:
            self.answer.setText(" ")
        elif pending:
            self._show_copy_answer()
        holding = self.engine.held
        extra = f" Held {pending}." if pending else ""
        self.feedback.setText(f"{ready} Holding {holding}.{extra}")

    def _advance(self, run_id: int) -> None:
        if run_id != self._run_id or self.engine is None or not self.engine.running:
            return
        self.feedback.setText("")
        self.engine.resume_input()
        self._play_current()

    def _finish_if_current(self, run_id: int) -> None:
        if run_id != self._run_id or self.engine is None:
            return
        self._close_session(self.engine.summary())

    def _close_session(self, summary) -> None:
        if self._closing:
            return
        self._closing = True
        self._run_id += 1
        self.player.stop()
        self.lamp.set_on(False)
        if summary.answered == 0 and self.session_id is not None:
            self.store.delete_session(self.session_id)
            self.engine = None
            self.session_id = None
            self._set_running(False)
            self._show_idle()
            self._closing = False
            return
        before = self.store.profile()
        profile = self.store.finish_session(
            self.session_id or 0,
            answered=summary.answered,
            correct=summary.correct,
            score=summary.score,
            best_combo=summary.best_combo,
            decision_unlocked=summary.decision.unlocked_count,
            decision_char_wpm=summary.decision.char_wpm,
            decision_eff_wpm=summary.decision.eff_wpm,
            decision_group_length=summary.next_group_length,
        )
        self._load_controls(self.store.settings())
        self._refresh_mastery()
        self._show_summary(summary, profile, profile.xp - before.xp)
        self.engine = None
        self.session_id = None
        self._set_running(False)
        self.progress_changed.emit()
        self._closing = False

    def _show_summary(self, summary, profile, gained: int) -> None:
        percent = round(summary.accuracy * 100)
        self.status.setText("Session saved")
        self.answer.setText(summary.progress_headline())
        if summary.mode in (GROUPS, WORDS):
            copied = f"{percent}% of characters"
        else:
            copied = f"{percent}% copied"
        lines = [
            f"{copied} · score {summary.score} · {gained} XP",
            summary.decision.message,
        ]
        if summary.group_message:
            lines.append(summary.group_message)
        lines.append(f"Level {profile.level} · {level_title(profile.level)}")
        if summary.review:
            lines.append(_review_block(summary.review))
        self.feedback.setText("<br>".join(lines))
        self.again.show()
        self.again.setDefault(True)
        self.again.setFocus()
        self._summary_visible = True

    def _abort(self) -> None:
        self._run_id += 1
        self.player.stop()
        if self.session_id is not None:
            self.store.delete_session(self.session_id)
        self.engine = None
        self.session_id = None
        self._set_running(False)
        self._show_idle()

    def _refresh_mastery(self) -> None:
        settings = self.store.settings()
        self.grid.set_stats(settings.koch_unlocked, self.store.character_stats())

    def _listening_status(self) -> str:
        if self.engine is not None and self.mode in (GROUPS, WORDS):
            label = self.engine.item_label
            if label:
                return f"Listening · {label}"
        return "Listening"

    def _hint_for_mode(self) -> str:
        size = self.store.settings().session_size
        if self.mode == GROUPS:
            length = self.group_box.currentData() or 2
            return (
                f"Type {length} characters. This session is {size} groups. "
                "Enter submits early. Backspace undoes. Esc stops."
            )
        if self.mode == WORDS:
            return (
                f"Type the call or exchange, then Enter. This session is {size} calls. "
                "Backspace undoes. Esc stops."
            )
        return _HINTS[self.mode]

    def _open_check(self) -> None:
        self._dismiss_welcome()
        self.open_assessment.emit()

    def _start_lessons(self) -> None:
        self._dismiss_welcome()
        self.set_mode(INSTANT)
        self.start_drill()

    def _dismiss_welcome(self) -> None:
        settings = self.store.settings()
        if not settings.has_seen_welcome:
            settings.has_seen_welcome = True
            self.store.save_settings(settings)
        self.welcome.hide()


def _colored_marks(expected: str, marks: tuple[bool, ...]) -> str:
    pieces: list[str] = []
    for index, char in enumerate(expected):
        if index < len(marks) and marks[index]:
            pieces.append(f'<span style="color:#3cba8b">{char}</span>')
        else:
            pieces.append(f'<span style="color:#e15b4c">{char}</span>')
    return " ".join(pieces)


def _colored(expected: str, attempts) -> str:
    typed = "".join(item.response for item in attempts if item.char != "?")
    # Prefer positional marks from the attempts that match expected characters.
    pieces: list[str] = []
    aligned = [item for item in attempts if item.char != "?"]
    for index, char in enumerate(expected):
        if index < len(aligned) and aligned[index].correct:
            pieces.append(f'<span style="color:#3cba8b">{char}</span>')
        else:
            got = aligned[index].response if index < len(aligned) and aligned[index].response else "·"
            pieces.append(f'<span style="color:#e15b4c">{got}</span>')
    _ = typed
    return " ".join(pieces)


def _review_block(review) -> str:
    chunks: list[str] = []
    for item in review[-8:]:
        chunks.append(_colored(item.expected, _fake_attempts(item)))
    return " ".join(chunks)


def _fake_attempts(item):
    from morse_trainer.model import AttemptRecord

    records = []
    for index, char in enumerate(item.expected):
        typed = item.typed[index] if index < len(item.typed) else ""
        records.append(AttemptRecord(char, typed, typed == char, None, 0))
    return records
