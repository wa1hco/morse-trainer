# SPDX-License-Identifier: GPL-3.0-or-later
"""The Windows packaging files stay in the tree and carry the license header."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD_SCRIPT = ROOT / "tools" / "packaging" / "build_windows.py"


def _load_build_windows():
    spec = importlib.util.spec_from_file_location("morse_trainer_build_windows", BUILD_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_windows_packaging_files_exist():
    spec = (ROOT / "tools" / "packaging" / "morse_trainer.spec").read_text(encoding="utf-8")
    script = BUILD_SCRIPT.read_text(encoding="utf-8")
    assert "SPDX-License-Identifier: GPL-3.0-or-later" in spec.splitlines()[0]
    assert "SPDX-License-Identifier: GPL-3.0-or-later" in script.splitlines()[0]
    assert "MorseTrainer" in spec
    assert "console=False" in spec
    assert "morse_trainer/resources" in spec
    assert "_sounddevice_data" in spec
    assert "portaudio-binaries" in spec
    assert "png_to_ico" in script


def test_windows_batch_launcher_skips_repeat_installs():
    text = (ROOT / "scripts" / "morse-trainer.bat").read_text(encoding="utf-8")
    assert ".morse-trainer-stamp" in text
    assert "NEED_SETUP" in text
    assert "pip install -e" in text


def test_png_to_ico_writes_an_ico(tmp_path: Path):
    module = _load_build_windows()
    dest = tmp_path / "morse-trainer.ico"
    module.png_to_ico(ROOT / "morse_trainer" / "resources" / "morse-trainer.png", dest)
    assert dest.is_file()
    assert dest.stat().st_size > 0
    assert dest.read_bytes()[:4] == b"\x00\x00\x01\x00"
