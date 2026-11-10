"""A fact-based engine (games/examples/cycle_sprint, §10.2): gates, sandbox play, generation, and its pack builder."""

import copy
import json
import shutil
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from core.engine_pack import generic_pack_issues
from core.pipeline import GenerationError, StructuredLLM
from core.pipeline.builders import get_builder
from core.pipeline.builders.base import selection_problems
from core.pipeline.engine_gen import _static_problems, generate_engine
from core.sandbox.gates import check_pack, run_gates, write_pack_dir
from core.sandbox.process import SandboxGame
from core.sandbox.ui_build import build_ui, ui_build_unavailable_reason
from core.schema import load_schema

from test_engine_gen import UI, fake_client  # tests/sandbox is on sys.path (rootdir-relative)

ROOT = Path(__file__).resolve().parents[2]
SPRINT = ROOT / "games/examples/cycle_sprint"
PACK = json.loads((SPRINT / "example-pack.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((SPRINT / "pack.schema.json").read_text(encoding="utf-8"))
ENGINE_PY = (SPRINT / "engine.py").read_text(encoding="utf-8")
CONCEPTS = json.loads((ROOT / "packs/concepts/bio2e-10-2.concepts.json").read_text(encoding="utf-8"))
EXTRACT = json.loads((ROOT / "content/extracted/bio2e-10-2.json").read_text(encoding="utf-8"))


def card(pack, card_id):
    return next(c for c in pack["cards"] if c["id"] == card_id)


# --------------------------------------------------------------------------- the reference engine


def test_the_fact_engine_passes_every_gate():
    report = run_gates(SPRINT, PACK, CONCEPTS, EXTRACT)
    assert report.passed, report.issues
    assert len(report.games) == 4 and all(g["over"] and g["explanations"] for g in report.games)
    assert "core.genetics" not in ENGINE_PY and "self.pack.facts" in ENGINE_PY and _static_problems(ENGINE_PY) == []


def test_answers_come_from_facts_and_explanations_quote_the_textbook(tmp_path):
    game = SandboxGame(SPRINT, write_pack_dir(PACK, CONCEPTS, EXTRACT, tmp_path / "pack"), seed=3)
    try:
        view = game.view()
        table = view["state"]["table"]
        assert view["engine"] == "cycle-sprint" and len(table) == 3 and view["student_moves"][-1] == {"type": "pass"}
        mitosis = next((c for c in table if c["id"].startswith("mitosis-")), None)
        first = table[0]
        game.act({"type": "answer", "card": first["id"], "choice": first["choices"][0]})
        explanation = next(e["data"] for e in game.events if e["kind"] == "explanation")
        assert "The textbook says: “" in explanation["text"] and all(c.get("fact") for c in explanation["claims"])
        assert all(e["data"]["passed"] for e in game.events if e["kind"] == "grounding")
        with pytest.raises(ValueError, match="choose one of"):
            game.act({"type": "answer", "card": game.view()["state"]["table"][0]["id"], "choice": "meiosis"})
        with pytest.raises(ValueError, match="unknown action type"):
            game.act({"type": "guess"})
        assert mitosis is None or mitosis["choices"] == ["prophase", "prometaphase", "metaphase", "anaphase", "telophase"]
    finally:
        game.close()


@pytest.mark.parametrize(
    "change, expected",
    [
        (lambda p: card(p, "mitosis-1").update(fact="g0-definition"), "a position card needs a ordering fact"),
        (lambda p: card(p, "mitosis-1").update(position=9), "position must be between 1 and 5"),
        (lambda p: card(p, "g0-term").update(misconception="dna-copied-during-mitosis"), "'misconception' was unexpected"),  # removed with v0.3 maps
        (lambda p: p.update(cards=p["cards"][:5]), "needs at least 12 cards"),
        (lambda p: [c.update(ask="category") for c in p["cards"] if c["id"] == "cleavage-furrow"] and p.update(cards=[c for c in p["cards"] if c["id"] != "cell-plate"]), "at least two different answers"),
    ],
)
def test_the_engine_checks_its_own_packs(change, expected):
    bad = copy.deepcopy(PACK)
    change(bad)
    problems = check_pack(SPRINT, bad, CONCEPTS, EXTRACT)
    assert any(expected in p for p in problems), problems


def test_every_pack_gets_fact_provenance():
    bad = copy.deepcopy(PACK)
    card(bad, "mitosis-1")["fact"] = "made-up-fact"
    problems = generic_pack_issues(bad, CONCEPTS, EXTRACT, SCHEMA, "cycle-sprint")
    assert any("unknown fact 'made-up-fact'" in p for p in problems)


def test_selected_concepts_limit_the_facts_a_pack_uses():
    assert selection_problems(PACK, ["mitosis-stages", "interphase", "cytokinesis", "g0-phase"], CONCEPTS) == []
    problems = selection_problems(PACK, ["mitosis-stages"], CONCEPTS)
    assert len(problems) == 1 and "interphase-order" in problems[0]


# --------------------------------------------------------------------------- generating a fact-based engine


def document(**changes):
    manifest = json.loads((SPRINT / "manifest.json").read_text(encoding="utf-8"))
    doc = {
        "score_field": "score",
        "engine_py": ENGINE_PY,
        "pack_schema": SCHEMA,
        "example_pack": copy.deepcopy(PACK),
        "ui_game_tsx": UI,
        "how_to_play": manifest["how_to_play"],
        "tips": manifest["tips"],
        "move_names": manifest["move_names"],
        "gameplay_loop": manifest["gameplay_loop"],
        "win_condition": manifest["win_condition"],
    }
    return {**doc, **changes}


def request(**extra):
    return {
        "schema_version": "0.1", "section": "10.2", "game_id": "cycle-quiz", "title": "Cycle Quiz",
        "engine": {"new": {"name": "Cycle Quiz", "description": "Pick a card and answer from the choices; the rival claims cards too."}},
        **extra,
    }


def test_a_section_without_a_calculator_gets_a_fact_based_engine():
    client = fake_client(document())
    result = generate_engine(StructuredLLM(client), request(), CONCEPTS, EXTRACT, "cycle-quiz")
    assert result.report.passed and result.pack["game"] == "cycle-quiz" and result.pack["section"] == "10.2"
    system, prompt = client.requests[0]["system"][1]["text"], client.requests[0]["messages"][0]["content"]
    assert '<reference_engine name="cycle-sprint" file="engine.py">' in system and '<reference_engine name="punnett-duel" file="engine.py">' in system
    assert '<contract file="core/facts.py">' in system and "No selected concept has a calculator" in prompt


BRIEF = {
    "genre": "multiple-choice card race",
    "content": {"fact_kinds": ["classification", "definition", "ordering"], "calculators": []},
    "answers": "Each card names a fact; the answer is a position in an ordering, a term, or a category, and the choices are its siblings.",
    "objectives": ["Describe the three stages of interphase", "Define the quiescent G0 phase"],
    "ui": "Three cards on the table; the chosen card's choices as buttons.",
    "why": "Retrieval practice on the stage order.",
    "inspirations": ["Trivial Pursuit"],
    "sources": [{"title": "Study", "url": "https://example.edu/study"}],
}


def test_generation_builds_to_an_approved_brief():
    client = fake_client(document())
    req = request()
    req["engine"]["new"]["brief"] = BRIEF
    assert list(Draft202012Validator(load_schema("generation-request")).iter_errors(req)) == []
    result = generate_engine(StructuredLLM(client), req, CONCEPTS, EXTRACT, "cycle-quiz")
    prompt = client.requests[0]["messages"][0]["content"]
    assert "Build to this design brief, from game research" in prompt and "- Genre: multiple-choice card race" in prompt
    assert "Define the quiescent G0 phase" in prompt and "- The screen: Three cards" in prompt and "classification, definition, ordering" in prompt
    manifest = result.manifest
    assert manifest["genre"] == "multiple-choice card race" and manifest["brief"] == BRIEF
    assert manifest["content"] == {"fact_kinds": ["classification", "definition", "ordering"], "min_facts": 6, "calculators": []}


def test_a_researched_screen_design_reaches_the_generator():
    client = fake_client(document())
    req = request()
    screen = {"layout": "A full-width timeline with a tray of stage cards below it.", "board": "A timeline of the cell cycle with empty slots.",
              "pieces": "Stage cards labeled with their names; an unplaced card is faded.", "interaction": "Drag a card by clicking it, then a slot.",
              "focus": "Only the card in hand and its slots light up.", "encoding": "One color per phase family, each labeled in the legend."}
    req["engine"]["new"]["brief"] = {**BRIEF, "screen": screen}
    assert list(Draft202012Validator(load_schema("generation-request")).iter_errors(req)) == []
    generate_engine(StructuredLLM(client), req, CONCEPTS, EXTRACT, "cycle-line")
    prompt = client.requests[0]["messages"][0]["content"]
    assert "- Screen layout: A full-width timeline" in prompt and "- Screen encoding: One color per phase family" in prompt


def test_the_generator_draws_creatures_only_for_games_about_organisms():
    from core.pipeline.engine_gen import SYSTEM

    assert "Organisms only when the game is about them" in SYSTEM and "draw no creatures" in SYSTEM
    assert "Decided by the design brief" in SYSTEM


def test_the_example_pack_uses_only_the_briefs_fact_kinds():
    req = request()
    req["engine"]["new"]["brief"] = {**BRIEF, "content": {"fact_kinds": ["definition"], "calculators": []}}
    with pytest.raises(GenerationError) as err:
        generate_engine(StructuredLLM(fake_client(document(), document(), document())), req, CONCEPTS, EXTRACT, "cycle-quiz")
    assert any("the approved brief's content is ['definition'] facts, but the pack also uses ['classification', 'ordering']" in i for i in err.value.attempts[0].issues)


def test_a_generated_engine_without_a_brief_still_gets_a_content_manifest():
    result = generate_engine(StructuredLLM(fake_client(document())), request(), CONCEPTS, EXTRACT, "cycle-quiz")
    assert "brief" not in result.manifest and "genre" not in result.manifest and result.manifest["content"]["fact_kinds"] == ["classification", "definition", "ordering"]


def test_engines_must_take_answers_from_facts_or_a_calculator():
    hollow = ENGINE_PY.replace("pack.facts", "pack.data").replace("from core.grounding import ExplanationRequest, fact_request", "from core.grounding import ExplanationRequest")
    problems = _static_problems(hollow)
    assert any("must take its answers from the textbook" in p for p in problems)
    with pytest.raises(GenerationError):
        generate_engine(StructuredLLM(fake_client(document(engine_py=hollow), document(engine_py=hollow), document(engine_py=hollow))),
                        request(), CONCEPTS, EXTRACT, "cycle-quiz")


def test_the_example_pack_may_use_only_selected_concepts_facts():
    with pytest.raises(GenerationError) as err:
        generate_engine(StructuredLLM(fake_client(document(), document(), document())), request(concepts=["mitosis-stages"]), CONCEPTS, EXTRACT, "cycle-quiz")
    assert any("facts of concepts that were not selected" in i for i in err.value.attempts[0].issues)


def test_the_generated_builder_writes_fact_packs():
    client = fake_client(copy.deepcopy(PACK))
    pack_request = {"schema_version": "0.1", "section": "10.2", "engine": {"existing": "cycle-sprint"}, "game_id": "sprint-two", "title": "Sprint Two"}
    built = get_builder("cycle-sprint", generated=True)(StructuredLLM(client), CONCEPTS, EXTRACT, pack_request, engine_dir=SPRINT)
    assert built.pack["pack_id"] == "cycle-sprint/sprint-two" and "the textbook facts or a calculator" in client.requests[0]["system"][0]["text"]


@pytest.mark.skipif(ui_build_unavailable_reason() is not None, reason=str(ui_build_unavailable_reason()))
def test_the_fact_engine_ui_builds(tmp_path):
    folder = tmp_path / "engine"
    shutil.copytree(SPRINT, folder, ignore=shutil.ignore_patterns("dist", "__pycache__"))
    assert build_ui(folder) == []
