# SPDX-License-Identifier: GPL-3.0-or-later
"""Resource lookup from a source checkout and from a frozen bundle."""

from __future__ import annotations

import sys
from pathlib import Path

from morse_trainer.paths import resource_dir


def test_resource_dir_from_source_contains_the_icon():
    path = resource_dir()
    assert path.is_dir()
    assert (path / "morse-trainer.png").is_file()
    assert path == Path(__file__).resolve().parents[1] / "morse_trainer" / "resources"


def test_resource_dir_uses_meipass_when_frozen(monkeypatch, tmp_path: Path):
    bundled = tmp_path / "morse_trainer" / "resources"
    bundled.mkdir(parents=True)
    (bundled / "morse-trainer.png").write_bytes(b"png")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert resource_dir() == bundled
    assert (resource_dir() / "morse-trainer.png").is_file()


def test_resource_dir_falls_back_to_resources_folder_in_the_bundle(monkeypatch, tmp_path: Path):
    bundled = tmp_path / "resources"
    bundled.mkdir()
    (bundled / "morse-trainer.png").write_bytes(b"png")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert resource_dir() == bundled


def test_resource_dir_uses_the_executable_folder_when_meipass_is_absent(monkeypatch, tmp_path: Path):
    exe = tmp_path / "MorseTrainer.exe"
    exe.write_bytes(b"exe")
    bundled = tmp_path / "morse_trainer" / "resources"
    bundled.mkdir(parents=True)
    (bundled / "morse-trainer.png").write_bytes(b"png")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    assert resource_dir() == bundled
