<!-- SPDX-License-Identifier: GPL-3.0-or-later -->

# Developer tools

These are not used to install or start Morse Trainer.

- `run-tests.sh` runs the test suite.
- `make_icon.py` redraws `morse_trainer/resources/morse-trainer.png`.
- `save_screenshots.py` writes the pictures under `docs/screenshots`.
- `../packaging/build_windows.py` builds the standalone Windows executable.

From the project folder, with the development environment installed:

```bash
python3 -m pytest
QT_QPA_PLATFORM=offscreen python3 tools/dev/save_screenshots.py
```

`PYTHONPATH` must include the project folder when the package is not installed
into the environment. The desktop launcher does not need it.
