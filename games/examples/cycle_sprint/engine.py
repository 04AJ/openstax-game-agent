"""Cycle Sprint: a fact-based engine written the way generated engines are written.

Each round, a few question cards are on the table. The student picks one and answers it from
the choices shown; a right answer scores, a wrong one gives the rival a point. Then the rival
claims one of the remaining cards for itself. After each answer the rival explains it by
quoting the textbook. Whoever has more points after the last round wins.

Every card names a textbook fact from the concept map, and the engine reads the answer from
that fact (self.pack.facts), never from the pack:

    position   "Which comes at position N of <sequence>?"   an ordering fact's items
    term       "Which term means: <meaning>?"                a definition fact's term
    category   "Where is <item> found?"                      a classification fact's category

It is the reference for the engine generator alongside Punnett Duel (whose answers come from
the genetics calculator), and a test fixture for core/sandbox. It uses everything a
fact-based engine must: BaseGame, self.pack.facts for every answer, core.grounding.fact_request
for every explanation, the CER length check, and validate_pack.
"""

from __future__ import annotations

from typing import Any

from core.engine_base import BaseGame
from core.grounding import ExplanationRequest, fact_request

ASK_KINDS = {"position": "ordering", "term": "definition", "category": "classification"}  # card ask -> fact kind


def answer_of(pack: Any, card: dict[str, Any]) -> str:
    """The right answer to a card, read from its textbook fact."""
    fields = pack.facts.get(card["fact"])["fields"]
    if card["ask"] == "position":
        return fields["items"][card["position"] - 1]
    return fields["term"] if card["ask"] == "term" else fields["category"]


def choices_of(pack: Any, card: dict[str, Any]) -> list[str]:
    """Every choice a card offers: the other answers of the same kind of card, also from facts."""
    fields = pack.facts.get(card["fact"])["fields"]
    if card["ask"] == "position":
        return list(fields["items"])
    same = [c for c in pack.data["cards"] if c["ask"] == card["ask"]]
    return sorted({answer_of(pack, c) for c in same}, key=str.lower)


def prompt_of(pack: Any, card: dict[str, Any]) -> str:
    fields = pack.facts.get(card["fact"])["fields"]
    if card["ask"] == "position":
        return f"Which comes at position {card['position']} of {fields['sequence']}?"
    if card["ask"] == "term":
        return f"Which term means: {fields['meaning']}?"
    return f"Where is the {fields['item']} found?"


class Game(BaseGame):
    ENGINE_ID = "cycle-sprint"
    RULES = {"rounds": 6, "correct_points": 2, "wrong_points": 1, "claim_points": 1, "offered": 3, "max_choices": 4}

    def setup(self) -> None:
        self.cards = {c["id"]: c for c in self.pack.data["cards"]}
        self.remaining = [c["id"] for c in self.pack.data["cards"]]
        self.rng.shuffle(self.remaining)
        self.choices: dict[str, list[str]] = {}
        for cid, card in self.cards.items():
            right, others = answer_of(self.pack, card), [c for c in choices_of(self.pack, card) if c != answer_of(self.pack, card)]
            if card["ask"] == "position":
                self.choices[cid] = choices_of(self.pack, card)  # every stage, in textbook order
            else:
                picked = self.rng.sample(others, min(len(others), int(self.rules["max_choices"]) - 1)) + [right]
                self.choices[cid] = sorted(picked, key=str.lower)
        self.points = {"student": 0, "opponent": 0}
        self.history: list[dict[str, Any]] = []

    def offered(self) -> list[str]:
        return self.remaining[: int(self.rules["offered"])]

    # ----------------------------------------------------------------------- student

    def student_moves(self) -> list[dict[str, Any]]:
        moves = [{"type": "answer", "card": cid, "choice": choice} for cid in self.offered() for choice in self.choices[cid]]
        return moves + [{"type": "pass"}]

    def apply_student(self, action: dict[str, Any]) -> ExplanationRequest | None:
        if action["type"] == "pass":
            self.log_event("student", "pass", {})
            return None
        if action["type"] != "answer":
            raise ValueError(f"unknown action type {action['type']!r}; use answer or pass")
        cid = action.get("card")
        if cid not in self.offered():
            raise ValueError(f"{cid!r} is not a card on the table")
        if action.get("choice") not in self.choices[cid]:
            raise ValueError(f"choose one of {self.choices[cid]}")
        bonus = self.reasoning_bonus(action)  # first: it may refuse the action

        card = self.cards[cid]
        right = answer_of(self.pack, card)
        correct = action["choice"] == right
        self.remaining.remove(cid)
        self.points["student"] += (int(self.rules["correct_points"]) if correct else 0) + bonus
        if not correct:
            self.points["opponent"] += int(self.rules["wrong_points"])
        reasoning = action.get("reasoning") or {}
        self.history.append({"card": cid, "choice": action["choice"], "answer": right, "correct": correct})
        self.log_event(
            "student",
            "answer",
            {
                "card": cid,
                "choice": action["choice"],
                "correct": correct,
                "bonus": bonus,
                "reasoning": {k: str(reasoning.get(k, "")) for k in ("claim", "evidence", "reasoning")},
            },
        )
        lead = f"{'Right!' if correct else 'Not quite.'} The answer is {right}."
        misconception = None if correct else card.get("misconception")
        return fact_request(self.pack, cid, [card["fact"]], kind="answer", lead=lead, misconception=misconception)

    # ----------------------------------------------------------------------- rival

    def opponent_moves(self) -> list[dict[str, Any]]:
        moves = [{"id": f"claim:{cid}", "card": cid, "score": len(self.choices[cid])} for cid in self.offered()]  # harder cards first
        return moves + [{"id": "pass"}]

    def apply_opponent_move(self, move_id: str, source: str) -> None:
        if move_id == "pass":
            self.log_event("opponent", "pass", {}, source=source)
            return
        cid = move_id.removeprefix("claim:")
        if not move_id.startswith("claim:") or cid not in self.offered():
            raise ValueError(f"{move_id!r} is not a legal move this turn")
        self.remaining.remove(cid)
        self.points["opponent"] += int(self.rules["claim_points"])
        self.log_event("opponent", "claim", {"card": cid}, source=source)

    # ----------------------------------------------------------------------- view

    def scores(self) -> dict[str, int]:
        return dict(self.points)

    def view_state(self) -> dict[str, Any]:
        return {
            "table": [{"id": cid, "prompt": prompt_of(self.pack, self.cards[cid]), "choices": self.choices[cid]} for cid in self.offered()],
            "left": len(self.remaining),
            "history": self.history,
        }


def validate_pack(pack: Any) -> list[str]:
    """Problems only this engine can find: each card's fact fits its question, and there are enough cards."""
    problems = []
    cards = pack.data["cards"]
    ids = [c["id"] for c in cards]
    if len(ids) != len(set(ids)):
        problems.append("card ids must be unique")
    needed = Game.RULES["rounds"] * 2  # the student and the rival each take one per round
    if len(ids) < needed:
        problems.append(f"needs at least {needed} cards for {Game.RULES['rounds']} rounds; has {len(ids)}")
    for card in cards:
        where = f"cards[{card['id']}]"
        if card["fact"] not in pack.facts:
            problems.append(f"{where}: unknown fact {card['fact']!r}")
            continue
        fact = pack.facts.get(card["fact"])
        if fact["kind"] != ASK_KINDS[card["ask"]]:
            problems.append(f"{where}: a {card['ask']} card needs a {ASK_KINDS[card['ask']]} fact; {card['fact']!r} is a {fact['kind']} fact")
            continue
        if card["ask"] == "position" and not 1 <= card.get("position", 0) <= len(fact["fields"]["items"]):
            problems.append(f"{where}: position must be between 1 and {len(fact['fields']['items'])}")
        if card["ask"] != "position" and len(choices_of(pack, card)) < 2:
            problems.append(f"{where}: {card['ask']} cards need at least two different answers among the pack's {card['ask']} cards")
        misconception = card.get("misconception")
        if misconception is not None:
            m = pack.misconceptions.get(misconception)
            if m is None:
                problems.append(f"{where}: unknown misconception {misconception!r}")
            elif m["concept"] != fact["concept"]:
                problems.append(f"{where}: misconception {misconception!r} is about {m['concept']!r}, not {fact['concept']!r}")
    return problems
