<!-- SPDX-License-Identifier: GPL-3.0-or-later -->

# Morse Trainer

A desktop trainer for copying Morse code by ear. It plays clean CW tones, you type what you hear, and it keeps track of your speed, accuracy, and the characters that still need work.

Built for station WA1HCO. It is free software under the GNU GPL.

![Practice screen](docs/screenshots/practice.png)

## Install the icon

1. Open the Files app and go to the Morse Trainer folder, then into `scripts`.
2. Double-click **install-desktop.sh** (Install Morse Trainer).
3. If Ubuntu asks whether to run it, choose Run. If it opens as a page of text, close it, right-click the file, open Properties, allow executing the file, and double-click it again.
4. The first time, you may be asked for your password so the audio pieces can be added. That is expected. Setup can take a few minutes.
5. When it finishes, open **Morse Trainer** from the applications menu, or double-click the Morse Trainer icon on the desktop.

Windows, no Python needed: open the [Releases](https://github.com/wa1hco/morse-trainer/releases) page, download **MorseTrainer.exe**, and double-click it. If Windows SmartScreen appears, choose **More info**, then **Run anyway**. That prompt appears because the file is not signed.

Windows, from this folder: double-click `morse-trainer.bat` in the scripts folder.

Mac: double-click `morse-trainer.command` in the scripts folder.

More about those files is in [scripts/README.md](scripts/README.md).

## Start training

Open Morse Trainer. The first time, choose **Check my speed** for a short listening test, or **Start with K and M** to begin the lessons.

![First visit](docs/screenshots/welcome.png)

Pick a drill on the left, then press **Start** (or Enter). Type what you hear. Press Esc when you want to stop. Progress is saved on this computer automatically. Nothing is uploaded.

![Listening](docs/screenshots/listening.png)

### Drills

- **Instant** — one character at a time. Good for learning the sound and seeing how quickly you answer.
- **Groups** — short random groups. They start at 2 characters and can grow to 3, 4, then 5. A session is 20 groups at whatever length you pick. Pick the length on the practice screen whenever you want.
- **Calls** — callsigns (including WA1HCO), signal reports such as 5NN, serial numbers, and section abbreviations. A session is 20 callsigns. Until enough characters are unlocked, this uses short practice groups from the letters you already have.
- **Copy behind** — an intermediate drill. Short bursts stay one character ahead of your typing by default. Use it once 3–5 character groups feel comfortable. Set how far behind with the control that appears for this drill. If you type a character a moment early, the key is held and counts when the tone gets ahead.

While a drill is running you do not need the mouse. F1 through F4 pick a drill before you start. Enter replays the current character in Instant, and submits an answer in Groups and Calls. Backspace undoes a character before you submit. Esc stops.

### Speed

Character speed is how fast each letter sounds. Overall speed is how fast the letters follow each other. Beginners keep the character speed up (20 or faster) so each character is one sound, and let the spacing stay wider. Both can be changed before you press Start. Character speed stays where you set it. Automatic speed, when it is on, only tightens the spacing, and never past character speed.

An Instant session is about 20 characters, and Copy behind is about 20 characters split into short bursts. A Groups session is 20 groups, and a Calls session is 20 callsigns. At 90% or better, the next Koch character joins the lesson. A strong, quick session can tighten the spacing by 1 WPM. A rough session only widens the spacing. Characters are never taken away.

![End of a session](docs/screenshots/session.png)

### Listening check

**Check my speed**, on the first screen or under Settings, plays several short rounds and suggests a lesson and a speed. You can accept that plan or keep what you already have.

![Listening check](docs/screenshots/listening-check.png)

## If something goes wrong

- **No audio device** — plug in speakers or headphones, wait a moment, and press Start again. If you use a USB headset or a radio interface, open Settings and choose it under Advanced.
- **The icon does nothing** — double-click Install Morse Trainer again.
- **A password prompt** — that is the computer allowing audio support to be installed the first time.
- **Volume is all the way down, or the wrong speaker is playing** — move the Volume slider. In Settings, press Test sound next to the output device. Automatic follows the system output and skips HDMI ports when another speaker is available. A device you pick there is remembered.

## Your progress

Scores, the daily streak, and per-character results are saved on this computer. Gold on the character grid is mastered, green is solid, amber needs practice, red needs work, and dim characters are not in the lesson yet. Hover a character for the recent accuracy and response time.

To use the same progress on two computers, open Settings and choose your sync folder, the same shared folder on each computer. On the desktop that can be the shared drive. On the laptop, choose that same share wherever it is mounted there. Pick the shared folder itself, not a folder the trainer created inside it.

Each computer keeps its own copy. Morse Trainer updates the shared folder when you open it, when a session ends, and when you close it. If the laptop is away and the folder is not there, keep training. A short line at the bottom of the window says so, and the two computers catch up the next time the folder is available. A day you practice on either computer counts toward the same streak.

![Progress](docs/screenshots/progress.png)

Removing the desktop icon does not delete that progress.

## License

Morse Trainer is free software, licensed under the GNU General Public License, version 3 or (at your option) any later version (`GPL-3.0-or-later`). See [LICENSE](LICENSE) for the full license text.

## Developer

The sections above are everything an operator needs. This section is for people changing the program.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

The desktop launcher sets up its own virtual environment and installs the package. You do not need to export `PYTHONPATH` for that path.

Environment variables, for tests and development only:

- `MORSE_TRAINER_DATA_DIR` — override the progress folder
- `QT_QPA_PLATFORM=offscreen` — draw the window without a display
- `CI` — skip the live audio-device test so a headless run stays quiet
- `MORSE_TRAINER_AUDIO_TEST=1` — actually open the sound card in that test

Headless runs skip the live playback test. Timing, Koch, scoring, and rendered-tone checks do not need a sound card.

`tools/dev/run-tests.sh` runs the suite. `tools/dev/save_screenshots.py` and `tools/dev/make_icon.py` are developer utilities. `tools/packaging/build_windows.py` builds the standalone Windows executable. Architecture notes are in [docs/DESIGN.md](docs/DESIGN.md).

`--version` prints the version. `--self-test` imports PySide6, numpy, and sounddevice, checks the bundled icon, and exits without opening a window.
