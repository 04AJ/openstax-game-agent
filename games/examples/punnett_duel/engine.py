"""Punnett Duel: a small engine written the way generated engines are written.

Each round, a set of crosses is on the table. The student picks one and predicts how likely
the named phenotype is among the offspring; a correct prediction scores, a wrong one gives
the rival a point. Then the rival claims one of the remaining crosses for itself. After each
prediction the rival explains the cross, citing the textbook, with numbers from
core.genetics. Whoever has more points after the last round wins.

It is the reference for the engine generator and the test fixture for core/sandbox, so it
uses everything a generated engine must: BaseGame, core.genetics for every answer,
ExplanationRequest for every explanation, the CER length check, and validate_pack.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from core.engine_base import BaseGame
from core.genetics import ADAPTERS, GeneticsError, load_gene, run
from core.grounding import ExplanationRequest

CANDIDATES = ("0", "1/4", "1/2", "3/4", "1")  # the probabilities a student can choose from


@dataclass(frozen=True)
class Subject:
    """What an explanation is about (core.grounding needs an object with an `id`)."""

    id: str


def adapter_for(gene: dict[str, Any]) -> str:
    """The core.genetics cross adapter for a gene's inheritance pattern."""
    for adapter in ADAPTERS.values():
        if adapter.operation == "cross" and gene["pattern"] in adapter.patterns:
            return adapter.name
    raise GeneticsError(f"no cross adapter handles {gene['pattern']!r} genes")


def cross_result(pack_data: dict[str, Any], challenge: dict[str, Any]) -> dict[str, Any]:
    gene = pack_data["genes"][challenge["gene"]]
    return run(adapter_for(gene), gene, parent1=challenge["parent1"], parent2=challenge["parent2"])


class Game(BaseGame):
    ENGINE_ID = "punnett-duel"
    RULES = {"rounds": 6, "correct_points": 2, "wrong_points": 1, "claim_points": 1, "offered": 3}

    def setup(self) -> None:
        self.challenges = {c["id"]: c for c in self.pack.data["challenges"]}
        self.remaining = [c["id"] for c in self.pack.data["challenges"]]
        self.rng.shuffle(self.remaining)
        self.points = {"student": 0, "opponent": 0}
        self.history: list[dict[str, Any]] = []

    def offered(self) -> list[str]:
        return self.remaining[: int(self.rules["offered"])]

    def probability(self, challenge: dict[str, Any]) -> Fraction:
        return Fraction(cross_result(self.pack.data, challenge)["phenotypes"].get(challenge["phenotype"], "0"))

    # ----------------------------------------------------------------------- student

    def student_moves(self) -> list[dict[str, Any]]:
        moves = [{"type": "predict", "challenge": cid, "answer": answer} for cid in self.offered() for answer in CANDIDATES]
        return moves + [{"type": "pass"}]

    def apply_student(self, action: dict[str, Any]) -> ExplanationRequest | None:
        if action["type"] == "pass":
            self.log_event("student", "pass", {})
            return None
        if action["type"] != "predict":
            raise ValueError(f"unknown action type {action['type']!r}; use predict or pass")
        cid = action.get("challenge")
        if cid not in self.offered():
            raise ValueError(f"{cid!r} is not a cross on the table")
        try:
            answer = Fraction(str(action.get("answer")))
        except (ValueError, ZeroDivisionError):
            raise ValueError("answer must be a probability like 1/4") from None
        bonus = self.reasoning_bonus(action)  # first: it may refuse the action

        challenge = self.challenges[cid]
        facts = cross_result(self.pack.data, challenge)
        truth = Fraction(facts["phenotypes"].get(challenge["phenotype"], "0"))
        correct = answer == truth
        self.remaining.remove(cid)
        self.points["student"] += (int(self.rules["correct_points"]) if correct else 0) + bonus
        if not correct:
            self.points["opponent"] += int(self.rules["wrong_points"])
        reasoning = action.get("reasoning") or {}
        self.history.append({"challenge": cid, "answer": str(answer), "truth": str(truth), "correct": correct})
        self.log_event(
            "student",
            "predict",
            {
                "challenge": cid,
                "answer": str(answer),
                "correct": correct,
                "bonus": bonus,
                "reasoning": {k: str(reasoning.get(k, "")) for k in ("claim", "evidence", "reasoning")},
            },
        )
        return ExplanationRequest(
            kind="predict",
            habitat=Subject(cid),
            facts=facts,
            allowed=self.pack.allowed_passages(concepts=[challenge["concept"]], passages=challenge["passages"]),
            template=self.explain(challenge, facts, truth, correct),
            required_claims=("phenotype_ratio",),
        )

    def explain(self, challenge: dict[str, Any], facts: dict[str, Any], truth: Fraction, correct: bool) -> dict[str, Any]:
        ratio = " : ".join(f"{n} {label}" for label, n in facts["phenotype_ratio"])
        verdict = "Right!" if correct else "Not quite."
        text = (
            f"{verdict} Crossing {challenge['parent1']} with {challenge['parent2']} gives offspring in the ratio {ratio}, "
            f"so {challenge['phenotype']} appears with probability {truth}."
        )
        return {
            "habitat": challenge["id"],
            "text": text,
            "citations": [challenge["passages"][0]],
            "claims": [
                {"field": "parents", "value": [challenge["parent1"], challenge["parent2"]]},
                {"field": "phenotype_ratio", "value": facts["phenotype_ratio"]},
            ],
        }

    # ----------------------------------------------------------------------- rival

    def opponent_moves(self) -> list[dict[str, Any]]:
        moves = [{"id": f"claim:{cid}", "challenge": cid, "score": str(self.probability(self.challenges[cid]))} for cid in self.offered()]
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
        self.log_event("opponent", "claim", {"challenge": cid}, source=source)

    # ----------------------------------------------------------------------- view

    def scores(self) -> dict[str, int]:
        return dict(self.points)

    def view_state(self) -> dict[str, Any]:
        def card(cid: str) -> dict[str, Any]:
            c = self.challenges[cid]
            gene = self.pack.data["genes"][c["gene"]]
            return {"id": cid, "gene": gene["name"], "parent1": c["parent1"], "parent2": c["parent2"], "phenotype": c["phenotype"]}

        return {
            "species": self.pack.data["species"],
            "table": [card(cid) for cid in self.offered()],
            "left": len(self.remaining),
            "history": self.history,
            "candidates": list(CANDIDATES),
        }


def validate_pack(pack: Any) -> list[str]:
    """Problems only this engine can find: references between parts, and whether every cross computes."""
    problems = []
    data = pack.data
    ids = [c["id"] for c in data["challenges"]]
    if len(ids) != len(set(ids)):
        problems.append("challenge ids must be unique")
    needed = Game.RULES["rounds"] * 2  # the student and the rival each take one per round
    if len(ids) < needed:
        problems.append(f"needs at least {needed} challenges for {Game.RULES['rounds']} rounds; has {len(ids)}")
    for c in data["challenges"]:
        where = f"challenges[{c['id']}]"
        gene = data["genes"].get(c["gene"])
        concept = pack.concepts.get(c["concept"])
        if gene is None:
            problems.append(f"{where}: unknown gene {c['gene']!r}")
            continue
        if concept is None or not concept.get("adapter"):
            problems.append(f"{where}: concept {c['concept']!r} must exist and have an adapter")
            continue
        try:
            load_gene(gene)
            if adapter_for(gene) != concept["adapter"]:
                problems.append(f"{where}: gene pattern {gene['pattern']!r} does not match concept {c['concept']!r} ({concept['adapter']})")
            result = cross_result(data, c)
        except GeneticsError as err:
            problems.append(f"{where}: {err}")
            continue
        if c["phenotype"] not in set(gene["phenotypes"].values()):
            problems.append(f"{where}: {c['phenotype']!r} is not a phenotype of {c['gene']!r}")
        missing = [p for p in c["passages"] if p not in concept["passages"]]
        if missing:
            problems.append(f"{where}: passages {missing} are not passages of concept {c['concept']!r}")
        if not result["phenotype_ratio"]:
            problems.append(f"{where}: the cross has no viable offspring")
    return problems
