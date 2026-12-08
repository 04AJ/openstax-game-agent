"""The adapters stage: Claude writes an adapter for each `needs_adapter` concept, the gate keeps it
only if it reproduces the book's results, and the concepts switch over. Run through Claude Code's
handoff, on §12.3 with the adapter-writer's worked example as the answers."""

import copy
import json
from pathlib import Path

import pytest

from core.calculators import CalculatorError
from core.calculators import run as calculate
from core.library import LibraryError
from core.pipeline import Runner
from core.pipeline.adapter_writer import needed_adapters
from core.pipeline.extract import extract_section
from core.pipeline.handoff import AwaitingDocument, DocumentRejected, HandoffLLM
from core.validation import errors, validate_concepts
from games.builtins import open_library
from conftest import seed_example_game  # tests/ is on sys.path (its conftest.py)

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "skills/adapter-writer/examples"
MAP_12_3 = json.loads((EXAMPLE / "bio2e-12-3.concepts.json").read_text(encoding="utf-8"))
CODE = (EXAMPLE / "two_gene_cross.py").read_text(encoding="utf-8")
ENTRY = json.loads((EXAMPLE / "registry.json").read_text(encoding="utf-8"))["adapters"][0]
TASK = "adapter-two_gene_cross"


def request(**extra):
    return {"schema_version": "0.1", "section": "12.3", "engine": {"existing": "punnett-duel"}, "game_id": "laws", "title": "Laws", **extra}


def answer(folder, document, task):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{task}.response.json").write_text(json.dumps(document), encoding="utf-8")


def adapter_document(code=CODE, **changes):
    return {
        "name": "two_gene_cross",
        "description": ENTRY["description"],
        "asks": ENTRY["asks"],
        "inputs": ENTRY["inputs"],
        "sample_field": "genotypes",
        "code": code,
        "problem_templates": [
            {"concept": "independent-assortment", "id": "dihybrid-ratio", "ask": "phenotype_ratio", "prompt": "Cross {parent1} with {parent2}. What phenotype ratio do the offspring show?"},
            {"concept": "epistasis", "id": "masked-ratio", "ask": "phenotype_ratio", "prompt": "With {phenotypes}, what ratio does {parent1} x {parent2} give?"},
        ],
        **changes,
    }


@pytest.fixture
def job(tmp_path):
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    seed_example_game(library)  # Punnett Duel, the engine the request builds for
    folder = tmp_path / "job"
    runner = Runner(library, HandoffLLM(folder), tmp_path / "runs", tmp_path / "db.sqlite", extract=lambda s, r=None: extract_section(s, r, fetch=False))
    answer(folder, MAP_12_3, "concepts")
    return runner, library, folder, tmp_path


def rehearse(runner, tmp_path):
    return runner.rehearse(request(), tmp_path / "rehearsal")


def moved_on(report):
    """The adapters stage passed and the run went on to the pack (which then waits for its document)."""
    return [(s["name"], s["status"]) for s in report["stages"]][-2:] == [("adapters", "ok"), ("pack", "failed")]


def test_the_example_map_needs_one_adapter_for_two_concepts():
    assert {name: [c["id"] for c in cs] for name, cs in needed_adapters(MAP_12_3).items()} == {"two_gene_cross": ["independent-assortment", "epistasis"]}


def test_a_needs_adapter_concept_is_facts_only_until_its_adapter_exists():
    issues = validate_concepts(MAP_12_3, ROOT)
    assert not errors(issues)
    assert sum("facts only until adapter 'two_gene_cross' exists" in i.message for i in issues) == 2


def test_needs_adapter_must_not_name_a_hand_written_calculator():
    data = copy.deepcopy(MAP_12_3)
    data["concepts"][0]["needs_adapter"] = "monohybrid_cross"
    assert any("name it as the concept's `adapter`" in i.message for i in errors(validate_concepts(data, ROOT)))


def test_a_concept_naming_an_unregistered_adapter_is_an_error():
    data = copy.deepcopy(MAP_12_3)
    concept = data["concepts"][2]
    concept["adapter"] = concept.pop("needs_adapter")
    assert any("unknown adapter 'two_gene_cross'" in i.message for i in errors(validate_concepts(data, ROOT)))


def test_textbook_checks_without_needs_adapter_are_refused_by_the_schema():
    data = copy.deepcopy(MAP_12_3)
    del data["concepts"][2]["needs_adapter"]
    assert any("schema" in i.message for i in errors(validate_concepts(data, ROOT)))


def test_the_stage_writes_gates_saves_and_switches(job, _own_adapters_dir):
    runner, library, folder, tmp_path = job
    report, err = rehearse(runner, tmp_path)
    assert isinstance(err, AwaitingDocument) and err.task == TASK
    task = (folder / f"{TASK}.task.md").read_text(encoding="utf-8")
    assert "9/16" in task and "fs-id883702" in task and "two_gene_cross.py" in task  # the checks, passages, worked example

    answer(folder, adapter_document(), TASK)
    report, err = rehearse(runner, tmp_path)
    assert moved_on(report) and isinstance(err, AwaitingDocument) and err.task == "pack"
    stage = next(s for s in report["stages"] if s["name"] == "adapters")
    assert stage["status"] == "ok" and stage["detail"]["switched"] == ["independent-assortment", "epistasis"]
    assert [(o["name"], o["status"], o["approved"]) for o in stage["detail"]["adapters"]] == [("two_gene_cross", "accepted", False)]
    assert any("awaits a person's approval" in w for w in stage["warnings"])

    registry = json.loads((_own_adapters_dir / "registry.json").read_text(encoding="utf-8"))
    entry = registry["adapters"][0]
    assert (entry["name"], entry["generated"], entry["approved"]) == ("two_gene_cross", True, False)
    assert [u["concept"] for u in entry["used_by"]] == ["independent-assortment", "epistasis"]
    evidence = Path(entry["used_by"][0]["concept_map"])
    assert evidence.parent == _own_adapters_dir / "concepts" and evidence.is_file()
    assert (_own_adapters_dir / "two_gene_cross.py").read_text(encoding="utf-8") == CODE

    switched = json.loads((tmp_path / "rehearsal/concepts.json").read_text(encoding="utf-8"))
    epistasis = next(c for c in switched["concepts"] if c["id"] == "epistasis")
    assert epistasis["adapter"] == "two_gene_cross" and "needs_adapter" not in epistasis
    assert epistasis["problem_templates"] == [{"id": "masked-ratio", "ask": "phenotype_ratio", "prompt": "With {phenotypes}, what ratio does {parent1} x {parent2} give?"}]

    # The saved registry passes the gate on its own (validate-pack), and students still can't use it.
    from core.validation import validate_file

    assert not errors(validate_file(_own_adapters_dir / "registry.json", ROOT))
    with pytest.raises(CalculatorError, match="not approved yet"):
        calculate("two_gene_cross", {"parent1": "AaBb", "parent2": "AaBb", "phenotypes": {"A_B_": "t", "A_bb": "t", "aaB_": "t", "aabb": "o"}})


def test_rehearsing_again_changes_nothing_and_keeps_a_persons_approval(job, _own_adapters_dir):
    runner, library, folder, tmp_path = job
    answer(folder, adapter_document(), TASK)
    rehearse(runner, tmp_path)
    registry = _own_adapters_dir / "registry.json"
    data = json.loads(registry.read_text(encoding="utf-8"))
    data["adapters"][0].update(approved=True, approved_by="a reviewer")
    registry.write_text(json.dumps(data, indent=2), encoding="utf-8")
    before = registry.read_text(encoding="utf-8")
    report, err = rehearse(runner, tmp_path)
    assert moved_on(report) and registry.read_text(encoding="utf-8") == before
    assert next(s for s in report["stages"] if s["name"] == "adapters")["detail"]["adapters"][0]["approved"] is True


def test_an_approved_adapter_is_rewritten_only_after_a_person_withdraws_approval(job, _own_adapters_dir):
    runner, library, folder, tmp_path = job
    answer(folder, adapter_document(), TASK)
    rehearse(runner, tmp_path)
    registry = _own_adapters_dir / "registry.json"
    data = json.loads(registry.read_text(encoding="utf-8"))
    data["adapters"][0].update(approved=True, approved_by="a reviewer")
    registry.write_text(json.dumps(data, indent=2), encoding="utf-8")
    rewritten = CODE.replace("Two-gene crosses:", "Two-gene crosses (rewritten):")
    answer(folder, adapter_document(code=rewritten), TASK)
    rehearse(runner, tmp_path)
    assert (_own_adapters_dir / "two_gene_cross.py").read_text(encoding="utf-8") == CODE  # approved code stays
    data["adapters"][0].update(approved=False)
    registry.write_text(json.dumps(data, indent=2), encoding="utf-8")
    rehearse(runner, tmp_path)
    assert (_own_adapters_dir / "two_gene_cross.py").read_text(encoding="utf-8") == rewritten


def test_changed_code_withdraws_an_approval(_own_adapters_dir):
    from core.pipeline.adapter_writer import _register

    _register(_own_adapters_dir, "two_gene_cross", CODE, {"description": "d", "asks": ["a"], "inputs": []}, [("m.json", "c")])
    registry = _own_adapters_dir / "registry.json"
    data = json.loads(registry.read_text(encoding="utf-8"))
    data["adapters"][0].update(approved=True, approved_by="a reviewer")
    registry.write_text(json.dumps(data), encoding="utf-8")
    _register(_own_adapters_dir, "two_gene_cross", CODE.replace("\n", "\r\n"), {}, [("m.json", "c")])  # line endings don't count
    assert json.loads(registry.read_text(encoding="utf-8"))["adapters"][0]["approved"] is True
    _register(_own_adapters_dir, "two_gene_cross", CODE + "# more\n", {}, [("m.json", "d")])
    entry = json.loads(registry.read_text(encoding="utf-8"))["adapters"][0]
    assert entry["approved"] is False and "approved_by" not in entry
    assert entry["used_by"] == [{"concept_map": "m.json", "concept": "c"}, {"concept_map": "m.json", "concept": "d"}]


def test_an_approved_adapter_is_reused_without_claude(job, adapters):
    runner, library, folder, tmp_path = job
    _, err = rehearse(runner, tmp_path)
    assert err.task == TASK  # unapproved: the writer is asked (identical code would change nothing)
    adapters.approve()
    report, err = rehearse(runner, tmp_path)
    assert moved_on(report)
    stage = next(s for s in report["stages"] if s["name"] == "adapters")
    assert stage["detail"]["adapters"][0]["status"] == "reused" and stage["attempts"] == []


def test_an_approved_adapter_that_does_not_fit_is_not_used(job, adapters):
    runner, library, folder, tmp_path = job
    adapters.approve()
    adapters.file.write_text(adapters.file.read_text(encoding="utf-8").replace("return list(product(*pairs))", "return list(product(*pairs))[:1]"), encoding="utf-8")
    report, err = rehearse(runner, tmp_path)
    assert moved_on(report)
    stage = next(s for s in report["stages"] if s["name"] == "adapters")
    assert stage["detail"]["adapters"][0]["status"] == "rejected" and stage["detail"]["switched"] == []


def test_reused_adapter_skips_the_writer_after_a_restart(job, adapters):
    runner, library, folder, tmp_path = job
    adapters.approve()
    report, err = rehearse(runner, tmp_path)
    assert moved_on(report) and not (folder / f"{TASK}.task.md").exists()
    stage = next(s for s in report["stages"] if s["name"] == "adapters")
    assert stage["detail"]["adapters"][0]["status"] == "reused" and stage["attempts"] == []


def test_a_wrong_adapter_goes_back_with_the_gates_problems(job):
    runner, library, folder, tmp_path = job
    wrong = CODE.replace('f"{x}_", f"{x.lower()}{x.lower()}"', 'f"{x.lower()}{x.lower()}", f"{x}_"').replace("phenotypes[table[_dominance_class(genotype)]] += 1", "phenotypes[table[_dominance_class(genotype)]] += 2 if 'r' in genotype else 1")
    answer(folder, adapter_document(code=wrong), TASK)
    _, err = rehearse(runner, tmp_path)
    assert isinstance(err, DocumentRejected) and err.task == TASK
    feedback = (folder / f"{TASK}.feedback.md").read_text(encoding="utf-8")
    assert "textbook says" in feedback


def test_templates_must_fit_the_adapter(job):
    runner, library, folder, tmp_path = job
    doc = adapter_document()
    doc["problem_templates"] = [
        {"concept": "linkage", "id": "a", "ask": "phenotype_ratio", "prompt": "?"},
        {"concept": "epistasis", "id": "b", "ask": "dominance", "prompt": "{gene}?"},
    ]
    answer(folder, doc, TASK)
    _, err = rehearse(runner, tmp_path)
    issues = "\n".join(err.attempts[-1].issues)
    for problem in ("not one of the concepts this adapter serves", "is not in asks", "placeholders ['gene']", "give concept 'independent-assortment' at least one"):
        assert problem in issues


def test_a_rejected_adapter_leaves_its_concepts_facts_only_and_the_run_goes_on(job, _own_adapters_dir):
    runner, library, folder, tmp_path = job
    for _ in range(3):
        answer(folder, adapter_document(code="def run(inputs):\n    return {}\n"), TASK)
        report, err = rehearse(runner, tmp_path)
    assert moved_on(report)
    assert any("was not accepted" in w for w in report["stages"][-2]["warnings"])
    concepts = json.loads((tmp_path / "rehearsal/concepts.json").read_text(encoding="utf-8"))
    assert all(c.get("needs_adapter") == "two_gene_cross" and "adapter" not in c for c in concepts["concepts"] if c["id"] != "linkage")
    assert not (_own_adapters_dir / "registry.json").exists()


def test_a_concept_without_textbook_checks_is_skipped(job):
    runner, library, folder, tmp_path = job
    data = copy.deepcopy(MAP_12_3)
    for c in data["concepts"]:
        c.pop("textbook_checks", None)
    answer(folder, data, "concepts")
    report, err = rehearse(runner, tmp_path)
    assert moved_on(report)
    stage = next(s for s in report["stages"] if s["name"] == "adapters")
    assert stage["detail"]["adapters"][0]["status"] == "skipped" and stage["detail"]["switched"] == []


# --------------------------------------------------------------------------- approval


def test_no_pack_or_game_is_approved_while_its_adapter_is_not(tmp_path, adapters):
    """A Punnett Duel pack whose concept map also has a concept computed by a generated adapter."""
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    seed_example_game(library)
    concepts = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))
    concepts["source"]["extract"] = "extract.json"
    first = concepts["concepts"][0]
    concepts["concepts"].append({
        "id": "two-genes", "name": "Two genes", "summary": "Two genes sort independently.", "objectives": [0],
        "passages": [first["primary_passage"]], "primary_passage": first["primary_passage"], "adapter": "two_gene_cross",
        "textbook_checks": [{**MAP_12_3["concepts"][2]["textbook_checks"][1], "passage": first["primary_passage"]}],
    })
    pack = json.loads((ROOT / "games/examples/punnett_duel/example-pack.json").read_text(encoding="utf-8"))
    extract = json.loads((ROOT / "content/extracted/bio2e-12-2.json").read_text(encoding="utf-8"))
    entry = library.put_pack("two-genes", pack, concepts, extract, "draft")
    with pytest.raises(LibraryError) as refused:
        library.approve("packs", entry.id, entry.version)
    assert "adapter 'two_gene_cross' is not approved" in refused.value.issues
    adapters.approve()
    assert library.approve("packs", entry.id, entry.version).status == "approved"
