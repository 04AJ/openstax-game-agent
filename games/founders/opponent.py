"""Scripted opponent: the fallback when the LLM opponent is unavailable.

Each turn it breeds the pair of its colonies most likely to produce a habitat's
required phenotype (if that chance is at least RULES["opponent_min_chance"]),
otherwise recruits a pool animal for a gene it lacks a breeding pair for, otherwise
passes. It reads true genotypes; it plays the house, not the student. It explains the
student's crosses with the templates in explain.py.

Every opponent has the same interface: `play(game, owed)` shows the explanation the
student is owed (if any) through `game.log_explanation`, then takes exactly one action
from `game.opponent_moves()`; `describe()` says what the UI should call it.
"""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .engine import Game
    from .grounding import ExplanationRequest

SIDE = "opponent"


class ScriptedOpponent:
    mode = "scripted"

    def describe(self) -> dict[str, Any]:
        return {"mode": self.mode, "label": "Scripted rival"}

    def play(self, game: Game, owed: ExplanationRequest | None) -> None:
        if owed is not None:
            game.log_explanation(owed, owed.template, "scripted")
        scripted_turn(game)


def scripted_turn(game: Game, source: str = "scripted") -> None:
    from .engine import RULES

    moves = game.opponent_moves()
    breeds = [m for m in moves if m["type"] == "breed"]
    best = max(breeds, key=lambda m: Fraction(m["chance"]), default=None)  # first of equals wins
    if best is not None and Fraction(best["chance"]) >= RULES["opponent_min_chance"]:
        game.apply_opponent_move(best["id"], source)
        return

    counts = Counter(c.gene for c in game.colonies.values() if c.owner == SIDE)
    for move in moves:
        if move["type"] == "recruit" and counts[move["gene"]] < 2:
            game.apply_opponent_move(move["id"], source)
            return
    game.apply_opponent_move("pass", source)
