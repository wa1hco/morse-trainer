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
    from PySide6.QtWidgets import QLabel

    labels = [label.text() for label in window.settings_page.findChildren(QLabel)]
    assert "Session length" in labels
    assert any(text.startswith("Instant and Copy behind count characters.") for text in labels)
    assert "Characters aimed at in a session" not in labels
    window._go(0)
    app.processEvents()
    window.train.set_mode("groups")
    assert window.train.mode == "groups"
    assert window.train.group_row.isVisible()
    assert window.train.group_box.currentData() == 2
    assert window.train.copied_caption.text() == "GROUPS"
    assert "20 groups" in window.train._hint_for_mode()
    window.train.group_box.setCurrentIndex(window.train.group_box.findData(4))
    assert store.settings().group_length == 4
    window.train.set_mode("words")
    assert window.train.copied_caption.text() == "CALLS"
    assert "20 calls" in window.train._hint_for_mode()
    window.train.set_mode("copy_behind")
    assert window.train.copied_caption.text() == "COPIED"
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
    assert "10 of 10" in window.train.answer.text()
    assert store.profile().xp > 0
    assert store.recent_sessions()
    window.close()


def _type_text(window, text: str) -> None:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    for character in text:
        event = QKeyEvent(QEvent.Type.KeyPress, 0, Qt.KeyboardModifier.NoModifier, character)
        window.train.handle_key(event)


def test_groups_and_calls_count_items_on_screen(app, tmp_path, monkeypatch):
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
    settings.session_size = 20
    settings.group_length = 5
    settings.koch_unlocked = 4
    store.save_settings(settings)
    window.train.reload()
    window.train.set_mode("groups")
    window.train.start_drill()
    app.processEvents()
    assert window.train.capture_keys
    assert window.train.engine is not None
    assert window.train.engine.target_items == 20
    assert "Group 1 of 20" in window.train.status.text()
    assert "char" not in window.train.status.text().lower()
    assert window.train.accuracy_value.text() == "0 / 20"
    assert window.train.copied_caption.text() == "GROUPS"
    expected = "".join(window.train.engine.current.expected)
    assert len(expected) == 5
    _type_text(window, expected)
    app.processEvents()
    assert window.train.engine.answered == 5
    assert window.train.engine.item_index == 1
    assert window.train.engine.running
    assert window.train.accuracy_value.text() == "1 / 20"
    QTest.qWait(500)
    assert window.train.engine is not None and window.train.engine.running
    assert "Group 2 of 20" in window.train.status.text()
    window.train.stop_drill()
    QTest.qWait(100)
    assert "groups" in window.train.answer.text()
    assert "char" not in window.train.answer.text().lower()
    assert "of characters" in window.train.feedback.text()

    window.train.set_mode("words")
    window.train.start_drill()
    app.processEvents()
    assert window.train.engine is not None
    assert window.train.engine.target_items == 20
    assert "Call 1 of 20" in window.train.status.text()
    assert window.train.copied_caption.text() == "CALLS"
    assert window.train.accuracy_value.text() == "0 / 20"
    call = "".join(window.train.engine.current.expected)
    _type_text(window, call)
    enter = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier)
    window.train.handle_key(enter)
    app.processEvents()
    assert window.train.engine.item_index == 1
    assert window.train.engine.answered == len(call)
    assert window.train.engine.running
    assert window.train.accuracy_value.text() == "1 / 20"
    assert len(call) < 20
    QTest.qWait(500)
    assert "Call 2 of 20" in window.train.status.text()
    window.close()


def test_copy_behind_fast_keys_are_held_on_screen(app, tmp_path, monkeypatch):
    import time

    from PySide6.QtTest import QTest

    store = Store(tmp_path / "progress.sqlite")
    window = MainWindow(store)
    window.show()

    def fake_play(text, **_kwargs):
        now = time.perf_counter()
        count = max(1, len(text.replace(" ", "")))
        # Keep heard times in the future so the drill gate follows char_start
        # events from the test, not the wall clock.
        window.player._start_times = [now + 10 + index for index in range(count)]
        window.player._end_times = [stamp + 0.4 for stamp in window.player._start_times]
        return list(window.player._end_times)

    monkeypatch.setattr(window.player, "play_text", fake_play)
    monkeypatch.setattr(window.player, "stop", lambda: None)
    monkeypatch.setattr(window.player, "sync", lambda: None)
    settings = store.settings()
    settings.has_seen_welcome = True
    settings.session_size = 10
    settings.copy_lag = 1
    settings.koch_unlocked = 4
    store.save_settings(settings)
    window.train.reload()
    window.train.set_mode("copy_behind")
    window.train.start_drill()
    app.processEvents()
    engine = window.train.engine
    assert engine is not None
    expected = engine.current.expected
    window.train.on_audio_event("char_start", 0)
    _type_text(window, expected[0])
    app.processEvents()
    assert engine.answered == 0
    assert engine.copy_pending == expected[0]
    assert expected[0] in window.train.answer.text()
    window.train.on_audio_event("char_start", 1)
    app.processEvents()
    assert engine.answered == 1
    assert engine.copy_typed == expected[0]
    # Type the next two characters faster than lag 1 allows.
    window.train.on_audio_event("char_start", 2)
    _type_text(window, expected[1] + expected[2])
    app.processEvents()
    assert engine.copy_typed == "".join(expected[:2])
    assert engine.copy_pending == expected[2]
    window.train.on_audio_event("char_start", 3)
    app.processEvents()
    assert engine.copy_typed == "".join(expected[:3])
    window.train.on_audio_finished()
    _type_text(window, "".join(expected[3:]))
    app.processEvents()
    QTest.qWait(50)
    assert engine.answered == len(expected)
    assert engine.item_index >= 1 or not engine.running
    # A late finished signal from the burst just typed must not open the next one.
    if engine.running:
        window.train.on_audio_finished()
        app.processEvents()
        assert engine._copy is not None
        assert not engine._copy.stream_complete
    window.close()
