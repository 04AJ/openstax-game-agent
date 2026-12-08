"""Instructions on how to play (core.instructions): the check, the gate, filling a game's rules in,
approval, generation, and Add instructions for an engine that has none (with a fake Anthropic client)."""

import copy
import json
import shutil
import time

import pytest
from fastapi.testclient import TestClient

from core.instructions import fill, fill_tips, instruction_problems, outdated, shape_problems
from core.library import LibraryError
from core.pipeline import StructuredLLM
from core.pipeline.instructions_gen import INSTRUCTION_KEYS
from core.sandbox.gates import run_gates
from games.builtins import open_library
from server.app import create_app

from conftest import seed_example_game  # tests/ is on sys.path (its conftest.py)
from test_engine_gen import document, fake_client, generate  # tests/sandbox is on sys.path (rootdir-relative)
from test_sandbox import CONCEPTS, EXAMPLE, EXTRACT, PACK

MANIFEST = json.loads((EXAMPLE / "manifest.json").read_text(encoding="utf-8"))
RULES = {"rounds": 6, "correct_points": 2, "wrong_points": 1, "claim_points": 1, "offered": 3, "square_from": 4}
MOVES = {"predict", "square", "pass"}


def manifest(**changes):
    return {**copy.deepcopy(MANIFEST), **changes}


def steps(*bodies):
    return [{"title": f"Step {i}", "body": b} for i, b in enumerate(bodies, 1)]


# --------------------------------------------------------------------------- the check


def test_the_reference_instructions_pass():
    assert instruction_problems(MANIFEST, RULES, MOVES, CONCEPTS, PACK) == []


def test_missing_or_misshapen_instructions():
    assert "no how_to_play" in shape_problems({"engine_id": "x"})[0]
    assert any("4 steps; write 2 or 3" in p for p in shape_problems(manifest(how_to_play=MANIFEST["how_to_play"] * 2)))
    assert any("title" in p for p in shape_problems(manifest(how_to_play=[{"title": "", "body": "b"}] * 3)))
    assert any("body must be 1 to 140" in p for p in shape_problems(manifest(how_to_play=steps("x" * 141, "Click Predict."))))
    assert any("needs tips" in p for p in shape_problems(manifest(tips=None)))
    assert any("no tip for the move 'pass'" in p for p in shape_problems(manifest(tips={"predict": "Predict scores."})))
    assert any("'trade', which is neither" in p for p in shape_problems(manifest(tips={**MANIFEST["tips"], "trade": "Trade."})))
    assert any("tips['end'] must be 1 to 140" in p for p in shape_problems(manifest(tips={**MANIFEST["tips"], "end": "x" * 141})))
    assert any("move_names" in p for p in shape_problems(manifest(move_names={})))
    assert any("needs gameplay_loop" in p for p in shape_problems(manifest(gameplay_loop=None)))
    assert any("needs win_condition" in p for p in shape_problems(manifest(win_condition=" ")))
    assert any("win_condition must be at most" in p for p in shape_problems(manifest(win_condition="x" * 400)))


def test_the_gameplay_loop_and_win_condition_follow_the_same_rules():
    numbers = manifest(win_condition="After 6 rounds, the higher score wins.", gameplay_loop="Score +{points} each round.")
    problems = instruction_problems(numbers, RULES, MOVES)
    assert "win_condition says 6, which is RULES['rounds']: write {rounds} so a settings preset can change it" in problems
    assert any(p.startswith("gameplay_loop: {points} is not a RULES key") for p in problems)
    fact = next(f for f in CONCEPTS["facts"] if len(f["quote"].split()) > 8)
    answer = manifest(gameplay_loop=f"Remember: {' '.join(fact['quote'].split()[:8])}")
    assert any("repeat the textbook's words" in p for p in instruction_problems(answer, RULES, MOVES, CONCEPTS))
    term = next(t for t in CONCEPTS["out_of_scope"]["terms"] if not t.endswith("*"))
    outside = manifest(win_condition=f"The first to explain {term} wins.")
    assert any("outside this section" in p for p in instruction_problems(outside, RULES, MOVES, CONCEPTS))


def test_rule_numbers_must_be_placeholders_that_exist():
    bad = manifest(how_to_play=steps("The game lasts 6 rounds.", "Click Predict or Pass this round.", "A right answer scores +{points}."))
    problems = instruction_problems(bad, RULES, MOVES)
    assert any("says 6, which is RULES['rounds']: write {rounds}" in p for p in problems)
    assert any("{points} is not a RULES key" in p for p in problems)


def test_every_move_must_be_described_by_its_name():
    problems = instruction_problems(manifest(), RULES, MOVES | {"trade"})
    assert problems == ["move_names has no name for the student move 'trade'"]
    unnamed = manifest(move_names={**MANIFEST["move_names"], "predict": "Guess"})
    assert instruction_problems(unnamed, RULES, MOVES) == ["the tip for the move 'predict' doesn't name it by its button, 'Guess'"]


def test_tips_follow_the_same_rules():
    tips = {**MANIFEST["tips"], "predict": "Predict scores 2 points.", "rival": "The rival gains +{gold}."}
    problems = instruction_problems(manifest(tips=tips), RULES, MOVES)
    assert "tips['predict'] says 2, which is RULES['correct_points']: write {correct_points} so a settings preset can change it" in problems
    assert any(p.startswith("tips['rival']: {gold} is not a RULES key") for p in problems)
    fact = next(f for f in CONCEPTS["facts"] if len(f["quote"].split()) > 8)
    told = manifest(tips={**MANIFEST["tips"], "wrong": " ".join(fact["quote"].split()[:8])})
    assert any("repeat the textbook's words" in p for p in instruction_problems(told, RULES, MOVES, CONCEPTS))


def test_older_long_instructions_are_outdated_not_missing():
    long = manifest(how_to_play=steps("a", "b", "c", "d"), tips=None)
    assert outdated(long) and not outdated(MANIFEST) and not outdated({"engine_id": "x"})


def test_instructions_may_not_give_away_textbook_answers():
    fact = next(f for f in CONCEPTS["facts"] if len(f["quote"].split()) > 8)
    quoted = manifest(how_to_play=MANIFEST["how_to_play"][:4] + steps(f"Remember: {' '.join(fact['quote'].split()[:8])}"))
    assert any("repeat the textbook's words" in p for p in instruction_problems(quoted, RULES, MOVES, CONCEPTS))
    term = next(t for t in CONCEPTS["out_of_scope"]["terms"] if not t.endswith("*"))
    outside = manifest(how_to_play=MANIFEST["how_to_play"][:4] + steps(f"No {term} here."))
    assert any("outside this section" in p for p in instruction_problems(outside, RULES, MOVES, CONCEPTS))


def test_an_order_from_the_textbook_is_an_answer():
    concepts = {"facts": [{"id": "order", "kind": "ordering", "quote": "", "fields": {"sequence": "s", "items": ["alpha", "beta", "gamma"]}}]}
    told = manifest(how_to_play=MANIFEST["how_to_play"][:4] + steps("Alpha always comes before beta."))
    assert instruction_problems(told, RULES, MOVES, concepts) == ["the instructions give away the order in fact 'order'"]


def test_fill_uses_the_games_rules_and_adds_the_reasoning_step():
    filled = fill(MANIFEST["how_to_play"], {**RULES, "rounds": 4}, {"mode": "off"})
    assert "4 rounds" in filled[0]["body"] and len(filled) == len(MANIFEST["how_to_play"])
    optional = fill(MANIFEST["how_to_play"], RULES, {"mode": "optional", "min_chars": 20, "bonus": 1})
    assert optional[-1]["title"] == "Explain your thinking" and "20+ characters" in optional[-1]["body"] and "+1" in optional[-1]["body"]
    mandatory = fill(MANIFEST["how_to_play"], RULES, {"mode": "mandatory", "min_chars": 15, "bonus": 1})
    assert mandatory[-1]["body"].startswith("Each answer needs") and all(len(s["body"]) <= 140 for s in [*optional, *mandatory])
    assert fill(None, RULES, {"mode": "optional"}) == []
    tips = fill_tips(MANIFEST["tips"], {**RULES, "correct_points": 5})
    assert "+5" in tips["predict"] and set(tips) == set(MANIFEST["tips"]) and fill_tips(None, RULES) == {}


# --------------------------------------------------------------------------- the gate and generation


def test_the_gate_checks_instructions_after_the_simulated_games(tmp_path):
    folder = tmp_path / "engine"
    shutil.copytree(EXAMPLE, folder)
    (folder / "manifest.json").write_text(json.dumps(manifest(how_to_play=None)), encoding="utf-8")
    report = run_gates(folder, PACK, CONCEPTS, EXTRACT)
    assert not report.passed and "no how_to_play" in report.issues[0]
    assert report.games and all(g["move_types"] == ["pass", "predict", "square"] and g["rules"]["rounds"] == 6 for g in report.games)


def test_generation_sends_instruction_problems_back_and_keeps_the_instructions():
    hardcoded = document(how_to_play=steps("The game lasts 6 rounds.", "Click Predict or Pass this round.", "Win."))
    result, client = generate(hardcoded, document())
    assert len(client.requests) == 2 and any("write {rounds}" in i for i in result.attempts[0].issues)
    assert result.manifest["how_to_play"] == MANIFEST["how_to_play"] and result.manifest["move_names"] == MANIFEST["move_names"]
    assert result.manifest["gameplay_loop"] == MANIFEST["gameplay_loop"] and result.manifest["win_condition"] == MANIFEST["win_condition"]


# --------------------------------------------------------------------------- approval and Add instructions


@pytest.fixture
def old_engine(tmp_path):
    """A library holding a generated engine from before instructions were required, and a pack for it,
    next to an approved game whose engine (Cycle Sprint) has instructions."""
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    seed_example_game(library, "cycle_sprint")
    files = {p.relative_to(EXAMPLE).as_posix(): p.read_bytes() for p in EXAMPLE.rglob("*") if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}
    bare = {k: v for k, v in MANIFEST.items() if k not in INSTRUCTION_KEYS}
    library.put_engine(bare, "draft", files=files)
    library.put_pack("punnett-duel-12-2", copy.deepcopy(PACK), CONCEPTS, EXTRACT)
    return tmp_path, library


def test_an_engine_without_instructions_cannot_be_approved(old_engine):
    _, library = old_engine
    with pytest.raises(LibraryError, match="no instructions on how to play"):
        library.approve("engines", "punnett-duel", 1)
    with pytest.raises(LibraryError, match="no instructions on how to play"):
        library.put_engine({k: v for k, v in MANIFEST.items() if k != "how_to_play"}, "approved")


def test_add_instructions_makes_the_next_version_which_can_be_approved(old_engine):
    tmp_path, _ = old_engine
    good = {k: MANIFEST[k] for k in INSTRUCTION_KEYS}
    hardcoded = {**good, "how_to_play": steps("The game lasts 6 rounds.", "Click Predict or Pass this round.", "Win.")}
    fake = fake_client(hardcoded, good)
    client = TestClient(create_app(db_path=tmp_path / "db.sqlite", web_dist=tmp_path / "x", pipeline_llm=StructuredLLM(fake)))

    listed = {e["id"]: e for e in client.get("/api/library/engines").json()}
    assert listed["punnett-duel"]["summary"]["instructions"] is False and listed["cycle-sprint"]["summary"]["instructions"] is True
    refused = client.post("/api/library/engines/punnett-duel/v/1/approve")
    assert refused.status_code == 400 and "instructions" in refused.json()["detail"]["message"]

    job = client.post("/api/instructor/engines/punnett-duel/v/1/instructions").json()
    deadline = time.monotonic() + 60
    while job["status"] == "working":
        assert time.monotonic() < deadline
        time.sleep(0.05)
        job = client.get(f"/api/instructor/instructions/{job['id']}").json()
    assert job["status"] == "done", job["error"]
    assert job["engine"]["version"] == 2 and job["engine"]["status"] == "draft" and len(fake.requests) == 2
    assert "write {rounds}" in str(fake.requests[1]["messages"])  # the first try's problem went back

    v2 = client.get("/api/library/engines/punnett-duel/v/2").json()
    assert v2["content"]["how_to_play"] == MANIFEST["how_to_play"] and v2["content"]["entry"] == "engine.py"
    assert client.post("/api/library/engines/punnett-duel/v/2/approve").status_code == 200
    again = client.post("/api/instructor/engines/punnett-duel/v/2/instructions")
    assert again.status_code == 400 and "already has" in again.json()["detail"]["message"]
    assert client.post("/api/instructor/engines/cycle-sprint/v/1/instructions").status_code == 400
    assert client.get("/api/instructor/instructions/nope").status_code == 404


def test_the_library_flags_older_long_instructions(old_engine):
    tmp_path, library = old_engine
    long = {**{k: v for k, v in MANIFEST.items() if k != "tips"}, "how_to_play": steps("a", "b", "c", "d"), "engine_id": "long-duel"}
    files = {p.relative_to(EXAMPLE).as_posix(): p.read_bytes() for p in EXAMPLE.rglob("*") if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}
    library.put_engine(long, "draft", files=files)
    client = TestClient(create_app(db_path=tmp_path / "db.sqlite", web_dist=tmp_path / "x", pipeline_llm=None))
    listed = {e["id"]: e["summary"] for e in client.get("/api/library/engines").json()}
    assert listed["long-duel"]["outdated_instructions"] and not listed["long-duel"]["instructions"]
    assert not listed["punnett-duel"]["outdated_instructions"]  # none at all is "no instructions", not outdated
    assert not listed["cycle-sprint"]["outdated_instructions"] and listed["cycle-sprint"]["instructions"]

