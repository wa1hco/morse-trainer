# SPDX-License-Identifier: GPL-3.0-or-later
"""Where the app keeps its own files. Callers do not configure this."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def data_dir() -> Path:
    """Directory for the progress database and log.

    An override exists for tests. The desktop app never asks the operator
    to set it.
    """
    override = os.environ.get("MORSE_TRAINER_DATA_DIR")
    if override:
        path = Path(override).expanduser()
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        path = base / "morse-trainer"
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / "morse-trainer"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        path = base / "morse-trainer"
    path.mkdir(parents=True, exist_ok=True)
    return path


def resource_dir() -> Path:
    return Path(__file__).resolve().parent / "resources"
