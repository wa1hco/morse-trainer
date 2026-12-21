# SPDX-License-Identifier: GPL-3.0-or-later
"""The window opens, and each screen can be shown, without a sound card."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from morse_trainer.storage.db import Store
from morse_trainer.ui.main_window import MainWindow


@pytest.fixture
def app():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    application = QApplication.instance() or QApplication([])
    yield application


def test_window_opens_and_pages_switch(app, tmp_path):
    store = Store(tmp_path / "progress.sqlite")
    window = MainWindow(store)
    window.show()
    app.processEvents()
    assert window.windowTitle() == "Morse Trainer"
    assert "WA1HCO" in window.callsign.text()
    assert window.train.welcome.isVisible()
    window._go(1)
    app.processEvents()
    assert "No sessions yet" in window.progress.sessions.text()
    window._go(2)
    app.processEvents()
    assert window.settings_page.lesson.value() == 2
    window._go(0)
    app.processEvents()
    window.train.set_mode("groups")
    assert window.train.mode == "groups"
    assert window.train.group_row.isVisible()
    assert window.train.group_box.currentData() == 2
    window.train.group_box.setCurrentIndex(window.train.group_box.findData(4))
    assert store.settings().group_length == 4
    window.train.set_mode("copy_behind")
    assert window.train.lag_row.isVisible()
    assert window.train.copy_note.isVisible()
    assert "intermediate" in window.train.copy_note.text().lower()
    window.close()
    app.processEvents()


def test_instant_drill_scores_and_saves_without_a_sound_card(app, tmp_path, monkeypatch):
    import time

    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtTest import QTest

    store = Store(tmp_path / "progress.sqlite")
    window = MainWindow(store)
    window.show()

    def fake_play(text, **_kwargs):
        now = time.perf_counter()
        count = max(1, len(text.replace(" ", "")))
        window.player._start_times = [now + index * 0.05 for index in range(count)]
        window.player._end_times = [stamp + 0.04 for stamp in window.player._start_times]
        return list(window.player._end_times)

    monkeypatch.setattr(window.player, "play_text", fake_play)
    monkeypatch.setattr(window.player, "stop", lambda: None)
    settings = store.settings()
    settings.has_seen_welcome = True
    settings.session_size = 10
    store.save_settings(settings)
    window.train.reload()
    window.train.start_drill()
    app.processEvents()
    assert window.train.capture_keys
    for _ in range(12):
        if not window.train.capture_keys or window.train.engine is None:
            break
        if window.train.engine.current is None:
            break
        character = window.train.engine.current.expected[0]
        event = QKeyEvent(QEvent.Type.KeyPress, 0, Qt.KeyboardModifier.NoModifier, character)
        window.train.handle_key(event)
        QTest.qWait(450)
    QTest.qWait(500)
    assert window.train.engine is None
    assert "Session saved" in window.train.status.text()
    assert store.profile().xp > 0
    assert store.recent_sessions()
    window.close()
