#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Developer test runner. Not part of the desktop install.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
if [[ -x "$ROOT/.venv/bin/pytest" ]]; then
  exec "$ROOT/.venv/bin/pytest"
fi
exec python3 -m pytest
