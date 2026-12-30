# SPDX-License-Identifier: GPL-3.0-or-later
"""Callsigns and contest exchanges stay inside the open lesson."""

from __future__ import annotations

import random

from morse_trainer.drills.content import CATALOG, choose_token, tokens_for
from morse_trainer.morse.code import KOCH_ORDER, MORSE
from morse_trainer.model import STATION_CALL


def test_catalog_is_sendable_and_includes_the_station_call():
    assert STATION_CALL in CATALOG
    assert "5NN" in CATALOG
    assert "NH" in CATALOG
    for token in CATALOG:
        assert token
        assert all(char in MORSE for char in token)


def test_full_alphabet_offers_a_real_bank():
    bank = tokens_for(set(KOCH_ORDER))
    assert STATION_CALL in bank
    assert len(bank) >= 5


def test_two_character_lesson_cannot_spell_real_calls():
    token, real = choose_token(random.Random(1), set("KM"))
    assert not real
    assert set(token) <= set("KM")
    assert tokens_for(set("KM")) == []


def test_calls_can_require_the_newest_character():
    alphabet = set("KMRSUAPTLOWI.NJEF0Y")
    token, real = choose_token(random.Random(4), alphabet, newest="Y", require_newest=True)
    assert real
    assert "Y" in token
    punctuated, still_real = choose_token(
        random.Random(5), set("KMRSUAPTLOWI."), newest=".", require_newest=True
    )
    assert still_real
    assert "." in punctuated
    assert set(punctuated) <= set("KMRSUAPTLOWI.")
