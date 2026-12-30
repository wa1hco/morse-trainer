# SPDX-License-Identifier: GPL-3.0-or-later
"""Lesson and speed changes after a finished session."""

from __future__ import annotations

from dataclasses import dataclass

from morse_trainer.morse.code import KOCH_ORDER

# Character answers, in every drill. A finished Groups session is 20 groups
# and a finished Calls session is 20 callsigns, so both clear this bar.
MIN_ANSWERS = 20
NEWEST_MIN_ATTEMPTS = 5
NEWEST_MIN_ACCURACY = 0.80
CHAR_FLOOR_ATTEMPTS = 3
CHAR_FLOOR_ACCURACY = 0.70
SPEED_ACCURACY = 0.92
SPEED_MAX_LATENCY = 1.25
EASE_ACCURACY = 0.65
EFF_FLOOR = 6
GROUP_MIN = 2
GROUP_MAX = 5


@dataclass(frozen=True)
class CharSample:
    attempts: int
    correct: int

    @property
    def accuracy(self) -> float:
        if self.attempts <= 0:
            return 0.0
        return self.correct / self.attempts


@dataclass(frozen=True)
class SessionSnapshot:
    answered: int
    correct: int
    per_char: dict[str, CharSample]
    newest: str | None
    median_correct_latency: float | None
    unlocked_count: int
    char_wpm: int
    eff_wpm: int
    newest_prior: CharSample | None = None


@dataclass(frozen=True)
class ProgressDecision:
    unlocked_count: int
    char_wpm: int
    eff_wpm: int
    unlocked_char: str | None
    message: str
    kind: str  # "koch", "speed_up", "ease", "hold", "ceiling"


def evaluate_progress(
    snap: SessionSnapshot,
    *,
    auto_koch: bool = True,
    auto_speed: bool = True,
    ceiling: int = 40,
    koch_threshold: float = 0.90,
) -> ProgressDecision:
    """Decide the single change a finished session earns.

    Character speed never moves on its own. A qualifying Koch session adds
    the next character and does not change spacing, so a new sound can
    settle. Automatic speed, when it is on, only tightens Farnsworth
    spacing by 1 WPM toward ``min(char_wpm, ceiling)``. A rough session
    eases spacing by 1 WPM and never takes a character away.
    """
    hold = ProgressDecision(
        unlocked_count=snap.unlocked_count,
        char_wpm=snap.char_wpm,
        eff_wpm=snap.eff_wpm,
        unlocked_char=None,
        message="",
        kind="hold",
    )
    if snap.answered < MIN_ANSWERS:
        return _say(hold, "A little short to change the lesson. A full session gives a fair reading.")

    accuracy = snap.correct / snap.answered if snap.answered else 0.0
    newest_ok = _newest_ok(snap)
    others_ok = _others_ok(snap)
    incomplete = snap.unlocked_count < len(KOCH_ORDER)
    can_raise = snap.eff_wpm < min(snap.char_wpm, ceiling)
    latency_ok = (
        snap.median_correct_latency is not None
        and snap.median_correct_latency <= SPEED_MAX_LATENCY
    )
    koch_ready = (
        auto_koch
        and incomplete
        and accuracy >= koch_threshold
        and newest_ok
        and others_ok
    )
    wants_speed = auto_speed and accuracy >= SPEED_ACCURACY and latency_ok

    if koch_ready:
        char = KOCH_ORDER[snap.unlocked_count]
        return ProgressDecision(
            unlocked_count=snap.unlocked_count + 1,
            char_wpm=snap.char_wpm,
            eff_wpm=snap.eff_wpm,
            unlocked_char=char,
            message=f"{char} joins the lesson. Speed stays put so the new sound can settle.",
            kind="koch",
        )

    if auto_koch and incomplete and accuracy >= koch_threshold and not newest_ok:
        name = snap.newest or "The newest character"
        return _say(
            hold,
            f"Accuracy is there. {name} needs a few more clean repeats before a new character joins.",
        )

    if auto_koch and incomplete and accuracy >= koch_threshold and not others_ok:
        return _say(
            hold,
            "Close. A few characters in this set are still shaky, so the lesson stays where it is.",
        )

    if wants_speed and can_raise:
        return _tighten_spacing(snap, ceiling)

    if wants_speed and not can_raise:
        if snap.eff_wpm >= snap.char_wpm:
            return _say(
                hold,
                "Spacing is already as tight as character speed. "
                "Character speed stays where you set it. "
                "Raise Character speed yourself if you want faster letters.",
                kind="ceiling",
            )
        return _say(
            hold,
            "You're at the top of the automatic spacing range. "
            "Raise the ceiling in Advanced settings if you want tighter spacing.",
            kind="ceiling",
        )

    if auto_speed and accuracy < EASE_ACCURACY and snap.eff_wpm > EFF_FLOOR:
        new_eff = snap.eff_wpm - 1
        return ProgressDecision(
            unlocked_count=snap.unlocked_count,
            char_wpm=snap.char_wpm,
            eff_wpm=new_eff,
            unlocked_char=None,
            message=(
                f"Spacing eased to {new_eff} WPM so the characters stay clear. "
                f"They are still sent at {snap.char_wpm} WPM."
            ),
            kind="ease",
        )

    if auto_speed and accuracy < EASE_ACCURACY:
        return _say(
            hold,
            "This pace is stubborn. Short sessions will loosen the characters that are sticking.",
        )

    return _say(hold, "Solid session. Same speed next time — steady beats heroic.")


def next_group_length(
    current: int,
    *,
    mode: str,
    auto: bool,
    answered: int,
    accuracy: float,
    threshold: float = 0.90,
) -> tuple[int, str]:
    """Step Groups from 2 toward 5 after a mastered session at this length.

    ``answered`` counts characters. A finished session of 20 groups has at
    least 40, so the step is judged on the whole session.
    """
    length = _clamp_group(current)
    if mode != "groups" or not auto or length >= GROUP_MAX:
        return length, ""
    if answered < MIN_ANSWERS or accuracy < threshold:
        return length, ""
    stepped = length + 1
    return stepped, f"Groups grow to {stepped} characters next time."


def _clamp_group(value: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return GROUP_MIN
    return max(GROUP_MIN, min(GROUP_MAX, number))


def _tighten_spacing(snap: SessionSnapshot, ceiling: int) -> ProgressDecision:
    new_eff = min(snap.eff_wpm + 1, snap.char_wpm, ceiling)
    return ProgressDecision(
        unlocked_count=snap.unlocked_count,
        char_wpm=snap.char_wpm,
        eff_wpm=new_eff,
        unlocked_char=None,
        message=(
            f"Spacing tightens to {new_eff} WPM. "
            f"Characters stay at {snap.char_wpm} WPM."
        ),
        kind="speed_up",
    )


def _newest_ok(snap: SessionSnapshot) -> bool:
    """True when the newest character is solid enough to add the next one.

    Five copies at 80% in this session still clear the bar. A thin session
    can also clear it when the recent window already showed that mastery,
    as long as this session did not just show the newest character weak.
    """
    if not snap.newest:
        return False
    sample = snap.per_char.get(snap.newest)
    session_attempts = sample.attempts if sample is not None else 0
    session_accuracy = sample.accuracy if sample is not None else 0.0
    if session_attempts > 0 and session_accuracy < NEWEST_MIN_ACCURACY:
        return False
    if session_attempts >= NEWEST_MIN_ATTEMPTS and session_accuracy >= NEWEST_MIN_ACCURACY:
        return True
    prior = snap.newest_prior
    if (
        prior is not None
        and prior.attempts >= NEWEST_MIN_ATTEMPTS
        and prior.accuracy >= NEWEST_MIN_ACCURACY
    ):
        return True
    return False


def _others_ok(snap: SessionSnapshot) -> bool:
    unlocked = set(KOCH_ORDER[: snap.unlocked_count])
    for char, sample in snap.per_char.items():
        if char not in unlocked:
            continue
        if sample.attempts >= CHAR_FLOOR_ATTEMPTS and sample.accuracy < CHAR_FLOOR_ACCURACY:
            return False
    return True


def _say(decision: ProgressDecision, message: str, kind: str = "hold") -> ProgressDecision:
    return ProgressDecision(
        unlocked_count=decision.unlocked_count,
        char_wpm=decision.char_wpm,
        eff_wpm=decision.eff_wpm,
        unlocked_char=None,
        message=message,
        kind=kind,
    )
