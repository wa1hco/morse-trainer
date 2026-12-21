# SPDX-License-Identifier: GPL-3.0-or-later
"""Start Morse Trainer."""

from __future__ import annotations

import logging
import sys
import traceback

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from morse_trainer import __version__
from morse_trainer.paths import data_dir, resource_dir
from morse_trainer.ui.main_window import MainWindow
from morse_trainer.ui.theme import apply_theme

log = logging.getLogger("morse_trainer")


def _configure_logging() -> None:
    try:
        path = data_dir() / "morse-trainer.log"
        logging.basicConfig(
            filename=path,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:
        logging.basicConfig(level=logging.INFO)


def _excepthook(exc_type, exc, tb) -> None:
    log.error("Unhandled error\n%s", "".join(traceback.format_exception(exc_type, exc, tb)))
    text = (
        "Something unexpected went wrong. Morse Trainer kept your saved progress. "
        "If this keeps happening, the details are in the log in your Morse Trainer data folder."
    )
    app = QApplication.instance()
    if app is not None:
        QMessageBox.warning(None, "Morse Trainer", text)
    else:
        print(text, file=sys.stderr)


def main() -> None:
    _configure_logging()
    log.info("Morse Trainer %s starting", __version__)
    app = QApplication(sys.argv)
    app.setApplicationName("Morse Trainer")
    app.setApplicationDisplayName("Morse Trainer")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("WA1HCO")
    app.setDesktopFileName("morse-trainer")
    apply_theme(app)
    icon = resource_dir() / "morse-trainer.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    sys.excepthook = _excepthook
    window = MainWindow()
    window.show()
    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()
