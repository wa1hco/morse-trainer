# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared colors, type, and the dark stylesheet."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

INK = "#e7e4dc"
MUTED = "#9aa3b2"
AMBER = "#f0a202"
AMBER_DEEP = "#c4841d"
GREEN = "#3cba8b"
RED = "#e15b4c"
BG = "#12151c"
PANEL = "#1c212b"
PANEL_2 = "#242b38"
LINE = "#313846"

QSS = """
QWidget {
    color: #e7e4dc;
    background: #12151c;
    font-size: 14px;
}
QMainWindow, QWidget#root { background: #12151c; }
QLabel { background: transparent; }
QLabel#title { font-size: 22px; font-weight: 600; }
QLabel#callsign {
    color: #1c1404;
    background: #f0a202;
    border-radius: 8px;
    padding: 4px 10px;
    font-weight: 700;
    letter-spacing: 1px;
}
QLabel#muted, QLabel#hint { color: #9aa3b2; }
QLabel#section { color: #9aa3b2; font-size: 12px; font-weight: 600; letter-spacing: 0.8px; }
QLabel#answer { font-size: 40px; }
QLabel#status { font-size: 18px; }
QFrame#panel, QFrame#card {
    background: #1c212b;
    border: 1px solid #313846;
    border-radius: 16px;
}
QFrame#banner {
    background: #2a2418;
    border: 1px solid #6d5422;
    border-radius: 12px;
}
QFrame#banner QLabel { background: transparent; }
QPushButton {
    background: #2a3142;
    border: 1px solid #3a4458;
    border-radius: 10px;
    padding: 8px 14px;
    min-height: 22px;
}
QPushButton:hover { background: #343c50; }
QPushButton:disabled { color: #6c7584; background: #222733; }
QPushButton#primary {
    background: #f0a202;
    color: #1c1404;
    border: none;
    font-weight: 700;
    font-size: 16px;
    min-height: 36px;
}
QPushButton#primary:hover { background: #ffb41f; }
QPushButton#primary:disabled { background: #6d5422; color: #d9c59a; }
QPushButton#nav {
    text-align: left;
    padding: 10px 14px;
    background: transparent;
    border: none;
    border-radius: 10px;
}
QPushButton#nav:hover { background: #242b38; }
QPushButton#nav[active="true"] {
    background: #2a2418;
    color: #f0a202;
    font-weight: 700;
}
QPushButton#mode { text-align: left; padding: 10px 12px; }
QPushButton#mode:checked {
    background: #3a2d12;
    border: 1px solid #f0a202;
    color: #ffe3a3;
}
QSpinBox, QComboBox, QLineEdit {
    background: #12151c;
    border: 1px solid #3a4458;
    border-radius: 8px;
    padding: 6px 8px;
    min-height: 22px;
    selection-background-color: #f0a202;
    selection-color: #1c1404;
}
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: #1c212b;
    color: #e7e4dc;
    selection-background-color: #3a2d12;
    border: 1px solid #313846;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #313846;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #f0a202;
    width: 16px;
    margin: -6px 0;
    border-radius: 8px;
}
QCheckBox { spacing: 8px; background: transparent; }
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #6c7584;
    background: #12151c;
}
QCheckBox::indicator:checked { background: #f0a202; border-color: #f0a202; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #3a4458; border-radius: 5px; }
QToolTip {
    background: #242b38;
    color: #e7e4dc;
    border: 1px solid #313846;
    padding: 6px;
}
QMessageBox { background: #1c212b; }
QMessageBox QLabel { color: #e7e4dc; }
"""


def mono_font(size: int = 14, bold: bool = False) -> QFont:
    families = set(QFontDatabase.families())
    for name in ("JetBrains Mono", "Cascadia Mono", "DejaVu Sans Mono", "Liberation Mono"):
        if name in families:
            font = QFont(name, size)
            font.setBold(bold)
            return font
    font = QFont("Monospace", size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setBold(bold)
    return font


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    families = set(QFontDatabase.families())
    for name in ("Inter", "Noto Sans", "Liberation Sans"):
        if name in families:
            app.setFont(QFont(name, 11))
            break
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(INK))
    palette.setColor(QPalette.ColorRole.Base, QColor("#12151c"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(PANEL))
    palette.setColor(QPalette.ColorRole.Text, QColor(INK))
    palette.setColor(QPalette.ColorRole.Button, QColor(PANEL_2))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(INK))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(AMBER))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#1c1404"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(PANEL_2))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(INK))
    app.setPalette(palette)
    app.setStyleSheet(QSS)
