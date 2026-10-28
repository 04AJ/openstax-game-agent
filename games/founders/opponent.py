"""Scripted opponent.

Each turn it breeds the pair of its colonies most likely to produce a habitat's
required phenotype (if that chance is at least RULES["opponent_min_chance"]),
otherwise recruits a pool animal for a gene it lacks a breeding pair for, otherwise
passes. It reads true genotypes; it plays the house, not the student. It picks from
`game.opponent_moves()`, so it can only take legal actions. The student's crosses are
explained with the templates in explain.py.
"""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .engine import Game

SIDE = "opponent"


def scripted_turn(game: Game) -> None:
    from .engine import RULES

    moves = game.opponent_moves()
    breeds = [m for m in moves if m["type"] == "breed"]
    best = max(breeds, key=lambda m: Fraction(m["chance"]), default=None)  # first of equals wins
    if best is not None and Fraction(best["chance"]) >= RULES["opponent_min_chance"]:
        game.apply_opponent_move(best["id"])
        return

    counts = Counter(c.gene for c in game.colonies.values() if c.owner == SIDE)
    for move in moves:
        if move["type"] == "recruit" and counts[move["gene"]] < 2:
            game.apply_opponent_move(move["id"])
            return
    game.apply_opponent_move("pass")
