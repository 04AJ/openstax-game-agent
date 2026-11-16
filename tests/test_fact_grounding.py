"""Grounding with textbook facts: fact claims, fact-based templates, and a fact-based engine played by the scripted rival."""

import copy
import dataclasses
import json
from pathlib import Path

import pytest

from core.engine_base import BaseGame
from core.engine_pack import load_engine_pack
from core.grounding import ExplanationRequest, check, fact_request
from games.scripted import GenericScriptedOpponent

ROOT = Path(__file__).resolve().parents[1]
CONCEPTS = json.loads((ROOT / "packs/concepts/bio2e-10-2.concepts.json").read_text(encoding="utf-8"))
EXTRACT = json.loads((ROOT / "content/extracted/bio2e-10-2.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def pack(tmp_path_factory):
    """A §10.2 pack for a tiny 'stage order' engine: each round asks which stage comes at a position."""
    folder = tmp_path_factory.mktemp("pack")
    concepts = {**CONCEPTS, "source": {**CONCEPTS["source"], "extract": "extract.json"}}
    data = {
        "schema_version": "0.1", "game": "stage-order", "pack_id": "stage-order/demo", "title": "Stage Order", "section": "10.2",
        "concepts": "concepts.json", "source": {"extract": "extract.json", "commit": CONCEPTS["source"]["commit"]}, "license": CONCEPTS["license"],
        "questions": [{"id": "q1", "sequence": "mitosis", "fact": "mitosis-order"}, {"id": "q2", "sequence": "interphase", "fact": "interphase-order"}],
    }
    for name, content in (("pack.json", data), ("concepts.json", concepts), ("extract.json", EXTRACT)):
        (folder / name).write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
    return load_engine_pack(folder)


def explanation(**changes):
    base = {
        "habitat": "q1",
        "text": "Mitosis begins with prophase.",
        "citations": ["fs-id2762821"],
        "claims": [{"fact": "mitosis-order", "field": "items", "value": ["prophase", "prometaphase", "metaphase", "anaphase", "telophase"]}],
    }
    return {**base, **changes}


# --------------------------------------------------------------------------- fact_request templates


def test_the_template_quotes_the_textbook_and_passes_its_own_check(pack):
    request = fact_request(pack, "q1", ["mitosis-order", "prophase-first"], lead="Prophase comes first.")
    template = request.template
    assert template["text"].startswith("Prophase comes first. The textbook says: “Karyokinesis, also known as mitosis")
    assert template["citations"] == ["fs-id2762821", "fig-ch10_02_02real"]
    assert template["claims"] == [{"fact": "mitosis-order"}, {"fact": "prophase-first"}]
    assert request.required_facts == ("mitosis-order", "prophase-first") and request.facts == {}
    assert check(pack, request, template) == []


# A v0.2 concept map's misconception, as library versions made before v0.3 hold them.
OLD_MISCONCEPTION = {
    "id": "chromatids-separate-in-metaphase", "concept": "mitosis-stages",
    "wrong_idea": "Sister chromatids separate when they line up in metaphase.",
    "correction": "In metaphase the chromatids are still held together by cohesin; they separate in anaphase.",
    "passages": ["fs-id1415542", "fs-id2046795"], "corrected_by": ["metaphase-maximally-condensed", "anaphase-separates-chromatids"],
}


def test_an_older_maps_misconception_still_brings_its_correcting_facts(pack):
    assert pack.misconceptions == {}  # v0.3: none
    pack = dataclasses.replace(pack, misconceptions={OLD_MISCONCEPTION["id"]: OLD_MISCONCEPTION})  # what a pack from a v0.2 map loads
    request = fact_request(pack, "q1", ["anaphase-definition"], misconception="chromatids-separate-in-metaphase")
    assert request.template["misconception"] == "chromatids-separate-in-metaphase"
    assert [c["fact"] for c in request.template["claims"]] == ["anaphase-definition", "metaphase-maximally-condensed", "anaphase-separates-chromatids"]
    assert request.required_facts == ("anaphase-definition",) and "fs-id1415542" in request.allowed
    assert check(pack, request, request.template) == []


def test_fact_requests_need_facts(pack):
    with pytest.raises(ValueError, match="at least one fact"):
        fact_request(pack, "q1", [])
    with pytest.raises(KeyError, match="no fact"):
        fact_request(pack, "q1", ["not-a-fact"])


# --------------------------------------------------------------------------- checking explanations


@pytest.fixture
def request_q1(pack):
    return fact_request(pack, "q1", ["mitosis-order"])


def test_a_correct_fact_claim_passes(pack, request_q1):
    assert check(pack, request_q1, explanation()) == []
    assert check(pack, request_q1, explanation(claims=[{"fact": "mitosis-order"}])) == []
    numeric = fact_request(pack, "q1", ["five-phases-of-mitosis"])
    assert check(pack, numeric, explanation(text="Mitosis has 5 phases.", citations=["fig-ch10_02_02real"], claims=[{"fact": "five-phases-of-mitosis", "field": "value", "value": 5}])) == []


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({"claims": [{"fact": "mitosis-order", "field": "items", "value": ["metaphase", "prophase"]}]}, "but the textbook says"),
        ({"claims": [{"fact": "mitosis-order", "field": "order", "value": "x"}]}, "has no field 'order'"),
        ({"claims": [{"fact": "mitosis-order", "field": "items"}]}, "names field 'items' but no value"),
        ({"claims": [{"fact": "g1-first"}]}, "is not one of this turn's facts"),
        ({"claims": [{"fact": "made-up"}]}, "not in the concept map"),
        ({"citations": ["fs-id1415542"]}, "must cite its passage 'fs-id2762821'"),
        ({"claims": []}, "missing a claim for fact 'mitosis-order'"),
        ({"text": "About 1/2 of mitosis is prophase."}, "'1/2', which is not in the calculator result or a cited passage"),
        ({"text": "Prophase follows meiosis."}, "out of scope for section 10.2"),
        ({"habitat": "q2"}, "this turn's habitat is 'q1'"),
        ({"citations": ["fs-id2762821", "fs-id2168285"]}, "is not one of this habitat's passages"),
    ],
)
def test_wrong_fact_explanations_are_caught(pack, request_q1, changes, expected):
    problems = check(pack, request_q1, explanation(**changes))
    assert any(expected in p for p in problems), problems


def test_packs_without_facts_reject_fact_claims(pack, request_q1):
    from dataclasses import replace

    from core.facts import FactBook

    bare = replace(pack, facts=FactBook({}))
    assert any("not in the concept map" in p for p in check(bare, request_q1, explanation()))


def test_calculator_requests_still_check_calculator_claims(pack):
    request = ExplanationRequest(kind="answer", habitat=fact_request(pack, "q1", ["mitosis-order"]).habitat, facts={"count": 5},
                                 allowed=frozenset({"fs-id2762821"}), template={})
    good = {"habitat": "q1", "text": "Five.", "citations": ["fs-id2762821"], "claims": [{"field": "count", "value": 5}]}
    assert check(pack, request, good) == []
    assert any("but the calculator gives 5" in p for p in check(pack, request, {**good, "claims": [{"field": "count", "value": 4}]}))


# --------------------------------------------------------------------------- a fact-based engine


class StageOrder(BaseGame):
    """Each round: name the stage at a position. Answers come only from the pack's ordering facts."""

    RULES = {"rounds": 2, "points": 1}
    ENGINE_ID = "stage-order"

    def setup(self):
        self.score = {"student": 0, "opponent": 0}

    def question(self):
        return self.pack.data["questions"][(self.round - 1) % len(self.pack.data["questions"])]

    def student_moves(self):
        items = self.pack.facts.order(self.question()["sequence"])
        return [{"type": "answer", "stage": s} for s in items]

    def apply_student(self, action):
        q = self.question()
        items = self.pack.facts.order(q["sequence"])
        if action.get("type") != "answer" or action.get("stage") not in items:
            raise ValueError("answer with one of the stages")
        correct = action["stage"] == items[0]
        self.score["student" if correct else "opponent"] += self.rules["points"]
        lead = f"{items[0]} comes first in {q['sequence']}."
        return fact_request(self.pack, q["id"], [q["fact"]], lead=lead)

    def scores(self):
        return dict(self.score)


def test_a_fact_based_engine_plays_with_grounded_explanations(pack):
    game = StageOrder(pack, seed=1, opponent=GenericScriptedOpponent())
    game.act({"type": "answer", "stage": "prophase"})
    game.act({"type": "answer", "stage": "S"})
    grounding = [e["data"] for e in game.events if e["kind"] == "grounding"]
    assert [g["passed"] for g in grounding] == [True, True] and all(g["source"] == "scripted" for g in grounding)
    explanations = [e["data"]["text"] for e in game.events if e["kind"] == "explanation"]
    assert explanations[0].startswith("prophase comes first in mitosis.") and "G₁" in explanations[1]
    assert game.over and game.scores() == {"student": 1, "opponent": 1}
    with pytest.raises(ValueError):
        StageOrder(pack, seed=1, opponent=GenericScriptedOpponent()).act({"type": "answer", "stage": "cytokinesis"})


class SuddenDeath(StageOrder):
    """StageOrder whose rules end the game at the first wrong answer, and the one who erred loses."""

    RULES = {"rounds": 5, "points": 1}

    def finished(self):
        return self.score["opponent"] > 0

    def winner(self):
        return "opponent" if self.score["opponent"] else None


def test_the_engine_can_end_the_game_early_and_name_the_winner(pack):
    game = SuddenDeath(pack, seed=1, opponent=GenericScriptedOpponent())
    game.act({"type": "answer", "stage": "prophase"})
    assert not game.over and game.view()["winner"] is None
    game.act({"type": "answer", "stage": "G₂"})  # wrong: the game ends in round 2 of 5
    assert game.over and game.round == 3 and game.view()["student_moves"] == []
    over = next(e["data"] for e in game.events if e["kind"] == "game_over")
    assert over["winner"] == "opponent" == game.view()["winner"]
    with pytest.raises(ValueError, match="over"):
        game.act({"type": "answer", "stage": "prophase"})


def test_without_the_hooks_the_higher_score_wins_after_the_last_round(pack):
    game = StageOrder(pack, seed=1, opponent=GenericScriptedOpponent())
    game.act({"type": "answer", "stage": "prophase"})
    game.act({"type": "answer", "stage": "G₁"})
    assert game.over and game.view()["winner"] == "student"
