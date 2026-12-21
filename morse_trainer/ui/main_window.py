# SPDX-License-Identifier: GPL-3.0-or-later
"""The Morse Trainer window."""

from __future__ import annotations

from datetime import date, timedelta

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from morse_trainer.audio.engine import TonePlayer
from morse_trainer.model import COPY_BEHIND, GROUPS, INSTANT, WORDS
from morse_trainer.paths import resource_dir
from morse_trainer.scoring.score import level_title
from morse_trainer.storage.db import Store
from morse_trainer.ui.assess_page import AssessmentPage
from morse_trainer.ui.progress_page import ProgressPage
from morse_trainer.ui.settings_page import SettingsPage
from morse_trainer.ui.theme import mono_font
from morse_trainer.ui.train_page import TrainPage


class MainWindow(QMainWindow):
    def __init__(self, store: Store | None = None) -> None:
        super().__init__()
        self.store = store or Store()
        self.player = TonePlayer()
        self.setWindowTitle("Morse Trainer")
        self.setMinimumSize(980, 680)
        self.resize(1120, 760)
        icon_path = resource_dir() / "morse-trainer.png"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self._build()
        self.player.audio_event.connect(self._on_audio)
        self.player.finished.connect(self._on_finished)
        self.player.failed.connect(self._on_failed)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        for key, mode in (("F1", INSTANT), ("F2", GROUPS), ("F3", WORDS), ("F4", COPY_BEHIND)):
            QShortcut(QKeySequence(key), self, lambda chosen=mode: self.train.set_mode(chosen))
        self._refresh_header()
        self.hint.setText("F1–F4 pick a drill. Enter starts.")
        if not self.store.writable:
            self.sync_line.setText("Morse Trainer is already open on this computer.")
        else:
            QTimer.singleShot(0, self._run_sync)

    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.setSpacing(12)
        layout.addWidget(self._header())

        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self._nav())
        self.stack = QStackedWidget()
        self.train = TrainPage(self.store, self.player)
        self.progress = ProgressPage(self.store)
        self.settings_page = SettingsPage(self.store, self.player)
        self.assess = AssessmentPage(self.store, self.player)
        self.stack.addWidget(self.train)
        self.stack.addWidget(self.progress)
        self.stack.addWidget(self.settings_page)
        self.stack.addWidget(self.assess)
        body.addWidget(self.stack, 1)
        layout.addLayout(body, 1)

        self.hint = QLabel("")
        self.hint.setObjectName("hint")
        self.sync_line = QLabel("")
        self.sync_line.setObjectName("muted")
        self.sync_line.setWordWrap(True)
        layout.addWidget(self.hint)
        layout.addWidget(self.sync_line)

        self.train.hint_changed.connect(self.hint.setText)
        self.train.busy_changed.connect(self._set_nav_enabled)
        self.train.open_assessment.connect(self._open_assessment)
        self.train.progress_changed.connect(self._on_progress)
        self.assess.hint_changed.connect(self.hint.setText)
        self.assess.busy_changed.connect(self._set_nav_enabled)
        self.assess.finished.connect(self._close_assessment)
        self.assess.progress_changed.connect(self._on_progress)
        self.settings_page.settings_changed.connect(self._on_settings)
        self.settings_page.open_assessment.connect(self._open_assessment)
        self.settings_page.sync_now.connect(self._run_sync)

    def _header(self) -> QWidget:
        bar = QHBoxLayout()
        bar.setSpacing(12)
        title = QLabel("Morse Trainer")
        title.setObjectName("title")
        self.callsign = QLabel("WA1HCO")
        self.callsign.setObjectName("callsign")
        self.callsign.setFont(mono_font(13, bold=True))
        self.level = QLabel("Level 1")
        self.streak = QLabel("")
        self.streak.setObjectName("muted")
        bar.addWidget(title)
        bar.addStretch(1)
        bar.addWidget(self.streak)
        bar.addWidget(self.level)
        bar.addWidget(self.callsign)
        holder = QWidget()
        holder.setLayout(bar)
        return holder

    def _nav(self) -> QWidget:
        frame = QFrame()
        frame.setObjectName("card")
        frame.setFixedWidth(168)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(4)
        self._nav_buttons: list[QPushButton] = []
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        for index, name in enumerate(("Train", "Progress", "Settings")):
            button = QPushButton(name)
            button.setObjectName("nav")
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, page=index: self._go(page))
            self._nav_group.addButton(button)
            self._nav_buttons.append(button)
            layout.addWidget(button)
        self._nav_buttons[0].setChecked(True)
        self._mark_nav(0)
        layout.addStretch(1)
        return frame

    def _go(self, index: int) -> None:
        current = self.stack.currentWidget()
        if getattr(current, "is_busy", False) and current is not self.stack.widget(index):
            return
        self.stack.setCurrentIndex(index)
        self._mark_nav(index)
        page = self.stack.widget(index)
        if hasattr(page, "reload"):
            page.reload()
        self._refresh_header()
        if index == 0:
            self.hint.setText("F1–F4 pick a drill. Enter starts.")

    def _mark_nav(self, index: int) -> None:
        for button_index, button in enumerate(self._nav_buttons):
            active = button_index == index
            button.setChecked(active)
            button.setProperty("active", active)
            button.style().unpolish(button)
            button.style().polish(button)

    def _set_nav_enabled(self, busy: bool) -> None:
        for button in self._nav_buttons:
            button.setEnabled(not busy)

    def _open_assessment(self) -> None:
        if self.train.is_busy:
            return
        self.stack.setCurrentWidget(self.assess)
        self._mark_nav(-1)
        self.assess.reload()
        if self.assess.runner is None:
            self.assess._show_intro()

    def _close_assessment(self) -> None:
        self.player.stop()
        self._go(0)
        self.train.reload()

    def _on_progress(self) -> None:
        self._run_sync()
        self.progress.reload()
        self.train.reload()
        self._refresh_header()

    def _run_sync(self) -> None:
        from morse_trainer.storage.sync import synchronize

        report = synchronize(self.store, self.store.settings().sync_folder)
        self.sync_line.setText(report.status)
        self.settings_page.set_sync_status(report.status)
        if report.imported_sessions:
            self.progress.reload()
            self.train.reload()
            self._refresh_header()

    def _on_settings(self) -> None:
        self.train.reload()
        self.progress.reload()
        self._refresh_header()

    def _refresh_header(self) -> None:
        settings = self.store.settings()
        profile = self.store.profile()
        self.callsign.setText(settings.station_call)
        self.level.setText(f"Level {profile.level} · {level_title(profile.level)}")
        self.streak.setText(_streak(profile))

    def _on_audio(self, kind: str, index: int) -> None:
        page = self.stack.currentWidget()
        if hasattr(page, "on_audio_event"):
            page.on_audio_event(kind, index)

    def _on_finished(self) -> None:
        page = self.stack.currentWidget()
        if hasattr(page, "on_audio_finished"):
            page.on_audio_finished()

    def _on_failed(self, message: str) -> None:
        page = self.stack.currentWidget()
        if hasattr(page, "on_audio_failed"):
            page.on_audio_failed(message)
            return
        QMessageBox.warning(self, "Morse Trainer", message)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 — Qt override
        if event.type() != QEvent.Type.KeyPress:
            return False
        if QApplication.activeModalWidget() is not None:
            return False
        page = self.stack.currentWidget()
        if not getattr(page, "capture_keys", False):
            return False
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_Q:
            return False
        return bool(page.handle_key(event))

    def closeEvent(self, event) -> None:  # noqa: N802 — Qt override
        if self.train.capture_keys:
            self.train.stop_drill()
        if self.assess.is_busy:
            self.assess._leave()
        self._run_sync()
        self.player.stop()
        self.store.close()
        event.accept()


def _streak(profile) -> str:
    if not profile.last_practice_date or profile.streak <= 0:
        return ""
    try:
        last = date.fromisoformat(profile.last_practice_date)
    except ValueError:
        return ""
    today = date.today()
    if last == today or last == today - timedelta(days=1):
        noun = "day" if profile.streak == 1 else "days"
        return f"{profile.streak} {noun}"
    return ""
