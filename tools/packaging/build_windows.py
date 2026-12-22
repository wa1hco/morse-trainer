# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a single-file, windowed MorseTrainer executable with PyInstaller."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PNG = ROOT / "morse_trainer" / "resources" / "morse-trainer.png"
SPEC = Path(__file__).resolve().parent / "morse_trainer.spec"
ICO_SIZES = (16, 32, 48, 64, 128, 256)


def png_to_ico(png_path: Path, ico_path: Path) -> None:
    """Convert the app PNG to a multi-size ICO. Prefers Pillow, then Qt."""
    ico_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        _png_to_ico_pillow(png_path, ico_path)
        return
    except ImportError:
        pass
    _png_to_ico_qt(png_path, ico_path)


def _png_to_ico_pillow(png_path: Path, ico_path: Path) -> None:
    from PIL import Image

    image = Image.open(png_path).convert("RGBA")
    image.save(ico_path, format="ICO", sizes=[(size, size) for size in ICO_SIZES])


def _png_to_ico_qt(png_path: Path, ico_path: Path) -> None:
    from PySide6.QtGui import QImage

    image = QImage(str(png_path))
    if image.isNull():
        raise SystemExit(f"Could not read icon: {png_path}")
    if not image.save(str(ico_path), "ICO"):
        raise SystemExit(f"Could not write icon: {ico_path}")


def build() -> Path:
    if not PNG.is_file():
        raise SystemExit(f"Missing icon: {PNG}")
    ico_path = ROOT / "build" / "morse-trainer.ico"
    png_to_ico(PNG, ico_path)
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build" / "pyinstaller"),
        str(SPEC),
    ]
    subprocess.check_call(command, cwd=ROOT)
    exe_name = "MorseTrainer.exe" if sys.platform == "win32" else "MorseTrainer"
    exe_path = ROOT / "dist" / exe_name
    if not exe_path.is_file():
        raise SystemExit(f"Build finished but {exe_path} is missing")
    return exe_path


def main() -> None:
    exe_path = build()
    print(exe_path)


if __name__ == "__main__":
    main()
