<!-- SPDX-License-Identifier: GPL-3.0-or-later -->

# Design

Morse Trainer 1.0 is a receive-only CW trainer. The operator hears shaped
sidetone and types. Lessons, speed, scoring, and history are decided by
plain functions. The window and the sound card sit at the edges, so the
rules below can be tested without audio hardware.

## Layout

- `morse_trainer/morse` — ITU patterns, the Koch order, PARIS and Farnsworth timing
- `morse_trainer/audio` — raised-cosine tones and playback
- `morse_trainer/adaptive` — character weights, Koch/speed decisions, the listening check
- `morse_trainer/drills` — session state, copy-behind gate, callsigns and exchanges
- `morse_trainer/scoring` — points, levels, streak
- `morse_trainer/storage` — SQLite in the user data directory
- `morse_trainer/ui` — the desktop window

Progress is stored in `progress.sqlite` under the platform data directory
(`~/.local/share/morse-trainer` on Linux). The app creates it. There is
nothing to configure.

## Koch order

The course is the SuperMorse / G4FON order, which is the sequence most
often called the standard Koch order. It starts with K M, as Koch courses
do. LCWO uses a different order that also starts K M; this app does not,
so a lesson number matches G4FON and the common offline trainers.

```
K M R S U A P T L O W I . N J E F 0 Y , V G 5 / Q 9 Z H 3 8 B ? 4 2 7 C 1 D 6 X =
```

That is 40 characters plus `=`, the prosign BT (dah-di-di-di-dah). The
lesson opens on the first two. A new character is appended; none are
removed. `+` (AR) is in the pattern table for completeness and is not in
the course.

## Timing

The standard word is PARIS plus the word gap after it: 50 units. At
character speed `c` (words per minute):

```
t_dit = 1.2 / c seconds
```

Inside a character the ratios stay 1 : 3 : 1 (dit, dah, intra-character
gap). Between characters and words, Farnsworth timing is used whenever
the effective speed `s` is slower than `c`. Of the 50 units in PARIS, 31
are dits, dahs, and intra-character gaps and stay at `t_dit`. The other
19 (four 3-unit character gaps and one 7-unit word gap) share whatever
time is left so the whole word lasts `60 / s` seconds:

```
t_fdit = (60 / s - 31 * t_dit) / 19
character gap = 3 * t_fdit
word gap     = 7 * t_fdit
```

When `s == c`, `t_fdit` equals `t_dit`. If a caller asks for an effective
speed above the character speed, it is clamped. A timeline does not add a
trailing word gap; the PARIS check adds `word_gap` itself.

Groups are 2, 3, 4, or 5 characters with character gaps, and a word gap
would separate groups if a space is present. New profiles start at 2.
A Groups session sends `session_size` groups (default 20). Each group is
still 2, 3, 4, or 5 characters, and that length does not change the
count. A Calls session sends `session_size` callsigns or exchanges
(default 20). Instant mode sends `session_size` characters, one at a
time, and waits. Reaction time is measured from the end of that
character. An answer that arrives while the character is still sounding
counts as immediate (latency 0), not as a negative number.

## Adaptive weighting

For each unlocked character, using the last 30 answers (fewer than 3
answers counts as still unknown, error rate 0.45 and latency norm 0.45):

```
error = 1 - recent accuracy
latency_norm = clamp(median correct latency / 1.5s, 0, 1)
weakness = 0.65 * error + 0.35 * latency_norm
weight = 1 + 4 * weakness
```

The newest Koch character is multiplied by 3. Each stored confusion
multiplies by `1 + min(0.75, 0.25 * confusions)`. A confusion is a miss
whose answer is in the same look-alike group (E/I/S/H/5, T/M/O/0,
D/B/6, and the other groups in `selector.py`).

After that, if a character has a look-alike that is weak (error at least
0.40 with 3 or more samples, or any stored confusion), its weight is
multiplied by 1.5. Selection is weighted random, so strong characters
still appear.

Weighting alone is not enough once the lesson holds many characters: a
20-character Instant session would otherwise hear the newest sound only
once or twice. Each session therefore reserves several copies of the
newest character, spread through the round. A full session aims for five
copies. A shorter session scales that down toward two copies, so the new
sound is drilled without turning the session into one repeated letter.
Calls that draw real tokens prefer
a token containing the newest character until that count is met. If the
open alphabet cannot spell such a token, the newest character is mixed
into a call so punctuation and other rare sounds still get practice.

## When a session changes the lesson

A session shorter than 20 character answers does not move anything.
That count is characters in every drill. A finished Groups session is
20 groups (40 to 100 characters) and a finished Calls session is 20
callsigns, so both are long enough to be judged.

Koch advance, when automatic lessons are on and the set is incomplete:

- session accuracy at least the threshold (default 90%)
- the newest character is at 80% or better, from at least 5 copies in
  this session, or from the recent window when this session heard it
  fewer times (or not at all) and did not show it weak
- every character with at least 3 answers in the session is at 70% or better

A newest character below 80% in the current session still holds the
lesson, even if earlier sessions were clean. Character speed stays
manual. Automatic speed only moves Farnsworth spacing.

That adds the next character and does not change speed. A qualifying
Koch session is never held back for a speed step, so the lesson cannot
stall on a milestone.

Character speed is the operator's manual target and is never raised or
lowered by a finished session. Automatic speed, when it is on, only
moves Farnsworth spacing (`eff_wpm`). The speed bar is 92% accuracy and
a median correct latency of 1.25 seconds or less. A session that meets
that bar, and did not just add a character, tightens spacing by 1 WPM
toward `min(character speed, ceiling)`. During the Koch course, a
session that is accurate but not yet ready to add a character keeps the
lesson where it is. Automatic tightening stops at that cap (ceiling
default 40). The operator can still set either speed by hand.

Below 65% with at least 20 character answers, overall speed drops by 1
WPM, not below 6. Character speed is not slowed, and no character is
locked again.

Only one lesson-or-spacing change is applied per session. Groups length
is separate: after a Groups session of at least 20 character answers at
the mastery threshold, automatic grouping steps 2 → 3 → 4 → 5. A
finished session of 20 groups always has those answers. The operator
can pick 2, 3, 4, or 5 on the practice screen at any time.

## Copy behind

Copy behind is an intermediate drill, meant for after 3–5 character
groups feel comfortable. The default lag is 1. A session is split into
short bursts of 4 to 6 characters, with a pause and review between
bursts, totaling about one session of characters. It is not one
continuous 20-character stream.

A key for the next untyped character is committed only when the sender is
`lag` characters ahead of it:

```
started > typed + lag
```

`started` is how many characters have begun to sound. Lag 1 means you
type character N while character N+1 has started. Lag 2 waits until
character N+2 has started.

If the character has already started but the lag is not yet satisfied,
the key is held and committed in order when the gate opens. That keeps a
fast typist in sync. A key for a character that has not started is
rejected and is not scored. Heard start times are checked on each key,
so a press that lands between audio polls still counts.

When the stream finishes, the gate opens so the last `lag` characters
can still be copied. Latency in this drill is measured from the moment
the key became legal (the start of the character `lag` ahead), not from
the end of the character being copied. The intentional wait is not
treated as a slow reaction.

## Scoring

A miss scores 0 and clears the combo. It never subtracts.

A correct character scores:

```
10
+ character speed (the WPM number)
+ up to 20 for a quick answer (full at 0.4s or faster, none at 2.0s or slower)
+ 1 for each earlier step of the current combo, capped at +20
```

An answer with no timing measurement gets no quickness points. XP for
the session equals the score. Level 1 starts at 0 XP. Reaching level
`n` takes `150 * (n-1) * n / 2` XP total (level 2 at 150, level 3 at
450, level 4 at 900).

A day counts toward the streak once 10 characters have been answered.
The same day does not add another. A gap starts the streak over at 1.

Personal bests for speed require a session of at least 10 answers at
90% or better. The best score and the best combo update from any
finished session that saved a score.

Mastery colors use the recent window once there are 3 answers: under
70% red, under 90% amber, 90% or better green. Gold needs at least 97%,
8 answers, and a median correct latency of 1 second or less. Locked
characters stay dim.

## Listening check

Six rounds at most, eight characters each, drawn from the whole Koch
alphabet. It starts at 20 WPM characters and 10 WPM overall.

- 87.5% or better and the overall speed is still below the character
  speed: overall speed +2
- 87.5% or better and the speeds already match: both +2
- under 62.5%: overall speed −2, or character speed −2 once overall is
  already at 6
- otherwise the speed stays

The check stops after 6 rounds, or after 3 rounds when two in a row are
under 62.5%, or when a round at 40/40 WPM is still at 87.5% or better.

The recommendation:

- mean accuracy under 50%: lesson of K and M, 20/8 WPM
- mean accuracy at least 80% and at most 30% of the heard characters
  under 80%: the full set, at the fastest round that reached 80%
- otherwise: open the lesson through the first weak character in Koch
  order, at the measured speed (character speed at least 18 when the
  plateau was already 15 or faster)

Accepting the plan writes those settings and keeps the check's answers
in the character history, so the weak ones are already weighted.

## Audio

Tones are sine waves with a raised-cosine (Hann) rise and fall, default
5 ms, so each element starts and ends at silence. Sample rate is 48 kHz.
The volume slider maps to a peak amplitude of `0.4 * (slider/100)^1.2`.
Playback uses a low-latency output stream. Automatic selection prefers
the desktop sink named ``default``, then ``pipewire``, ``pulse``, and
``sysdefault``, because those follow the volume applet. If none of those
exist, the host API default is used (the usual Windows and macOS case).
HDMI and DisplayPort outputs are skipped unless they are the only devices
that can play; PortAudio often lists a silent laptop HDMI port first and
reports no default. A device chosen in Settings is stored by name as well
as index, so it still matches after the list is renumbered, and an
explicit HDMI choice is kept. Heard times add the stream's reported
output latency. Reaction times are consistent within a session and are
only approximate to the sound-card buffer, on the order of tens of
milliseconds.

If no output device can be opened, the window explains that in plain
language and does not start the drill.

## Sharing progress

The working copy is always the local SQLite file. The sync folder, chosen
in Settings, never holds that database. Inside it the app keeps
`morse-trainer/machines/<machine-id>.json`, one document per computer.

A document is the finished sessions and attempts that started on that
computer, plus the lesson size and speeds at the time of export. Each
session and attempt has a random id that stays the same forever, so
importing the same file again does not create a second copy. Files are
written to a temporary name, flushed, and renamed into place. A file that
is not valid JSON, including a half-written temporary file, is skipped.

On startup, at the end of a session, and when the window closes, the app
reads every other computer's document, adds anything it does not already
have, and rebuilds the totals from the combined history:

- XP is the sum of finished session scores, and the level follows that total.
- The streak counts qualifying days (10 or more answers) from either
  computer. The current run is the consecutive days ending on the latest
  practice day. The longest run is remembered separately.
- Per-character totals, recent accuracy, and confusions are replayed from
  every attempt in time order.
- The Koch lesson is the furthest either computer has reached. It does not
  move backwards.
- Character speed and overall speed follow the newest saved decision.

If the folder is missing or cannot be read, nothing is raised as a dialog.
The status line says the folder is not available and local training
continues. The next successful sync catches up.

Opening the database twice on one computer is refused. The second copy
does not write and does not sync. A progress reset on one computer records
the time of the reset in that computer's document so older sessions from
that computer are not imported back.

## What this version does not do

Sending with a key or paddle, on-air rig control, and prosigns beyond
the Koch set are out of scope. The Mac and Windows launchers start the
same program; the installer that creates a menu entry and a desktop icon
is written for a Linux desktop. Windows users can also run the frozen
`MorseTrainer.exe` from Releases. That build reads the icon from the
PyInstaller bundle (`sys._MEIPASS`) and includes PortAudio.
