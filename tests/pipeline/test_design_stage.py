"""The design stage: the concept-game-mapper designs a new kind of game from the concept map
(with the game-idea-scout as its fallback), the design is checked against the map, and it becomes
the engine brief the engine generator builds to."""

import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from core.pipeline import Runner
from core.pipeline.design import MAPPER_SYSTEM, SCOUT_SYSTEM, NoMatch, design_to_brief
from core.pipeline.extract import extract_section
from core.pipeline.handoff import AwaitingDocument, DocumentRejected, HandoffLLM
from core.schema import load_schema
from core.validation import errors, validate_file
from core.validation.design import validate_design
from games.builtins import open_library
from conftest import SCREEN_DESIGN  # tests/ is on sys.path (its conftest.py)

ROOT = Path(__file__).resolve().parents[2]
CONCEPTS_12_2 = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))
CONCEPTS_10_2 = json.loads((ROOT / "packs/concepts/bio2e-10-2.concepts.json").read_text(encoding="utf-8"))
DESIGN_12_2 = json.loads((ROOT / "tests/fixtures/designs/bio2e-12-2.design.json").read_text(encoding="utf-8"))
DESIGN_10_2 = json.loads((ROOT / "tests/fixtures/designs/bio2e-10-2.design.json").read_text(encoding="utf-8"))


def problems(design, concepts=CONCEPTS_12_2):
    return "\n".join(str(i) for i in errors(validate_design(design, concepts)))


# --------------------------------------------------------------------------- the design and its checks


def test_the_fixture_designs_validate_as_files():
    for name in ("bio2e-12-2", "bio2e-10-2"):
        assert not errors(validate_file(ROOT / f"tests/fixtures/designs/{name}.design.json", ROOT))


def test_xinghes_skills_are_sent_unchanged():
    for skill, system in (("concept-game-mapper", MAPPER_SYSTEM), ("game-idea-scout", SCOUT_SYSTEM)):
        assert (ROOT / f"skills/{skill}/SKILL.md").read_text(encoding="utf-8") in system
    assert (ROOT / "skills/concept-game-mapper/references/game-pool.json").read_text(encoding="utf-8") in MAPPER_SYSTEM


def test_the_selection_rule():
    design = copy.deepcopy(DESIGN_12_2)
    design["scores"]["reasoning_necessity"] = 1
    assert "both 2" in problems(design)
    design["scores"] = {"structural_fit": 2, "reasoning_necessity": 2, "scientific_fidelity": 1, "simplicity": 1, "extension": 1}
    assert "below the selection threshold" in problems(design)
    design["scores"]["extension"] = 0
    assert "no dimension may score 0" in problems(design)


def test_a_level_must_answer_from_its_own_concept():
    design = copy.deepcopy(DESIGN_12_2)
    design["levels"][0]["answer"] = {"adapter": "codominance"}
    assert "is not computed by 'codominance'" in problems(design)
    design["levels"][0]["answer"] = {"facts": ["codominance-definition"]}
    assert "is a fact of 'codominance', not of 'monohybrid-cross'" in problems(design)
    design["levels"][0]["answer"] = {"facts": ["no-such-fact"]}
    assert "unknown fact 'no-such-fact'" in problems(design)
    design["levels"][0]["concept"] = "no-such-concept"
    assert "no concept 'no-such-concept'" in problems(design)


def test_a_level_asks_only_what_its_calculator_answers():
    design = copy.deepcopy(DESIGN_12_2)
    design["levels"][2]["answer"]["asks"] = ["phenotype_ratio"]
    assert "doesn't answer 'phenotype_ratio' for 'test-cross'" in problems(design)


def test_prerequisites_are_earlier_levels():
    design = copy.deepcopy(DESIGN_12_2)
    design["levels"][0]["prerequisites"] = ["hidden-genotype"]
    assert "is not an earlier level" in problems(design)


def test_a_design_stays_in_its_section():
    design = copy.deepcopy(DESIGN_12_2)
    design["limits"] = "No dihybrid crosses."
    assert "out of scope for this section: 'dihybrid'" in problems(design)


def test_a_needs_adapter_concept_is_facts_only():
    concepts = json.loads((ROOT / "skills/adapter-writer/examples/bio2e-12-3.concepts.json").read_text(encoding="utf-8"))
    design = copy.deepcopy(DESIGN_12_2)
    design["levels"] = [{**design["levels"][0], "concept": "epistasis", "answer": {"adapter": "two_gene_cross"}}]
    assert "facts-only until adapter 'two_gene_cross' is accepted" in problems(design, concepts)
    design["levels"][0]["answer"] = {"facts": ["epistasis-definition"]}
    assert not problems(design, concepts)


def test_misconceptions_have_no_field():
    design = copy.deepcopy(DESIGN_12_2)
    design["levels"][0]["misconception"] = "a plausible wrong idea"
    assert "schema" in problems(design)


# --------------------------------------------------------------------------- the brief


def test_the_brief_is_built_from_the_design_and_the_concept_map():
    brief = design_to_brief(DESIGN_12_2, CONCEPTS_12_2)
    request_schema = load_schema("generation-request")
    assert not list(Draft202012Validator({**request_schema["$defs"]["brief"], "$defs": request_schema["$defs"]}).iter_errors(brief))
    assert brief["genre"] == "cross planning and probabilistic sampling" and brief["inspirations"] == ["Genotype: A Mendelian Genetics Game"]
    assert brief["sources"] and all(s["url"].startswith("https://") for s in brief["sources"])  # the pool card's checked sources
    assert brief["content"] == {"fact_kinds": [], "calculators": ["monohybrid_cross", "incomplete_dominance", "test_cross"]}
    assert set(brief["objectives"]) <= set(CONCEPTS_12_2["learning_objectives"])  # word for word
    assert [lv["id"] for lv in brief["levels"]] == ["dominance", "in-between", "hidden-genotype"]
    assert brief["levels"][0]["mastery_evidence"] and brief["transfer_task"] == DESIGN_12_2["transfer_task"]
    facts = design_to_brief(DESIGN_10_2, CONCEPTS_10_2)
    assert facts["content"] == {"fact_kinds": ["ordering", "definition"], "calculators": []}


# --------------------------------------------------------------------------- through the handoff


def request(**extra):
    return {
        "schema_version": "0.1", "section": "12.2", "game_id": "planner", "title": "Planner",
        "engine": {"new": {"name": "Cross Planner", "description": "Plan crosses and predict the litter."}}, **extra,
    }


@pytest.fixture
def job(tmp_path):
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    folder = tmp_path / "job"
    runner = Runner(library, HandoffLLM(folder), tmp_path / "runs", tmp_path / "db.sqlite", extract=lambda s, r=None: extract_section(s, r, fetch=False))
    runner.ui_builder = None
    folder.mkdir()
    (folder / "concepts.response.json").write_text(json.dumps(CONCEPTS_12_2), encoding="utf-8")
    return runner, folder, tmp_path


def answer(folder, task, document):
    (folder / f"{task}.response.json").write_text(json.dumps(document), encoding="utf-8")


def rehearse(runner, tmp_path, req=None):
    return runner.rehearse(req or request(), tmp_path / "rehearsal")


HANDOFF = {
    "objective": "Predict a single-gene cross's offspring ratio.",
    "concept_model": "Segregation and dominance.",
    "constraints": {"audience": "college", "minutes": 15, "medium": "web"},
    "rejected_candidates": [{"id": "set", "reason": "No cross to predict."}],
    "missing_thinking_action": "combine independent chances",
    "misleading_analogies": [],
    "scout_instruction": "Find simple games that combine independent chances.",
}
SCOUT_CARD = {
    "id": "dice-breeder", "title": "Dice Breeder", "family": "probability drafting",
    "thinking_action": "Combine independent chances.", "observed_mechanic": "Players draft dice and predict sums.",
    "sources": [{"url": "https://example.org/dice-breeder"}], "adaptation": {"core_rule": "Each die is a gamete."},
}


def test_the_design_task_carries_the_concept_map_and_its_passages(job):
    runner, folder, tmp_path = job
    _, err = rehearse(runner, tmp_path)
    assert isinstance(err, AwaitingDocument) and err.task == "design"
    task = (folder / "design.task.md").read_text(encoding="utf-8")
    assert "The supplied chapter is this section's concept map" in task and '"monohybrid_cross"' in task and "fs-id" in task
    assert "Plan crosses and predict the litter." in task and "Don't include misconceptions" in task


def test_a_design_from_a_card_outside_the_pool_is_rejected(job, design_doc):
    runner, folder, tmp_path = job
    doc = design_doc("12.2")
    doc["design"]["mechanic"]["card"] = "chess"
    answer(folder, "design", doc)
    _, err = rehearse(runner, tmp_path)
    assert isinstance(err, DocumentRejected) and "'chess' is not a card in the game pool" in (folder / "design.feedback.md").read_text(encoding="utf-8")


def test_a_rejected_card_is_negative_evidence_not_a_choice(job, design_doc):
    runner, folder, tmp_path = job
    doc = design_doc("12.2")
    doc["design"]["mechanic"]["card"] = "osmos"
    answer(folder, "design", doc)
    _, err = rehearse(runner, tmp_path)
    assert isinstance(err, DocumentRejected) and "rejected card" in (folder / "design.feedback.md").read_text(encoding="utf-8")


def test_levels_use_only_the_selected_concepts(job, design_doc):
    runner, folder, tmp_path = job
    answer(folder, "design", design_doc("12.2"))
    _, err = rehearse(runner, tmp_path, request(concepts=["monohybrid-cross", "test-cross"]))
    assert isinstance(err, DocumentRejected) and "weren't selected" in (folder / "design.feedback.md").read_text(encoding="utf-8")


def test_a_design_stays_within_an_approved_researched_brief(job, design_doc):
    runner, folder, tmp_path = job
    answer(folder, "design", design_doc("12.2"))
    req = request()
    req["engine"]["new"]["brief"] = {"genre": "quiz", "content": {"fact_kinds": ["definition"], "calculators": ["monohybrid_cross"]}}
    _, err = rehearse(runner, tmp_path, req)
    assert isinstance(err, DocumentRejected)
    assert "levels use calculators ['incomplete_dominance', 'test_cross'] that the approved brief doesn't name" in (folder / "design.feedback.md").read_text(encoding="utf-8")


def test_no_match_is_a_hard_stop(job):
    runner, folder, tmp_path = job
    answer(folder, "design", {"status": "no_match", "missing_mechanic": "combining independent chances", "reason": "nothing in the pool"})
    report, err = rehearse(runner, tmp_path)
    assert isinstance(err, NoMatch) and "combining independent chances" in str(err)
    assert report["stages"][-1]["name"] == "design" and report["stages"][-1]["status"] == "failed"


def test_the_scout_is_the_fallback_and_the_mapper_chooses_again(job, design_doc):
    runner, folder, tmp_path = job
    answer(folder, "design", {"status": "needs_scout", "handoff": HANDOFF})
    _, err = rehearse(runner, tmp_path)
    assert isinstance(err, AwaitingDocument) and err.task == "scout"
    scout_task = (folder / "scout.task.md").read_text(encoding="utf-8")
    assert "game-idea-scout" in scout_task and "combine independent chances" in scout_task and "searched.json" in scout_task

    answer(folder, "scout", {"status": "candidates_found", "objective": HANDOFF["objective"], "cards": [SCOUT_CARD]})
    _, err = rehearse(runner, tmp_path)
    assert isinstance(err, DocumentRejected) and "URLs your searches did not return" in (folder / "scout.feedback.md").read_text(encoding="utf-8")
    (folder / "scout.searched.json").write_text(json.dumps(["https://example.org/dice-breeder"]), encoding="utf-8")
    answer(folder, "scout", {"status": "candidates_found", "objective": HANDOFF["objective"], "cards": [SCOUT_CARD]})
    _, err = rehearse(runner, tmp_path)
    assert isinstance(err, AwaitingDocument) and err.task == "design-scouted"
    assert "Dice Breeder" in (folder / "design-scouted.task.md").read_text(encoding="utf-8")

    answer(folder, "design-scouted", {"status": "needs_scout", "handoff": HANDOFF})
    _, err = rehearse(runner, tmp_path)
    assert isinstance(err, DocumentRejected) and "the scout has already returned its cards" in (folder / "design-scouted.feedback.md").read_text(encoding="utf-8")
    doc = design_doc("12.2")
    doc["design"]["mechanic"]["card"] = "dice-breeder"
    answer(folder, "design-scouted", doc)
    report, err = rehearse(runner, tmp_path)
    assert isinstance(err, AwaitingDocument) and err.task == "screen-design"  # the instructor described the game: no researched screen
    answer(folder, "screen-design", SCREEN_DESIGN)
    report, err = rehearse(runner, tmp_path)
    assert isinstance(err, AwaitingDocument) and err.task == "engine"
    design = next(s for s in report["stages"] if s["name"] == "design")
    assert design["detail"]["scouted"] == ["dice-breeder"] and design["detail"]["mechanic"] == "dice-breeder"
    assert "Dice Breeder" in (folder / "engine.task.md").read_text(encoding="utf-8")  # the scout's card is the brief's inspiration


def test_the_scout_finding_nothing_is_a_hard_stop(job):
    runner, folder, tmp_path = job
    answer(folder, "design", {"status": "needs_scout", "handoff": HANDOFF})
    answer(folder, "scout", {"status": "no_match", "objective": HANDOFF["objective"], "cards": []})
    _, err = rehearse(runner, tmp_path)
    assert isinstance(err, NoMatch) and "found no candidate" in str(err)


def test_the_design_is_saved_with_the_run(job, design_doc):
    runner, folder, tmp_path = job
    answer(folder, "design", design_doc("12.2"))
    rehearse(runner, tmp_path)
    assert json.loads((tmp_path / "rehearsal/design.json").read_text(encoding="utf-8"))["id"] == "cross-planner"


def test_each_level_says_when_it_asks_for_cer_and_the_engine_generator_is_told():
    from core.pipeline.engine_gen import brief_lines

    design = copy.deepcopy(DESIGN_12_2)
    tiers = ["none", "end"] + ["each"] * (len(design["levels"]) - 2)
    for level, tier in zip(design["levels"], tiers):
        level["reasoning"] = tier
    assert problems(design) == ""
    brief = design_to_brief(design, CONCEPTS_12_2)
    assert [lv["reasoning"] for lv in brief["levels"]] == tiers
    text = "\n".join(brief_lines(brief))
    assert "reasoning_asked(action)" in text and "Reasoning (CER): none." in text and "Reasoning (CER): end." in text
    design["levels"][0]["reasoning"] = "sometimes"
    assert "sometimes" in problems(design)  # only none, end or each
