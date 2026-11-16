"""BaseGame: the shared half of every generated engine.

A generated engine's engine.py subclasses BaseGame and writes only its own rules. BaseGame
implements core.game_interface.GameProtocol around them: ids and seeds, rounds and game
over, settings (rule overrides, the CER length check, concept focus), the event log,
the grounding check on every explanation, and the student's view.

The subclass provides:

    RULES               dict of the engine's numbers; must include "rounds"
    setup()             build the starting state from self.pack
    student_moves()     every legal student action right now, each a complete action dict
                        (the client offers these, and the simulated-game gates pick from them)
    apply_student(a)    apply one student action; raise ValueError if illegal (change nothing
                        first). Return an ExplanationRequest the opponent owes, or None.
    opponent_moves()    every legal opponent move, each {"id": ..., ...}; include {"id": "pass"}
    apply_opponent_move(move_id, source)
    end_round()         anything that happens after both turns (production, upkeep)
    finished()          optional: True when the engine's own rules end the game before the
                        rounds run out (for example, a player emptied their hand)
    winner()            optional: "student", "opponent", or "tie" when the rules decide it;
                        None (the default) means the higher score wins
    scores()            {"student": n, "opponent": n}
    view_state()        the engine's own part of the student's view (JSON-serializable)

Answers come from the textbook: the pack's facts (self.pack.facts, a core.facts.FactBook, whose
values are checked against the passages they quote), or a calculator (core.calculators, e.g.
genetics) for content it computes. Every explanation goes through log_explanation, which runs
core.grounding.check and logs the result; core.grounding.fact_request builds the explanation
for a fact-based turn, with a template that quotes the textbook.
"""

from __future__ import annotations

import random
import uuid
from collections import Counter
from fractions import Fraction
from typing import Any

from jsonschema import Draft202012Validator

from core.grounding import ExplanationRequest, check
from core.schema import load_schema
from core.topic_colors import topic_colors

SETTINGS_SCHEMA = Draft202012Validator(load_schema("game-settings"))
CER_DEFAULTS = {"cer_mode": "optional", "reasoning_min_chars": 15, "reasoning_bonus": 1}


def engine_rules(defaults: dict[str, Any], settings: dict[str, Any] | None) -> dict[str, Any]:
    """An engine's RULES with a settings preset applied. Raises ValueError on settings it cannot use."""
    rules = {**CER_DEFAULTS, **defaults}
    if not settings:
        return rules
    problems = [e.message for e in SETTINGS_SCHEMA.iter_errors(settings)]
    overrides = settings.get("rules", {})
    problems += [f"unknown rule {key!r}" for key in overrides if key not in defaults]
    if problems:
        raise ValueError("bad settings: " + "; ".join(problems))
    for key, value in overrides.items():
        rules[key] = Fraction(value) if isinstance(defaults[key], Fraction) else value
    cer = settings.get("cer", {})
    rules["cer_mode"] = cer.get("mode", rules["cer_mode"])
    rules["reasoning_min_chars"] = cer.get("min_chars", rules["reasoning_min_chars"])
    rules["reasoning_bonus"] = cer.get("bonus", rules["reasoning_bonus"])
    if int(rules.get("rounds", 1)) < 1:
        raise ValueError("bad settings: rounds must be at least 1")
    return rules


class BaseGame:
    RULES: dict[str, Any] = {"rounds": 10}
    ENGINE_ID = "generated"

    def __init__(self, pack: Any, seed: int | None = None, opponent: Any = None, settings: dict[str, Any] | None = None, game_id: str | None = None):
        if opponent is None:
            raise ValueError("a game needs an opponent")
        self.pack = pack
        self.rules = engine_rules(self.RULES, settings)
        self.focus = tuple((settings or {}).get("concept_focus", ()))
        unknown = [c for c in self.focus if c not in pack.concepts]
        if unknown:
            raise ValueError(f"concept_focus has ids this pack's concept map does not define: {unknown}")
        self.opponent = opponent
        self.id = game_id or uuid.uuid4().hex[:12]
        self.seed = seed if seed is not None else random.randrange(2**31)
        self.rng = random.Random(self.seed)
        self.round = 1
        self.over = False
        self.winner_id: str | None = None
        self.events: list[dict[str, Any]] = []
        self.setup()
        self.log_event("system", "start", {"seed": self.seed, "rules": _jsonable(self.rules)})

    # ----------------------------------------------------------------------- engine hooks

    def setup(self) -> None:
        pass

    def student_moves(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    def apply_student(self, action: dict[str, Any]) -> ExplanationRequest | None:
        raise NotImplementedError

    def opponent_moves(self) -> list[dict[str, Any]]:
        return [{"id": "pass"}]

    def apply_opponent_move(self, move_id: str, source: str) -> None:
        if move_id != "pass":
            raise ValueError(f"{move_id!r} is not a legal move this turn")
        self.log_event("opponent", "pass", {}, source=source)

    def end_round(self) -> None:
        pass

    def finished(self) -> bool:
        return False

    def winner(self) -> str | None:
        return None

    def reasoning_asked(self, action: dict[str, Any] | None = None) -> bool:
        """Whether a question asks for claim-evidence-reasoning (when the settings turn CER on): `action` is
        the student's answer being applied, or None for this turn as a whole (the view's cer.ask). Override
        to tier it by level or difficulty: none in an early level, one at its end, the hard questions."""
        return True

    def reasoning_prompt(self) -> str | None:
        """What the CER boxes ask about this turn, when it isn't simply this question (a look back at a level)."""
        return None

    def scores(self) -> dict[str, int]:
        return {"student": 0, "opponent": 0}

    def view_state(self) -> dict[str, Any]:
        return {}

    # ----------------------------------------------------------------------- provided

    def act(self, action: dict[str, Any]) -> None:
        """One student action, then the opponent's turn and the end of the round."""
        if self.over:
            raise ValueError("the game is over")
        if not isinstance(action, dict) or "type" not in action:
            raise ValueError("an action is an object with a 'type'")
        owed = self.apply_student(action)
        self.opponent.play(self, owed)
        self.end_round()
        self.round += 1
        if self.round > int(self.rules["rounds"]) or self.finished():
            self.over = True
            scores = self.scores()
            winner = self.winner()
            if winner not in ("student", "opponent", "tie"):
                winner = max(scores, key=scores.get) if scores["student"] != scores["opponent"] else "tie"
            self.winner_id = winner
            self.log_event("system", "game_over", {"scores": scores, "winner": winner})

    def reasoning_bonus(self, action: dict[str, Any]) -> int:
        """The CER length check for an action that carries "reasoning". Returns the bonus earned.
        Raises ValueError (before anything changes) if CER is mandatory and incomplete. Call it first."""
        mode = self.rules["cer_mode"]
        reasoning = action.get("reasoning") or {}
        if mode == "off" or not self.reasoning_asked(action):
            return 0
        complete = all(len(str(reasoning.get(k, "")).strip()) >= self.rules["reasoning_min_chars"] for k in ("claim", "evidence", "reasoning"))
        if mode == "mandatory" and not complete:
            raise ValueError(f"write a claim, evidence, and reasoning of at least {self.rules['reasoning_min_chars']} characters each")
        return int(self.rules["reasoning_bonus"]) if complete else 0

    def log_event(self, actor: str, kind: str, data: dict[str, Any], source: str | None = None) -> int:
        event = {"seq": len(self.events) + 1, "round": self.round, "actor": actor, "kind": kind, "data": data}
        if source is not None:
            event["source"] = source
        self.events.append(event)
        return event["seq"]

    def log_explanation(self, request: ExplanationRequest, explanation: dict[str, Any], source: str, attempts: list[dict[str, Any]] | None = None) -> None:
        problems = check(self.pack, request, explanation)
        seq = self.log_event("opponent", "explanation", explanation, source=source)
        self.log_event(
            "system",
            "grounding",
            {"explanation": seq, "kind": request.kind, "habitat": request.habitat.id, "source": source, "passed": not problems, "problems": problems, "attempts": attempts or []},
        )

    def trade_moves(self) -> list[dict[str, Any]]:
        return []

    def choose_trade(self, move_id: str) -> None:
        raise ValueError("this engine has no trades")

    def learner_profile(self) -> dict[str, Any]:
        student = [e for e in self.events if e["actor"] == "student"]
        return {"round": self.round, "actions": dict(Counter(e["kind"] for e in student)), "scores": self.scores()}

    def view(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "engine": self.ENGINE_ID,
            "round": self.round,
            "rounds": int(self.rules["rounds"]),
            "over": self.over,
            "winner": self.winner_id,
            "rules": _jsonable(self.rules),
            "cer": {
                "mode": self.rules["cer_mode"],
                "min_chars": self.rules["reasoning_min_chars"],
                "bonus": self.rules["reasoning_bonus"],
                "ask": self.rules["cer_mode"] != "off" and self.reasoning_asked(),
                "prompt": self.reasoning_prompt(),
            },
            "section": self.pack.section,
            "topics": topic_colors(list(self.pack.concepts.values())),  # concept id -> {name, color}: color every topic by it
            "license": self.pack.data["license"],
            "scores": self.scores(),
            "student_moves": [] if self.over else self.student_moves(),
            "state": self.view_state(),
            "opponent": self.opponent.describe(),
            "events": self.events,
        }


def _jsonable(value: Any) -> Any:
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value
