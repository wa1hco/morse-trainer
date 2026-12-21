#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Double-click this on a Mac. It opens Morse Trainer.

set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=common.sh
source "$ROOT/scripts/common.sh"
setup_environment "$ROOT"
exec "$ROOT/.venv/bin/morse-trainer"
