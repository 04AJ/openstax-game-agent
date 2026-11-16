"""Heart Courier's typed and match questions (games/generated/heart_courier/engine.py), played in
process on its §40.3 example pack: what the screen is shown, the moves offered, and the grading."""

import json
from pathlib import Path

import pytest

from core.engine_pack import load_engine_pack
from core.sandbox.gates import write_pack_dir
from games.generated.heart_courier.engine import Game, question_parts, same_words, validate_pack

REPO = Path(__file__).resolve().parents[2]


def load(path):
    return json.loads((REPO / path).read_text(encoding="utf-8"))


PACK = load("games/generated/heart_courier/example-pack.json")


@pytest.fixture(scope="module")
def pack(tmp_path_factory):
    folder = write_pack_dir(PACK, load("packs/concepts/bio2e-40-3.concepts.json"), load("content/extracted/bio2e-40-3.json"), tmp_path_factory.mktemp("hc") / "pack")
    return load_engine_pack(folder)


def at_question(pack, qid, seed=1):
    """A game at the level holding question `qid`, with that question asked."""
    level = next(i for i, lv in enumerate(PACK["levels"]) if any(q["id"] == qid for q in lv["questions"]))
    game = Game(pack, seed=seed, opponent=object())
    game.enter_level(level)
    game.run = None  # past any worked walk
    q = game.pool[qid]
    if q.get("at"):
        from games.generated.heart_courier.engine import stop_index

        game.cell = stop_index(game.route, q["at"])
    game.ask_next = lambda: None  # keep the question for the test (answering asks the next one)
    parts = question_parts(pack, game.route, q)
    choices = list(parts["answer"])[::-1] if q["ask"] == "match" else [parts["answer"], *parts["pool"][:1]]
    game.current = {"q": q, "parts": parts, "choices": choices, "filler": False, "retry": False}
    return game, q, parts


def test_the_example_pack_passes_with_typed_and_match_questions(pack):
    assert validate_pack(pack) == []
    asks = {q["ask"] for lv in PACK["levels"] for q in lv["questions"]}
    assert {"type", "match", "choose", "fill"} <= asks


def test_typed_answers_ignore_case_articles_punctuation_and_plurals():
    assert same_words("Tricuspid Valves.", "tricuspid valve")
    assert same_words("the ventricles", "ventricles")
    assert not same_words("atria", "ventricles") and not same_words("   ", "ventricles")


def test_a_typed_question_shows_no_choices_and_grades_what_is_typed(pack):
    game, q, parts = at_question(pack, "type-ventricles")
    question = game.view_state()["question"]
    assert question["ask"] == "type" and question["choices"] == [] and "ventricles" not in question["before"] + question["after"]
    assert any(m["choice"] == parts["answer"] for m in game.student_moves())  # simulated games can play it
    game.apply_student({"type": "answer", "question": q["id"], "choice": "  The Ventricle "})
    assert game.last["correct"] is True

    game, q, _ = at_question(pack, "type-ventricles")
    game.apply_student({"type": "answer", "question": q["id"], "choice": "atria"})
    assert game.last["correct"] is False
    with pytest.raises(ValueError):
        game.apply_student({"type": "answer", "question": q["id"], "choice": ""})


def test_a_match_question_shows_both_sides_shuffled_and_grades_every_pair(pack):
    game, q, parts = at_question(pack, "chamber-jobs")
    question = game.view_state()["question"]
    assert question["left"] == ["atria", "ventricles", "right side of the heart", "left side"]
    assert sorted(question["choices"]) == sorted(parts["answer"]) and question["choices"] != parts["answer"]
    moves = game.student_moves()
    assert len(moves) == 24 and {"type": "answer", "question": q["id"], "matches": parts["answer"]} in moves
    game.apply_student({"type": "answer", "question": q["id"], "matches": parts["answer"]})
    assert game.last["correct"] is True

    game, q, parts = at_question(pack, "chamber-jobs")
    swapped = [parts["answer"][1], parts["answer"][0], *parts["answer"][2:]]
    game.apply_student({"type": "answer", "question": q["id"], "matches": swapped})
    assert game.last["correct"] is False
    with pytest.raises(ValueError):
        game.apply_student({"type": "answer", "question": q["id"], "matches": parts["answer"][:2]})


def test_levels_four_to_eight_open_with_a_typed_or_match_question(pack):
    openers = {i: lv["opens"] for i, lv in enumerate(PACK["levels"]) if lv.get("opens")}
    assert sorted(openers) == [3, 4, 5, 6, 7]
    for seed in range(3):
        for i, qid in openers.items():
            game = Game(pack, seed=seed, opponent=object())
            game.enter_level(i)
            q = game.current["q"]
            assert q["id"] == qid and q["ask"] in ("type", "match")
            # after the opener, the level goes on as before
            parts = game.current["parts"]
            right = {"matches": parts["answer"]} if q["ask"] == "match" else {"choice": parts["answer"]}
            game.apply_student({"type": "answer", "question": qid, **right})
            assert game.last["correct"] is True and game.current["q"]["id"] != qid


def test_bad_match_questions_are_refused(pack, tmp_path):
    bad = json.loads(json.dumps(PACK))
    level = next(lv for lv in bad["levels"] if lv["id"] == "receive-or-pump")
    level["questions"].append({"id": "mixed", "ask": "match", "fact": "atria-receive", "pairs": ["tricuspid-location"], "by": "structure", "field": "function", "at": "right-atrium"})
    level["questions"].append({"id": "one", "ask": "match", "fact": "atria-receive", "pairs": [], "by": "structure", "field": "function", "at": "right-atrium"})
    level["opens"] = "nope"
    next(lv for lv in bad["levels"] if lv["id"] == "valve-gates")["opens"] = "tricuspid-gate"
    folder = write_pack_dir(bad, load("packs/concepts/bio2e-40-3.concepts.json"), load("content/extracted/bio2e-40-3.json"), tmp_path / "bad")
    problems = validate_pack(load_engine_pack(folder))
    assert any("mixed" in p and "function facts" in p for p in problems)
    assert any(".one" in p and "two to four" in p for p in problems)
    assert any("opens names 'nope'" in p for p in problems) and any("opens names 'tricuspid-gate', a gate" in p for p in problems)
