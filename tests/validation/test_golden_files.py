"""The golden files validate, and each kind of mistake in them is caught."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from core.schema import load_schema
from core.validation import errors, validate_concepts, validate_file

ROOT = Path(__file__).resolve().parents[2]
CONCEPTS = ROOT / "packs/concepts/bio2e-12-2.concepts.json"
CYCLE_CONCEPTS = ROOT / "packs/concepts/bio2e-10-2.concepts.json"


@pytest.fixture
def concepts():
    return json.loads(CONCEPTS.read_text(encoding="utf-8"))


def messages(issues):
    return "\n".join(str(i) for i in errors(issues))


def concept(data, concept_id):
    return next(c for c in data["concepts"] if c["id"] == concept_id)


# --------------------------------------------------------------------------- golden files pass


@pytest.mark.parametrize("path", [CONCEPTS, CYCLE_CONCEPTS], ids=["bio2e-12-2", "bio2e-10-2"])
def test_golden_file_is_valid(path):
    assert not errors(validate_file(path)), messages(validate_file(path))


def test_a_file_that_is_no_known_kind_is_rejected(tmp_path):
    other = tmp_path / "pack.json"
    other.write_text(json.dumps({"schema_version": "0.1", "species": {"name": "x"}}), encoding="utf-8")
    assert "not a concept map, an adapter registry, or a game design" in messages(validate_file(other, ROOT))


def test_concepts_without_facts_or_adapter_are_flagged_not_failed(concepts):
    """In the golden map, the concepts no adapter computes are taught through facts; without them they're flagged."""
    assert not [i for i in validate_concepts(concepts, ROOT) if i.level == "warning" and i.where != "facts"]
    for unsupported in ("pedigree-analysis", "zw-sex-linkage", "haploid-inheritance"):
        concepts["facts"] = [f for f in concepts["facts"] if f["concept"] != unsupported]
    issues = validate_concepts(concepts, ROOT)
    flagged = {i.where for i in issues if i.level == "warning" and "nothing a game can ask about" in i.message}
    assert flagged == {
        "concepts[9](pedigree-analysis)",
        "concepts[10](zw-sex-linkage)",
        "concepts[11](haploid-inheritance)",
    }
    assert not errors(issues)


def test_every_learning_objective_has_a_computable_concept(concepts):
    covered = {n for c in concepts["concepts"] if c["adapter"] for n in c["objectives"]}
    assert covered == set(range(len(concepts["learning_objectives"])))


# --------------------------------------------------------------------------- concept map mistakes


def test_unknown_passage_is_caught(concepts):
    concept(concepts, "codominance")["passages"].append("fs-id0000000")
    assert "unknown passage 'fs-id0000000'" in messages(validate_concepts(concepts, ROOT))


def test_wrong_textbook_claim_is_caught(concepts):
    check = concept(concepts, "incomplete-dominance")["textbook_checks"][1]
    check["expect"]["phenotype_ratio"] = [["red", 3], ["white", 1]]
    assert "adapter computes" in messages(validate_concepts(concepts, ROOT))


def test_an_older_maps_signature_that_is_actually_correct_is_caught(concepts):
    from test_facts import BLENDS, as_v02  # tests/validation is on sys.path (rootdir-relative)

    old = as_v02(concepts, BLENDS)
    assert not errors(validate_concepts(old, ROOT))
    old["misconceptions"][0]["signature"]["wrong_answer"] = {"red": "1/4", "pink": "1/2", "white": "1/4"}
    assert "actually correct" in messages(validate_concepts(old, ROOT))


def test_unknown_adapter_is_caught(concepts):
    concept(concepts, "codominance")["adapter"] = "epistasis_adapter"
    assert "unknown adapter" in messages(validate_concepts(concepts, ROOT))


def test_template_that_adapter_cannot_answer_is_caught(concepts):
    concept(concepts, "codominance")["problem_templates"][0]["ask"] = "phenotype_ratio_by_sex"
    assert "cannot be answered" in messages(validate_concepts(concepts, ROOT))


def test_out_of_scope_topic_is_caught(concepts):
    concept(concepts, "monohybrid-cross")["summary"] += " A dihybrid cross gives 9:3:3:1."
    assert "out of scope" in messages(validate_concepts(concepts, ROOT))


def test_uncovered_learning_objective_is_caught(concepts):
    concepts["concepts"] = [c for c in concepts["concepts"] if c["id"] != "test-cross"]
    assert "objective 2 has no concept" in messages(validate_concepts(concepts, ROOT))


def test_prerequisite_cycle_is_caught(concepts):
    concept(concepts, "genotype-phenotype")["prerequisites"] = ["monohybrid-cross"]
    assert "cycle" in messages(validate_concepts(concepts, ROOT))


def test_schema_violation_is_caught(concepts):
    del concept(concepts, "codominance")["primary_passage"]
    assert "schema" in messages(validate_concepts(concepts, ROOT))


# --------------------------------------------------------------------------- explanation schema


def test_explanation_schema_accepts_a_grounded_explanation():
    explanation = {
        "habitat": "ash-dunes",
        "text": "Gray x gray gives 1 black : 2 gray : 1 white, because the alleles never blended (fs-id1871522).",
        "citations": ["fs-id1871522"],
        "claims": [{"field": "phenotype_ratio", "value": [["black coat", 1], ["gray coat", 2], ["white coat", 1]]}],
        "misconception": "heterozygote-blends-permanently",
    }
    assert not list(Draft202012Validator(load_schema("explanation")).iter_errors(explanation))


def test_explanation_schema_rejects_uncited_prose():
    explanation = {"habitat": "ash-dunes", "text": "Trust me.", "citations": [], "claims": []}
    assert list(Draft202012Validator(load_schema("explanation")).iter_errors(explanation))


def test_the_repositorys_generated_adapters_pass_the_gate():
    """packs/adapters/bio2e/ (once the pipeline has written any): every adapter reproduces its checks."""
    registry = ROOT / "packs/adapters/bio2e/registry.json"
    if not registry.is_file():
        pytest.skip("no generated adapters yet")
    from core.validation import validate_file

    issues = validate_file(registry, ROOT)
    assert not errors(issues), messages(issues)
