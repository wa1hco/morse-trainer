# SPDX-License-Identifier: GPL-3.0-or-later
# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for a single-file, windowed MorseTrainer build."""

from pathlib import Path

import sounddevice

ROOT = Path(SPECPATH).resolve().parent.parent
ICON = ROOT / "build" / "morse-trainer.ico"
RESOURCES = ROOT / "morse_trainer" / "resources"

datas = [(str(RESOURCES), "morse_trainer/resources")]
binaries = []
hiddenimports = [
    "sounddevice",
    "_sounddevice",
    "numpy",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
]

# Windows and macOS wheels ship PortAudio next to sounddevice.py.
# sounddevice is a module, not a package, so collect_all() cannot see it.
_sd_dir = Path(sounddevice.__file__).resolve().parent
_pa_dir = _sd_dir / "_sounddevice_data" / "portaudio-binaries"
if _pa_dir.is_dir():
    hiddenimports.append("_sounddevice_data")
    _dest = "_sounddevice_data/portaudio-binaries"
    for _lib in sorted(_pa_dir.glob("libportaudio*.*")):
        binaries.append((str(_lib), _dest))
    _readme = _pa_dir / "README.md"
    if _readme.is_file():
        datas.append((str(_readme), _dest))

a = Analysis(
    [str(ROOT / "morse_trainer" / "__main__.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MorseTrainer",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON) if ICON.is_file() else None,
)
