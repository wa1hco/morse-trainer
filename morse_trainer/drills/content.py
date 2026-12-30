# SPDX-License-Identifier: GPL-3.0-or-later
"""Callsigns, contest exchanges, and section abbreviations.

Tokens are filtered to the characters the lesson has opened. When too few
real tokens fit, the drill falls back to short groups from that alphabet.
"""

from __future__ import annotations

import random

from morse_trainer.morse.code import MORSE
from morse_trainer.model import STATION_CALL

# Well-known, publicly used amateur calls, plus the station this trainer
# was built for. Generated calls fill the bank out so partial lessons still
# find realistic shapes once enough characters are open.
_FAMOUS = (
    "WA1HCO",
    "W1AW",
    "K1JT",
    "N1MM",
    "K1AR",
    "W1WEF",
    "K1DG",
    "N1UR",
    "K1LZ",
    "W2GD",
    "N2NT",
    "W3LPL",
    "K3LR",
    "K5ZD",
    "N5DX",
    "N6RO",
    "K6XX",
    "W7RN",
    "K9CT",
    "N9RV",
    "W0AIH",
    "VE3NE",
    "G3TXF",
    "DL1ABC",
    "DK3WW",
    "JA1ABC",
    "VK2BJ",
    "ZL2AL",
    "F5IN",
    "EA8AH",
    "SM3CER",
    "OH2BH",
    "PY2KP",
)

_BLOCKED_SUFFIXES = frozenset(
    {"ASS", "SEX", "FUK", "FUC", "DIE", "POO", "SHT", "DAM", "WTF", "XXX", "GAY", "JEW"}
)

_PREFIXES = (
    "K", "N", "W", "AA", "AB", "AC", "AD", "AE", "AF", "AG", "AI", "AK",
    "KA", "KB", "KC", "KD", "KE", "KF", "KG", "KI", "KJ", "KK", "KL", "KM",
    "KN", "KO", "KR", "KS", "KT", "KW", "NA", "NB", "NC", "ND", "NE", "NF",
    "NG", "NI", "NJ", "NK", "NM", "WA", "WB", "WC", "WD", "WE", "WF", "WG",
    "WI", "WK", "WL", "WM", "WN", "WR", "VE", "G", "M", "DL", "DJ", "DK",
    "JA", "JE", "VK", "ZL", "F", "I", "EA", "SP", "OK", "SM", "LA", "OH",
    "PY", "LU",
)

EXCHANGES = (
    "5NN", "599", "579", "559", "459", "339", "489",
    "TU", "CQ", "DE", "QRZ", "TEST", "AGN", "BK", "GL", "HI",
    "QSL", "QRM", "QRN", "QSB", "QSY", "GM", "GE", "GA", "OM", "ES",
    "73", "88",
)

# ARRL and RAC sections commonly heard in contests.
SECTIONS = (
    "CT", "EMA", "ME", "NH", "RI", "VT", "WMA",
    "ENY", "NLI", "NNJ", "NNY", "SNJ", "WNY",
    "DE", "EPA", "MDC", "WPA",
    "AL", "GA", "KY", "NC", "NFL", "SC", "SFL", "TN", "VA", "PR", "VI",
    "AR", "LA", "MS", "NM", "NTX", "OK", "STX", "WTX",
    "EB", "LAX", "ORG", "SB", "SCV", "SDG", "SF", "SJV", "SV", "PAC",
    "AZ", "EWA", "ID", "MT", "NV", "OR", "UT", "WWA", "WY", "AK",
    "MI", "OH", "IL", "IN", "WI",
    "CO", "IA", "KS", "MN", "MO", "ND", "NE", "SD",
    "MAR", "NL", "QC", "ON", "MB", "SK", "AB", "BC", "NT",
)

_SERIALS = tuple(
    f"{number:03d}"
    for number in (1, 2, 3, 5, 7, 10, 12, 25, 42, 50, 73, 99, 100, 137, 200, 256, 300, 500, 599)
)


def _generated_calls() -> tuple[str, ...]:
    rng = random.Random(0x57413148)  # WA1H
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    found: list[str] = []
    seen: set[str] = set()
    while len(found) < 80:
        prefix = rng.choice(_PREFIXES)
        digit = str(rng.randrange(10))
        suffix = "".join(rng.choice(letters) for _ in range(rng.choice((1, 2, 3))))
        if suffix in _BLOCKED_SUFFIXES or any(bad in suffix for bad in _BLOCKED_SUFFIXES):
            continue
        call = prefix + digit + suffix
        if call in seen or any(ch not in MORSE for ch in call):
            continue
        seen.add(call)
        found.append(call)
    return tuple(found)


def _unique(items: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item not in seen and all(ch in MORSE for ch in item):
            seen.add(item)
            ordered.append(item)
    return tuple(ordered)


CATALOG: tuple[str, ...] = _unique(
    (STATION_CALL,) + _FAMOUS + _generated_calls() + EXCHANGES + SECTIONS + _SERIALS
)


def tokens_for(alphabet: set[str] | str) -> list[str]:
    allowed = {ch.upper() for ch in alphabet}
    return [token for token in CATALOG if all(ch in allowed for ch in token)]


def word_bank_size(alphabet: set[str] | str) -> int:
    return len(tokens_for(alphabet))


def choose_token(
    rng: random.Random,
    alphabet: set[str] | str,
    *,
    newest: str | None = None,
    require_newest: bool = False,
) -> tuple[str, bool]:
    """Pick a call or exchange. The bool is False when the real bank is too small.

    ``require_newest`` prefers a real token that contains the newest Koch
    character. If the open alphabet cannot spell one, a short practice
    group is built that still includes that character.
    """
    allowed = {ch.upper() for ch in alphabet}
    bank = tokens_for(allowed)
    if require_newest and newest:
        focused = [token for token in bank if newest in token]
        if focused:
            return rng.choice(focused), True
        if len(bank) >= 5 and newest in allowed:
            token = rng.choice(bank)
            index = rng.randrange(len(token) + 1)
            return token[:index] + newest + token[index:], True
        return _practice_group(rng, allowed, newest), False
    if len(bank) >= 5:
        return rng.choice(bank), True
    return _practice_group(rng, allowed, None), False


def _practice_group(rng: random.Random, alphabet: set[str], newest: str | None) -> str:
    chars = [ch for ch in alphabet if ch in MORSE]
    if not chars:
        chars = ["K", "M"]
    length = 4 if len(chars) >= 2 else max(1, len(chars))
    group = [rng.choice(chars) for _ in range(length)]
    if newest and newest in chars and newest not in group:
        group[rng.randrange(length)] = newest
    return "".join(group)
