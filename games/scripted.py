"""Generic scripted opponent: plays any engine through core.game_interface alone.

Each turn it shows the student the explanation they are owed (the request's template),
then picks the legal move with the highest score in `score_field` (fractions like "1/4"
are fine). Moves without that field score 0. Ties go to the first move. With no scored
move worth playing it passes, if "pass" is legal, else takes the first move.

Every game plays it, in the sandbox (core/sandbox/worker.py), and so do the simulated-game
gates. An engine shapes how it plays through the moves and scores `opponent_moves` returns.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any


class GenericScriptedOpponent:
    mode = "scripted"

    def __init__(self, score_field: str = "score"):
        self.score_field = score_field

    def describe(self) -> dict[str, Any]:
        return {"mode": self.mode, "label": "Scripted rival"}

    def play(self, game: Any, owed: Any) -> None:
        if owed is not None:
            game.log_explanation(owed, owed.template, "scripted")
        moves = game.opponent_moves()
        if not moves:
            raise ValueError("the engine offered the opponent no legal moves (it must offer at least pass)")
        best = max(moves, key=self.score)  # max keeps the first of equals
        if self.score(best) <= 0 and any(m["id"] == "pass" for m in moves):
            game.apply_opponent_move("pass", "scripted")
        else:
            game.apply_opponent_move(best["id"], "scripted")

    def score(self, move: dict[str, Any]) -> Fraction:
        try:
            return Fraction(str(move.get(self.score_field, 0)))
        except (ValueError, ZeroDivisionError):
            return Fraction(0)
