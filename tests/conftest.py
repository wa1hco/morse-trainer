# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep Qt off a real display when the tests import it."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
