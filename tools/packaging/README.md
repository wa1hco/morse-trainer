<!-- SPDX-License-Identifier: GPL-3.0-or-later -->

# Packaging

`build_windows.py` writes a single-file, windowed `MorseTrainer.exe`.
The operator downloads that file from GitHub Releases and double-clicks it.
Python is not required on that computer.

From a development checkout:

```bash
python -m pip install -e ".[packaging]"
python tools/packaging/build_windows.py
dist/MorseTrainer.exe --self-test
```

The build converts `morse_trainer/resources/morse-trainer.png` to an `.ico`
with Pillow, or with Qt if Pillow is not installed. It bundles
`morse_trainer/resources` and the PortAudio library that ships with
`sounddevice`. `--self-test` imports PySide6, numpy, and sounddevice,
loads PortAudio, and checks that the icon is present, then exits without
opening a window.
