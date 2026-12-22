# SPDX-License-Identifier: GPL-3.0-or-later
"""Advanced settings. Everyday speed and volume live on the practice screen."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from morse_trainer.audio.devices import AudioError, list_output_devices
from morse_trainer.audio.engine import TonePlayer
from morse_trainer.morse.code import KOCH_ORDER, lesson_label
from morse_trainer.storage.db import Store


class SettingsPage(QWidget):
    settings_changed = Signal()
    open_assessment = Signal()
    sync_now = Signal()

    def __init__(self, store: Store, player: TonePlayer) -> None:
        super().__init__()
        self.store = store
        self.player = player
        self._devices: list[tuple[int | None, str]] = [(None, "Automatic")]
        self._build()
        self._ready = False
        self.reload()
        self._ready = True

    def reload(self) -> None:
        self._refresh_devices()
        settings = self.store.settings()
        self._set(self.pitch, settings.pitch_hz)
        self._set(self.volume, settings.volume)
        self._set(self.ramp, settings.ramp_ms)
        self._set(self.session_size, settings.session_size)
        self._set(self.lag, settings.copy_lag)
        self._set(self.group_length, settings.group_length)
        self._set(self.ceiling, settings.speed_ceiling)
        self._set(self.threshold, int(round(settings.mastery_threshold * 100)))
        self._set(self.lesson, settings.koch_unlocked)
        self.call.setText(settings.station_call)
        self.auto_koch.blockSignals(True)
        self.auto_speed.blockSignals(True)
        self.auto_group.blockSignals(True)
        self.auto_koch.setChecked(settings.auto_koch)
        self.auto_speed.setChecked(settings.auto_speed)
        self.auto_group.setChecked(settings.auto_group_length)
        self.auto_koch.blockSignals(False)
        self.auto_speed.blockSignals(False)
        self.auto_group.blockSignals(False)
        self.lesson_caption.setText(lesson_label(settings.koch_unlocked))
        self.path_label.setText(f"Saved on this computer:\n{self.store.path}")
        self._show_sync_folder(settings.sync_folder)
        self._select_device(settings.device, settings.device_name)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(12)
        columns = QHBoxLayout()
        columns.addWidget(self._audio_card(), 1)
        columns.addWidget(self._training_card(), 1)
        root.addLayout(columns)
        root.addWidget(self._sync_card())
        root.addStretch(1)

    def _audio_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        title = QLabel("ADVANCED · LISTENING")
        title.setObjectName("section")
        layout.addWidget(title)
        intro = QLabel(
            "The practice screen already has pitch, volume, and speed. "
            "These are the pieces you rarely need."
        )
        intro.setWordWrap(True)
        intro.setObjectName("muted")
        layout.addWidget(intro)

        layout.addWidget(QLabel("Output device"))
        row = QHBoxLayout()
        self.device = QComboBox()
        self.device.currentIndexChanged.connect(self._save)
        test_device = QPushButton("Test sound")
        test_device.clicked.connect(self._test_tone)
        refresh = QPushButton("Look again")
        refresh.clicked.connect(self._refresh_devices)
        row.addWidget(self.device, 1)
        row.addWidget(test_device)
        row.addWidget(refresh)
        layout.addLayout(row)
        self.device_note = QLabel("")
        self.device_note.setWordWrap(True)
        self.device_note.setObjectName("muted")
        layout.addWidget(self.device_note)

        self.pitch = self._slider(layout, "Pitch", 300, 1200, " Hz")
        self.volume = self._slider(layout, "Volume", 0, 100, "")
        self.ramp = self._slider(layout, "Tone shaping", 1, 15, " ms")
        test = QPushButton("Play a K")
        test.clicked.connect(self._test_tone)
        layout.addWidget(test)
        layout.addStretch(1)
        return card

    def _sync_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        title = QLabel("SYNC")
        title.setObjectName("section")
        layout.addWidget(title)
        explanation = QLabel(
            "Choose the same shared folder on each computer. "
            "This computer keeps its own copy and updates that folder when it can. "
            "If the folder is not there, training still works and catches up later."
        )
        explanation.setWordWrap(True)
        explanation.setObjectName("muted")
        layout.addWidget(explanation)
        self.sync_path = QLabel("No folder chosen")
        self.sync_path.setWordWrap(True)
        layout.addWidget(self.sync_path)
        buttons = QHBoxLayout()
        choose = QPushButton("Choose folder")
        choose.clicked.connect(self._choose_sync_folder)
        stop = QPushButton("Stop syncing")
        stop.clicked.connect(self._clear_sync_folder)
        buttons.addWidget(choose)
        buttons.addWidget(stop)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.sync_status = QLabel("")
        self.sync_status.setWordWrap(True)
        self.sync_status.setObjectName("muted")
        layout.addWidget(self.sync_status)
        return card

    def _show_sync_folder(self, folder: str | None) -> None:
        self.sync_path.setText(folder or "No folder chosen")

    def set_sync_status(self, text: str) -> None:
        self.sync_status.setText(text)

    def _choose_sync_folder(self) -> None:
        start = self.store.settings().sync_folder or ""
        folder = QFileDialog.getExistingDirectory(self, "Choose sync folder", start)
        if not folder:
            return
        settings = self.store.settings()
        settings.sync_folder = folder
        self.store.save_settings(settings)
        self._show_sync_folder(folder)
        self.settings_changed.emit()
        self.sync_now.emit()

    def _clear_sync_folder(self) -> None:
        settings = self.store.settings()
        settings.sync_folder = None
        self.store.save_settings(settings)
        self._show_sync_folder(None)
        self.sync_status.setText("Sync is off.")
        self.settings_changed.emit()

    def _training_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        title = QLabel("ADVANCED · LESSON")
        title.setObjectName("section")
        layout.addWidget(title)

        self.lesson = QSpinBox()
        self.lesson.setRange(2, len(KOCH_ORDER))
        self.lesson.valueChanged.connect(self._lesson_changed)
        self.lesson_caption = QLabel("")
        self.lesson_caption.setObjectName("muted")
        layout.addWidget(QLabel("Characters in the lesson"))
        layout.addWidget(self.lesson)
        layout.addWidget(self.lesson_caption)

        self.session_size = self._spin(layout, "Session length", 10, 100)
        session_note = QLabel(
            "Instant and Copy behind count characters. "
            "Groups counts groups. Calls counts callsigns."
        )
        session_note.setWordWrap(True)
        session_note.setObjectName("muted")
        layout.addWidget(session_note)
        self.group_length = self._spin(layout, "Group length (2 to 5 characters)", 2, 5)
        self.lag = self._spin(layout, "Copy-behind lag (start with 1)", 1, 8)
        self.ceiling = self._spin(layout, "Automatic spacing ceiling", 15, 60)
        self.threshold = self._spin(layout, "Accuracy to add a character (%)", 70, 99)

        speed_note = QLabel(
            "Character speed stays where you set it on the practice screen. "
            "Automatic speed only tightens spacing, and never above character speed."
        )
        speed_note.setWordWrap(True)
        speed_note.setObjectName("muted")
        layout.addWidget(speed_note)

        copy_note = QLabel(
            "Copy behind is intermediate. Short bursts stay a chosen number of characters behind the tone. "
            "Use it once 3–5 character groups feel comfortable."
        )
        copy_note.setWordWrap(True)
        copy_note.setObjectName("muted")
        layout.addWidget(copy_note)

        self.auto_koch = QCheckBox("Add the next character when a session is strong enough")
        self.auto_speed = QCheckBox("Tighten spacing on strong, quick sessions")
        self.auto_group = QCheckBox("Grow group length after a strong Groups session")
        self.auto_koch.toggled.connect(self._save)
        self.auto_speed.toggled.connect(self._save)
        self.auto_group.toggled.connect(self._save)
        layout.addWidget(self.auto_koch)
        layout.addWidget(self.auto_speed)
        layout.addWidget(self.auto_group)

        layout.addWidget(QLabel("Station call"))
        from PySide6.QtWidgets import QLineEdit

        self.call = QLineEdit()
        self.call.setMaxLength(12)
        self.call.editingFinished.connect(self._save)
        layout.addWidget(self.call)

        check = QPushButton("Check my speed")
        check.clicked.connect(self.open_assessment.emit)
        reset = QPushButton("Reset progress")
        reset.clicked.connect(self._reset)
        layout.addWidget(check)
        layout.addWidget(reset)
        self.path_label = QLabel("")
        self.path_label.setWordWrap(True)
        self.path_label.setObjectName("muted")
        layout.addWidget(self.path_label)
        layout.addStretch(1)
        return card

    def _slider(self, layout: QVBoxLayout, label: str, low: int, high: int, suffix: str) -> QSlider:
        layout.addWidget(QLabel(label))
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(low, high)
        slider.valueChanged.connect(self._save)
        layout.addWidget(slider)
        slider.setProperty("suffix", suffix)
        return slider

    def _spin(self, layout: QVBoxLayout, label: str, low: int, high: int) -> QSpinBox:
        layout.addWidget(QLabel(label))
        box = QSpinBox()
        box.setRange(low, high)
        box.valueChanged.connect(self._save)
        layout.addWidget(box)
        return box

    def _set(self, widget, value: int) -> None:
        widget.blockSignals(True)
        widget.setValue(value)
        widget.blockSignals(False)

    def _lesson_changed(self) -> None:
        self.lesson_caption.setText(lesson_label(self.lesson.value()))
        self._save()

    def _refresh_devices(self) -> None:
        current = self.device.currentData() if self.device.count() else None
        current_name = None
        if self.device.count() and current is not None:
            current_name = self.device.currentText()
        self.device.blockSignals(True)
        self.device.clear()
        self._devices = [(None, "Automatic")]
        try:
            found = list_output_devices()
        except AudioError as exc:
            found = []
            self.device_note.setText(exc.friendly)
        else:
            if found:
                automatic = next((item.name for item in found if item.is_default), None)
                if automatic:
                    self.device_note.setText(
                        f"Automatic uses {automatic}. "
                        "HDMI and DisplayPort are skipped when another output is available."
                    )
                else:
                    self.device_note.setText(
                        "Automatic uses the system output and skips HDMI "
                        "unless it is the only speaker."
                    )
            else:
                self.device_note.setText(
                    "No audio output device was found. Plug in speakers or headphones, then look again."
                )
        for item in found:
            self._devices.append((item.index, item.name))
        for index, name in self._devices:
            self.device.addItem(name, index)
        self._select_device(current, current_name)
        self.device.blockSignals(False)

    def _select_device(self, preferred: int | None, preferred_name: str | None = None) -> None:
        if preferred_name:
            for row in range(self.device.count()):
                if self.device.itemData(row) is not None and self.device.itemText(row) == preferred_name:
                    self.device.setCurrentIndex(row)
                    return
        if preferred is not None:
            for row in range(self.device.count()):
                if self.device.itemData(row) == preferred:
                    self.device.setCurrentIndex(row)
                    return
        self.device.setCurrentIndex(0)
        if preferred_name:
            self.device_note.setText(
                f"{preferred_name} is no longer available. "
                "Automatic is selected until you choose another output."
            )

    def _save(self) -> None:
        if not getattr(self, "_ready", False):
            return
        settings = self.store.settings()
        settings.pitch_hz = self.pitch.value()
        settings.volume = self.volume.value()
        settings.ramp_ms = self.ramp.value()
        settings.session_size = self.session_size.value()
        settings.copy_lag = self.lag.value()
        settings.group_length = self.group_length.value()
        settings.speed_ceiling = self.ceiling.value()
        settings.mastery_threshold = self.threshold.value() / 100
        settings.koch_unlocked = self.lesson.value()
        settings.auto_koch = self.auto_koch.isChecked()
        settings.auto_speed = self.auto_speed.isChecked()
        settings.auto_group_length = self.auto_group.isChecked()
        settings.station_call = self.call.text()
        chosen = self.device.currentData()
        if chosen is None:
            settings.device = None
            settings.device_name = None
        else:
            settings.device = int(chosen)
            settings.device_name = self.device.currentText()
        if settings.eff_wpm > settings.char_wpm:
            settings.eff_wpm = settings.char_wpm
        self.store.save_settings(settings)
        self.settings_changed.emit()

    def _test_tone(self) -> None:
        settings = self.store.settings()
        self.player.play_text(
            "K",
            char_wpm=20,
            eff_wpm=20,
            pitch_hz=settings.pitch_hz,
            volume=settings.volume,
            ramp_ms=settings.ramp_ms,
            device=settings.device,
            device_name=settings.device_name,
        )

    def _reset(self) -> None:
        answer = QMessageBox.question(
            self,
            "Clear saved progress?",
            "This clears scores, the lesson, and character history on this computer. "
            "Tone settings stay.",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.store.reset_progress()
        self.reload()
        self.settings_changed.emit()
