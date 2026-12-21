# SPDX-License-Identifier: GPL-3.0-or-later
"""Save pictures of the main screens. Developer tool; not used to launch the app."""

from __future__ import annotations

import os
import random
import time
from datetime import date
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from morse_trainer.model import AttemptRecord
from morse_trainer.morse.code import KOCH_ORDER
from morse_trainer.storage.db import Store
from morse_trainer.ui.main_window import MainWindow
from morse_trainer.ui.theme import apply_theme


def grab(window: MainWindow, path: Path) -> None:
    window.repaint()
    QApplication.processEvents()
    pixmap = window.grab()
    path.parent.mkdir(parents=True, exist_ok=True)
    pixmap.save(str(path))
    print(path)


def seed(store: Store) -> None:
    settings = store.settings()
    settings.has_seen_welcome = True
    settings.koch_unlocked = 8
    settings.char_wpm = 20
    settings.eff_wpm = 14
    store.save_settings(settings)
    rng = random.Random(7)
    session = store.begin_session("instant", 20, 14)
    alphabet = KOCH_ORDER[:8]
    for char in alphabet:
        for _ in range(12):
            good = rng.random() > (0.08 if char not in "RS" else 0.28)
            typed = char if good else rng.choice("KM")
            latency = rng.uniform(0.25, 0.7) if good else None
            store.record_attempt(
                session,
                AttemptRecord(char, typed, typed == char, latency, 40 if typed == char else 0),
            )
    store.finish_session(
        session,
        answered=96,
        correct=80,
        score=2400,
        best_combo=14,
        today=date.today(),
    )
    profile = store.profile()
    profile.streak = 4
    profile.longest_streak = 4
    profile.best_score = 2400
    profile.best_char_wpm = 20
    profile.best_eff_wpm = 14
    profile.best_combo = 14
    store.save_profile(profile)


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    out = root / "docs" / "screenshots"
    app = QApplication.instance() or QApplication([])
    apply_theme(app)
    store = Store(root / ".screenshot-data" / "progress.sqlite")
    store.reset_progress()
    settings = store.settings()
    settings.has_seen_welcome = False
    store.save_settings(settings)
    window = MainWindow(store)
    window.resize(1120, 760)
    window.show()
    grab(window, out / "welcome.png")

    seed(store)
    window.train.reload()
    window._refresh_header()
    window.train.feedback.setText("Press Start, then type what you hear.")
    grab(window, out / "practice.png")

    window.train.lamp.set_on(True)
    window.train.status.setText("Listening")
    window.train.start_button.setText("Stop")
    window.train.answer.setText(" ")
    window.train.feedback.setText("Type the character. Enter replays. Esc stops.")
    window.train.score_value.setText("180")
    window.train.combo_value.setText("6 in a row")
    window.train.accuracy_value.setText("6 / 6")
    grab(window, out / "listening.png")
    window.train.lamp.set_on(False)

    window._go(1)
    grab(window, out / "progress.png")
    window._open_assessment()
    grab(window, out / "listening-check.png")
    window.close()

    # A finished instant session, driven the way a person would type.
    fresh = Store(root / ".screenshot-data" / "session.sqlite")
    settings = fresh.settings()
    settings.has_seen_welcome = True
    settings.session_size = 10
    fresh.save_settings(settings)
    session_window = MainWindow(fresh)
    session_window.resize(1120, 760)
    session_window.show()

    def fake_play(text, **_kwargs):
        now = time.perf_counter()
        count = max(1, len(text.replace(" ", "")))
        session_window.player._start_times = [now + index * 0.05 for index in range(count)]
        session_window.player._end_times = [stamp + 0.04 for stamp in session_window.player._start_times]
        return list(session_window.player._end_times)

    session_window.player.play_text = fake_play  # type: ignore[method-assign]
    session_window.player.stop = lambda: None  # type: ignore[method-assign]
    session_window.train.reload()
    session_window.train.start_drill()
    for _ in range(12):
        if not session_window.train.capture_keys or session_window.train.engine is None:
            break
        current = session_window.train.engine.current
        if current is None:
            break
        event = QKeyEvent(
            QEvent.Type.KeyPress,
            0,
            Qt.KeyboardModifier.NoModifier,
            current.expected[0],
        )
        session_window.train.handle_key(event)
        QTest.qWait(450)
    QTest.qWait(500)
    grab(session_window, out / "session.png")
    session_window.close()


if __name__ == "__main__":
    main()
