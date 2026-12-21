# SPDX-License-Identifier: GPL-3.0-or-later
"""International Morse patterns and the Koch lesson order.

The order is the widely used SuperMorse / G4FON Koch sequence, which starts
K M, followed by BT (``=``) so the break prosign is in the course. See
docs/DESIGN.md for why this sequence was chosen over the LCWO variant.
"""

from __future__ import annotations

# ITU-R patterns. "." is a dit, "-" is a dah.
MORSE: dict[str, str] = {
    "A": ".-",
    "B": "-...",
    "C": "-.-.",
    "D": "-..",
    "E": ".",
    "F": "..-.",
    "G": "--.",
    "H": "....",
    "I": "..",
    "J": ".---",
    "K": "-.-",
    "L": ".-..",
    "M": "--",
    "N": "-.",
    "O": "---",
    "P": ".--.",
    "Q": "--.-",
    "R": ".-.",
    "S": "...",
    "T": "-",
    "U": "..-",
    "V": "...-",
    "W": ".--",
    "X": "-..-",
    "Y": "-.--",
    "Z": "--..",
    "0": "-----",
    "1": ".----",
    "2": "..---",
    "3": "...--",
    "4": "....-",
    "5": ".....",
    "6": "-....",
    "7": "--...",
    "8": "---..",
    "9": "----.",
    ".": ".-.-.-",
    ",": "--..--",
    "?": "..--..",
    "/": "-..-.",
    "=": "-...-",  # BT, the break
    "+": ".-.-.",  # AR, end of message; not in the Koch course
}

# 40-character SuperMorse/G4FON order, then BT.
KOCH_ORDER = "KMRSUAPTLOWI.NJEF0Y,VG5/Q9ZH38B?427C1D6X="


def normalize_char(ch: str) -> str | None:
    """Return the Morse-table key for a typed character, or None."""
    if not ch or len(ch) != 1:
        return None
    key = ch.upper()
    if key in MORSE:
        return key
    return None


def pattern_for(ch: str) -> str:
    key = normalize_char(ch)
    if key is None:
        raise KeyError(ch)
    return MORSE[key]


def unlocked_alphabet(count: int) -> str:
    """Prefix of the Koch order. Count is clamped to the course."""
    count = max(0, min(int(count), len(KOCH_ORDER)))
    return KOCH_ORDER[:count]


def lesson_label(count: int) -> str:
    """Plain description of how far the Koch course has opened."""
    count = max(0, min(int(count), len(KOCH_ORDER)))
    if count <= 0:
        return "No characters yet"
    newest = KOCH_ORDER[count - 1]
    if count >= len(KOCH_ORDER):
        return f"Full set, through {newest}"
    return f"Through {newest} ({count} characters)"
