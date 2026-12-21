# SPDX-License-Identifier: GPL-3.0-or-later
"""One practice session: what is sent, what is typed, and what it scores.

The audio player and the window call into this. Nothing here touches the
sound card or the screen, so a session can be run from a test.
"""

from __future__ import annotations

import random
import statistics
from dataclasses import dataclass, field

from morse_trainer.adaptive.progression import (
    CharSample,
    ProgressDecision,
    SessionSnapshot,
    evaluate_progress,
    next_group_length,
)
from morse_trainer.adaptive.selector import CharMemory, is_confusable_pair, select_character
from morse_trainer.drills.content import choose_token
from morse_trainer.drills.copy_behind import CopyBehindState
from morse_trainer.model import (
    COPY_BEHIND,
    GROUPS,
    INSTANT,
    WORDS,
    AttemptRecord,
    Settings,
)
from morse_trainer.morse.code import KOCH_ORDER, normalize_char, unlocked_alphabet
from morse_trainer.scoring.score import points_for_answer


@dataclass(frozen=True)
class Prompt:
    text: str
    expected: tuple[str, ...]


@dataclass(frozen=True)
class GradedItem:
    expected: str
    typed: str


@dataclass
class DrillEvent:
    accepted: bool = False
    hold: bool = False
    replay: bool = False
    item_complete: bool = False
    session_complete: bool = False
    needs_prompt: bool = False
    points: int = 0
    score: int = 0
    combo: int = 0
    buffer: str = ""
    reveal: str | None = None
    marks: tuple[bool, ...] = ()
    new_attempts: tuple[AttemptRecord, ...] = ()
    correct: bool | None = None


@dataclass
class SessionSummary:
    mode: str
    answered: int
    correct: int
    score: int
    best_combo: int
    char_wpm: int
    eff_wpm: int
    accuracy: float
    decision: ProgressDecision
    review: tuple[GradedItem, ...] = ()
    attempts: tuple[AttemptRecord, ...] = ()
    next_group_length: int | None = None
    group_message: str = ""
    items_answered: int = 0
    items_correct: int = 0
    target_items: int = 0

    @property
    def xp(self) -> int:
        return self.score

    def progress_headline(self) -> str:
        """Result line in the unit this drill counts."""
        if self.mode == GROUPS:
            return _item_headline(self, "group", "groups")
        if self.mode == WORDS:
            return _item_headline(self, "call", "calls")
        return f"{self.correct} of {self.answered}"


COPY_CHUNK_MIN = 4
COPY_CHUNK_MAX = 6


def items_for(mode: str, session_size: int, _group_length: int = 2) -> int:
    """How many prompts a session sends.

    Instant counts characters. Groups counts groups, so a session length of
    20 is 20 groups whether each group is 2 characters or 5. Calls counts
    callsigns the same way. Copy behind still totals about ``session_size``
    characters, split into short bursts.

    The group-length argument is the width of each group. That width is
    applied when the group is built, so a session of 20 is still 20 groups.
    """
    count = int(session_size)
    if mode in (INSTANT, GROUPS, WORDS):
        return count
    if mode == COPY_BEHIND:
        return len(plan_copy_chunks(count))
    raise ValueError(mode)


def _item_headline(summary: SessionSummary, singular: str, plural: str) -> str:
    total = summary.target_items
    total_noun = singular if total == 1 else plural
    if summary.items_answered >= total and total > 0:
        return f"{summary.items_correct} of {total} {total_noun}"
    finished = summary.items_answered
    finished_noun = singular if finished == 1 else plural
    return (
        f"{summary.items_correct} of {finished} {finished_noun}"
        f" · {finished} of {total} {total_noun}"
    )


def plan_copy_chunks(session_size: int, rng: random.Random | None = None) -> tuple[int, ...]:
    """Split a session into short copy-behind bursts of 4 to 6 characters."""
    picker = rng or random.Random(0)
    target = max(COPY_CHUNK_MIN, int(session_size))
    lengths: list[int] = []
    total = 0
    while total < target:
        remaining = target - total
        if COPY_CHUNK_MIN <= remaining <= COPY_CHUNK_MAX:
            lengths.append(remaining)
            break
        if remaining < COPY_CHUNK_MIN:
            if lengths and lengths[-1] + remaining <= COPY_CHUNK_MAX:
                lengths[-1] += remaining
            else:
                lengths.append(max(COPY_CHUNK_MIN, remaining))
            break
        choice = picker.choice((4, 5, 5, 6))
        leftover = remaining - choice
        if 0 < leftover < COPY_CHUNK_MIN and remaining <= COPY_CHUNK_MAX + COPY_CHUNK_MIN:
            first = min(COPY_CHUNK_MAX, max(COPY_CHUNK_MIN, remaining // 2))
            lengths.append(first)
            total += first
            continue
        lengths.append(choice)
        total += choice
    return tuple(lengths or (COPY_CHUNK_MIN,))


@dataclass
class DrillEngine:
    mode: str
    settings: Settings
    memories: dict[str, CharMemory] = field(default_factory=dict)
    rng: random.Random = field(default_factory=random.Random)

    def __post_init__(self) -> None:
        self.alphabet = unlocked_alphabet(self.settings.koch_unlocked)
        if not self.alphabet:
            self.alphabet = "KM"
        self.newest = self.alphabet[-1]
        self._copy_chunks: tuple[int, ...] = ()
        if self.mode == COPY_BEHIND:
            self._copy_chunks = plan_copy_chunks(self.settings.session_size, self.rng)
            self.target_items = len(self._copy_chunks)
        else:
            self.target_items = items_for(
                self.mode, self.settings.session_size, self.settings.group_length
            )
        self.item_index = 0
        self.items_correct = 0
        self.score = 0
        self.combo = 0
        self.best_combo = 0
        self.answered = 0
        self.correct_n = 0
        self.accepting = True
        self.running = False
        self.current: Prompt | None = None
        self._typed: list[tuple[str, float]] = []
        self._starts: list[float] = []
        self._ends: list[float] = []
        self._copy: CopyBehindState | None = None
        self._attempts: list[AttemptRecord] = []
        self._review: list[GradedItem] = []
        self._per_char: dict[str, list[bool]] = {}
        self._using_real_words = True

    def start(self) -> Prompt:
        self.running = True
        self.accepting = True
        prompt = self._make_prompt()
        self.current = prompt
        return prompt

    def pause_input(self) -> None:
        self.accepting = False

    def resume_input(self) -> None:
        self.accepting = True

    def arm_times(self, starts: list[float], ends: list[float]) -> None:
        self._starts = list(starts)
        self._ends = list(ends)

    def note_started(self, index: int) -> None:
        if self.mode == COPY_BEHIND and self._copy is not None:
            self._copy = self._copy.mark_started(index)

    def note_stream_complete(self) -> None:
        if self.mode == COPY_BEHIND and self._copy is not None:
            self._copy = self._copy.mark_complete()

    @property
    def held(self) -> int:
        if self._copy is None:
            return 0
        return self._copy.held

    @property
    def copy_ready(self) -> bool:
        return self._copy is not None and self._copy.accepts_input()

    @property
    def copy_chunk_label(self) -> str:
        if self.mode != COPY_BEHIND or not self._copy_chunks:
            return ""
        current = min(self.item_index + 1, len(self._copy_chunks))
        return f"Burst {current} of {len(self._copy_chunks)}"

    @property
    def item_label(self) -> str:
        """Where the current prompt sits, in the unit this drill counts."""
        total = self.target_items
        if total <= 0:
            return ""
        current = min(self.item_index + 1, total)
        if self.mode == GROUPS:
            return f"Group {current} of {total}"
        if self.mode == WORDS:
            return f"Call {current} of {total}"
        if self.mode == COPY_BEHIND:
            return self.copy_chunk_label
        return f"{current} of {total}"

    @property
    def progress_count(self) -> str:
        """Live counter. Groups and calls count finished prompts.

        Instant and copy behind keep correct characters over characters
        answered, which is the ratio those drills already show.
        """
        if self.mode in (GROUPS, WORDS):
            done = min(self.item_index, self.target_items)
            return f"{done} / {self.target_items}"
        return f"{self.correct_n} / {self.answered}"

    @property
    def buffer(self) -> str:
        return "".join(char for char, _when in self._typed)

    @property
    def using_real_words(self) -> bool:
        return self._using_real_words

    def handle_character(self, char: str, when: float) -> DrillEvent:
        if not self.running or not self.accepting or self.current is None:
            return DrillEvent(score=self.score, combo=self.combo, buffer=self.buffer)
        key = normalize_char(char)
        if key is None:
            return DrillEvent(score=self.score, combo=self.combo, buffer=self.buffer)
        if self.mode == COPY_BEHIND:
            return self._copy_key(key, when)
        if self.mode == INSTANT:
            return self._instant_key(key, when)
        self._typed.append((key, when))
        limit = len(self.current.expected)
        if self.mode == WORDS:
            limit = len(self.current.expected) + 2
        if len(self._typed) > limit:
            self._typed.pop()
            return DrillEvent(score=self.score, combo=self.combo, buffer=self.buffer)
        if self.mode == GROUPS and len(self._typed) == len(self.current.expected):
            return self._grade_buffer(when, trust_time=True)
        return DrillEvent(accepted=True, score=self.score, combo=self.combo, buffer=self.buffer)

    def handle_enter(self, when: float) -> DrillEvent:
        if not self.running or not self.accepting or self.current is None:
            return DrillEvent(score=self.score, combo=self.combo, buffer=self.buffer)
        if self.mode == INSTANT and not self._typed:
            return DrillEvent(replay=True, score=self.score, combo=self.combo)
        if self.mode in (GROUPS, WORDS) and self._typed:
            return self._grade_buffer(when, trust_time=True)
        return DrillEvent(score=self.score, combo=self.combo, buffer=self.buffer)

    def handle_backspace(self) -> DrillEvent:
        if (
            not self.running
            or not self.accepting
            or self.mode not in (GROUPS, WORDS)
            or not self._typed
        ):
            return DrillEvent(score=self.score, combo=self.combo, buffer=self.buffer)
        self._typed.pop()
        return DrillEvent(accepted=True, score=self.score, combo=self.combo, buffer=self.buffer)

    def stop(self) -> SessionSummary:
        """End the session. A half-typed group is graded as far as it got."""
        if self.running and self.mode in (GROUPS, WORDS) and self._typed and self.current is not None:
            self._grade_buffer(when=0.0, trust_time=False)
        self.running = False
        self.accepting = False
        if self.mode == COPY_BEHIND and self._copy is not None:
            typed = "".join(self._copy.typed)
            sent = "".join(self._copy.sent)
            if typed or self.answered:
                already = self._review and self._review[-1].expected == sent and self._review[-1].typed == typed
                if not already and (typed or not self._review):
                    self._review.append(GradedItem(sent, typed))
        return self.summary()

    def summary(self) -> SessionSummary:
        accuracy = (self.correct_n / self.answered) if self.answered else 0.0
        latencies = [
            item.latency_s
            for item in self._attempts
            if item.correct and item.latency_s is not None
        ]
        median = float(statistics.median(latencies)) if latencies else None
        per_char = {
            char: CharSample(attempts=len(flags), correct=sum(1 for flag in flags if flag))
            for char, flags in self._per_char.items()
        }
        newest = None
        if 0 < self.settings.koch_unlocked <= len(KOCH_ORDER):
            newest = KOCH_ORDER[self.settings.koch_unlocked - 1]
        decision = evaluate_progress(
            SessionSnapshot(
                answered=self.answered,
                correct=self.correct_n,
                per_char=per_char,
                newest=newest,
                median_correct_latency=median,
                unlocked_count=self.settings.koch_unlocked,
                char_wpm=self.settings.char_wpm,
                eff_wpm=self.settings.eff_wpm,
            ),
            auto_koch=self.settings.auto_koch,
            auto_speed=self.settings.auto_speed,
            ceiling=self.settings.speed_ceiling,
            koch_threshold=self.settings.mastery_threshold,
        )
        stepped, group_message = next_group_length(
            self.settings.group_length,
            mode=self.mode,
            auto=self.settings.auto_group_length,
            answered=self.answered,
            accuracy=accuracy,
            threshold=self.settings.mastery_threshold,
        )
        return SessionSummary(
            mode=self.mode,
            answered=self.answered,
            correct=self.correct_n,
            score=self.score,
            best_combo=self.best_combo,
            char_wpm=self.settings.char_wpm,
            eff_wpm=self.settings.eff_wpm,
            accuracy=accuracy,
            decision=decision,
            review=tuple(self._review),
            attempts=tuple(self._attempts),
            next_group_length=stepped if stepped != self.settings.group_length else None,
            group_message=group_message,
            items_answered=self.item_index,
            items_correct=self.items_correct,
            target_items=self.target_items,
        )

    def _make_prompt(self) -> Prompt:
        if self.mode == INSTANT:
            char = self._pick()
            return Prompt(char, (char,))
        if self.mode == GROUPS:
            length = max(2, min(5, int(self.settings.group_length)))
            chars = tuple(self._pick() for _ in range(length))
            return Prompt("".join(chars), chars)
        if self.mode == WORDS:
            token, real = choose_token(self.rng, set(self.alphabet))
            self._using_real_words = real
            return Prompt(token, tuple(token))
        chunk = self._copy_chunks[self.item_index] if self.item_index < len(self._copy_chunks) else COPY_CHUNK_MIN
        chars = tuple(self._pick() for _ in range(chunk))
        self._copy = CopyBehindState(sent=chars, lag=self.settings.copy_lag)
        return Prompt("".join(chars), chars)

    def _pick(self) -> str:
        return select_character(self.rng, list(self.alphabet), self.memories, self.newest)

    def _instant_key(self, key: str, when: float) -> DrillEvent:
        assert self.current is not None
        expected = self.current.expected[0]
        record = self._score_one(expected, key, self._latency(0, when))
        marks = (record.correct,)
        self._typed = [(key, when)]
        self._review.append(GradedItem(expected, key))
        return self._finish_item(record.points, marks, expected, (record,), record.correct)

    def _copy_key(self, key: str, when: float) -> DrillEvent:
        assert self._copy is not None
        if not self._copy.accepts_input():
            return DrillEvent(
                hold=True,
                score=self.score,
                combo=self.combo,
                buffer="".join(self._copy.typed),
            )
        index = len(self._copy.typed)
        self._copy, _accepted = self._copy.push(key)
        expected = self._copy.sent[index]
        record = self._score_one(expected, key, self._copy_latency(index, when))
        done = len(self._copy.typed) >= len(self._copy.sent)
        if done:
            sent = "".join(self._copy.sent)
            typed = "".join(self._copy.typed)
            self._review.append(GradedItem(sent, typed))
            marks = tuple(
                index < len(typed) and typed[index] == sent[index]
                for index in range(len(sent))
            )
            finished = self._finish_item(
                record.points,
                marks,
                sent,
                (record,),
                typed == sent,
            )
            return finished
        return DrillEvent(
            accepted=True,
            item_complete=False,
            session_complete=False,
            points=record.points,
            score=self.score,
            combo=self.combo,
            buffer="".join(self._copy.typed),
            reveal=None,
            marks=(record.correct,),
            new_attempts=(record,),
            correct=record.correct,
        )

    def _grade_buffer(self, when: float, *, trust_time: bool) -> DrillEvent:
        assert self.current is not None
        expected = self.current.expected
        typed_chars = [char for char, _stamp in self._typed]
        records: list[AttemptRecord] = []
        marks: list[bool] = []
        gained = 0
        for index, char in enumerate(expected):
            typed = typed_chars[index] if index < len(typed_chars) else ""
            latency = None
            if typed and trust_time:
                stamp = self._typed[index][1]
                latency = self._latency(index, stamp)
            record = self._score_one(char, typed, latency)
            records.append(record)
            marks.append(record.correct)
            gained += record.points
        for extra in typed_chars[len(expected) :]:
            # A spare character is a miss. It breaks the combo and does not
            # land on a character that was actually sent.
            _points, self.combo = points_for_answer(False, self.settings.char_wpm, None, self.combo)
            self.answered += 1
            extra_record = AttemptRecord("?", extra, False, None, 0)
            self._attempts.append(extra_record)
            records.append(extra_record)
        typed_text = "".join(typed_chars)
        self._review.append(GradedItem("".join(expected), typed_text))
        all_correct = all(marks) and len(typed_chars) == len(expected)
        return self._finish_item(
            gained, tuple(marks), "".join(expected), tuple(records), all_correct
        )

    def _finish_item(
        self,
        gained: int,
        marks: tuple[bool, ...],
        reveal: str,
        records: tuple[AttemptRecord, ...],
        correct: bool,
    ) -> DrillEvent:
        self.item_index += 1
        if correct:
            self.items_correct += 1
        done = self.item_index >= self.target_items
        if done:
            self.running = False
        else:
            self.current = self._make_prompt()
            self._typed = []
            self._starts = []
            self._ends = []
        return DrillEvent(
            accepted=True,
            item_complete=True,
            session_complete=done,
            needs_prompt=not done,
            points=gained,
            score=self.score,
            combo=self.combo,
            buffer="",
            reveal=reveal,
            marks=marks,
            new_attempts=records,
            correct=correct,
        )

    def _score_one(self, expected: str, typed: str, latency: float | None) -> AttemptRecord:
        correct = bool(typed) and typed == expected
        clean_latency = None if latency is None else max(0.0, latency)
        points, self.combo = points_for_answer(
            correct, self.settings.char_wpm, clean_latency, self.combo
        )
        self.best_combo = max(self.best_combo, self.combo)
        self.score += points
        self.answered += 1
        if correct:
            self.correct_n += 1
        self._per_char.setdefault(expected, []).append(correct)
        record = AttemptRecord(expected, typed, correct, clean_latency, points)
        self._attempts.append(record)
        self._remember(expected, typed, correct, clean_latency)
        return record

    def _remember(self, expected: str, typed: str, correct: bool, latency: float | None) -> None:
        memory = self.memories.get(expected, CharMemory())
        recent = (memory.recent + ((correct, latency),))[-30:]
        confusions = memory.confusions
        if not correct and is_confusable_pair(expected, typed):
            confusions += 1
        self.memories[expected] = CharMemory(recent, confusions)

    def _latency(self, index: int, when: float) -> float | None:
        if index >= len(self._ends):
            return None
        return when - self._ends[index]

    def _copy_latency(self, index: int, when: float) -> float | None:
        """Time from when the key became legal, not from the end of the tone.

        The lag is intentional, so it is not counted as a slow reaction.
        """
        assert self._copy is not None
        ahead = index + self._copy.lag
        if ahead < len(self._starts):
            opened = self._starts[ahead]
        elif self._copy.stream_complete and self._ends:
            opened = self._ends[-1]
        else:
            return None
        return when - opened
