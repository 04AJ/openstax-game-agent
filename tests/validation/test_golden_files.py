"""The golden concept map validates, and each kind of mistake in it is caught."""

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from core.schema import load_schema
from core.validation import errors, validate_concepts, validate_file

from fake_adapters import FakeAdapters  # tests/validation is on sys.path (pytest rootdir-relative import)

ROOT = Path(__file__).resolve().parents[2]
CONCEPTS = ROOT / "packs/concepts/bio2e-12-2.concepts.json"


@pytest.fixture
def concepts():
    return json.loads(CONCEPTS.read_text(encoding="utf-8"))


@pytest.fixture
def snapdragon(concepts):
    """The concept map cut down to the one concept FakeAdapters can compute."""
    concepts["concepts"] = [c for c in concepts["concepts"] if c["id"] == "incomplete-dominance"]
    concepts["misconceptions"] = [m for m in concepts["misconceptions"] if m["concept"] == "incomplete-dominance"]
    concepts["concepts"][0]["prerequisites"] = []  # its prerequisites were cut with the other concepts
    return concepts


def messages(issues):
    return "\n".join(str(i) for i in errors(issues))


def adapter_errors(issues):
    """Errors from the adapter checks, ignoring coverage errors that cutting the map causes."""
    return [i for i in errors(issues) if "objective" not in i.message]


def concept(data, concept_id):
    return next(c for c in data["concepts"] if c["id"] == concept_id)


def fact(data, fact_id):
    return next(f for c in data["concepts"] for f in c.get("facts", []) if f["id"] == fact_id)


# --------------------------------------------------------------------------- golden file passes


def test_golden_file_is_valid():
    assert not errors(validate_file(CONCEPTS)), messages(validate_file(CONCEPTS))


def test_adapter_checks_are_reported_as_not_run_without_adapters(concepts):
    issues = validate_concepts(concepts, ROOT)
    not_run = [i for i in issues if "were not run" in i.message]
    assert len(not_run) == 1 and not_run[0].level == "warning"
    assert "22 textbook checks and 7 misconception signatures" in not_run[0].message
    assert "packs/adapters/bio2e/registry.json does not exist yet" in not_run[0].message


def test_concepts_without_adapters_answer_from_facts(concepts):
    by_source = {c["id"]: c["answer_source"] for c in concepts["concepts"]}
    assert {cid for cid, source in by_source.items() if source == "facts"} == {
        "pedigree-analysis",
        "zw-sex-linkage",
        "haploid-inheritance",
    }
    issues = validate_concepts(concepts, ROOT)
    assert any(i.where == "concepts[9](pedigree-analysis)" and "pedigree_inference" in i.message for i in issues)


# --------------------------------------------------------------------------- structural mistakes (no adapters needed)


def test_unknown_passage_is_caught(concepts):
    concept(concepts, "codominance")["passages"].append("fs-id0000000")
    assert "unknown passage 'fs-id0000000'" in messages(validate_concepts(concepts, ROOT))


def test_out_of_scope_topic_is_caught(concepts):
    concept(concepts, "monohybrid-cross")["summary"] += " A dihybrid cross gives 9:3:3:1."
    assert "out of scope" in messages(validate_concepts(concepts, ROOT))


def test_scope_does_not_scan_quotes(concepts):
    concepts["scope"]["exclude"].append("rather than the male")  # only in a quote from fs-id1967538
    assert not [i for i in errors(validate_concepts(concepts, ROOT)) if "quote" in i.where]


def test_invalid_scope_pattern_is_caught(concepts):
    concepts["scope"]["exclude"].append("(unclosed")
    assert "not a valid regular expression" in messages(validate_concepts(concepts, ROOT))


def test_uncovered_learning_objective_is_caught(concepts):
    concepts["concepts"] = [c for c in concepts["concepts"] if c["id"] != "test-cross"]
    concepts["misconceptions"] = [m for m in concepts["misconceptions"] if m["concept"] != "test-cross"]
    assert "objective 2 has no concept" in messages(validate_concepts(concepts, ROOT))


def test_prerequisite_cycle_is_caught(concepts):
    concept(concepts, "genotype-phenotype")["prerequisites"] = ["monohybrid-cross"]
    assert "cycle" in messages(validate_concepts(concepts, ROOT))


def test_schema_violation_is_caught(concepts):
    del concept(concepts, "codominance")["primary_passage"]
    assert "schema" in messages(validate_concepts(concepts, ROOT))


def test_check_citing_another_concepts_passage_is_caught(concepts):
    concept(concepts, "incomplete-dominance")["textbook_checks"][0]["passage"] = "fs-id1684660"
    assert "is not one of the concept's passages" in messages(validate_concepts(concepts, ROOT))


# --------------------------------------------------------------------------- facts


def test_quote_that_is_not_in_the_passage_is_caught(concepts):
    fact(concepts, "birds-females-heterogametic")["quote"] = "the sex with the non-homologous sex chromosomes is the male"
    assert "not found word for word in passage fs-id1967538" in messages(validate_concepts(concepts, ROOT))


def test_quote_may_wrap_differently(concepts):
    f = fact(concepts, "birds-females-heterogametic")
    f["quote"] = f["quote"].replace(" ", "\n   ", 3)
    assert not errors(validate_concepts(concepts, ROOT))


def test_fact_from_another_concepts_passage_is_caught(concepts):
    fact(concepts, "birds-females-heterogametic")["passage"] = "fs-id1568867"
    assert "is not one of the concept's passages" in messages(validate_concepts(concepts, ROOT))


def test_duplicate_fact_id_is_caught(concepts):
    fact(concepts, "birds-sex-linked-traits-in-females")["id"] = "birds-females-heterogametic"
    assert "duplicate id 'birds-females-heterogametic'" in messages(validate_concepts(concepts, ROOT))


def test_facts_concept_needs_facts(concepts):
    concept(concepts, "zw-sex-linkage")["facts"] = []
    assert "schema" in messages(validate_concepts(concepts, ROOT))


def test_textbook_checks_on_a_facts_concept_need_a_planned_adapter(concepts):
    zw = concept(concepts, "zw-sex-linkage")
    zw["textbook_checks"] = [{"passage": "fs-id1967538", "expect": {"x": 1}}]
    assert "needs_adapter" in messages(validate_concepts(concepts, ROOT))


def test_signature_on_a_facts_concept_is_caught(concepts):
    concepts["misconceptions"].append(
        {
            "id": "birds-like-mammals",
            "concept": "zw-sex-linkage",
            "wrong_idea": "Females are XX in every species.",
            "correction": "In birds, females carry the non-homologous sex chromosomes.",
            "passages": ["fs-id1967538"],
            "signature": {"field": "x", "wrong_answer": 1},
        }
    )
    assert "no adapter to check the signature against" in messages(validate_concepts(concepts, ROOT))


def test_misconception_citing_an_unknown_fact_is_caught(concepts):
    concepts["misconceptions"][0]["fact"] = "no-such-fact"
    assert "'no-such-fact' is not a fact of concept" in messages(validate_concepts(concepts, ROOT))


# --------------------------------------------------------------------------- answer mistakes (through an adapter provider)


def test_snapdragon_checks_pass_with_a_provider(snapdragon):
    assert not adapter_errors(validate_concepts(snapdragon, ROOT, FakeAdapters()))


def test_wrong_textbook_claim_is_caught(snapdragon):
    check = concept(snapdragon, "incomplete-dominance")["textbook_checks"][1]
    check["expect"]["phenotype_ratio"] = [["red", 3], ["white", 1]]
    assert "adapter computes" in messages(validate_concepts(snapdragon, ROOT, FakeAdapters()))


def test_signature_that_is_actually_correct_is_caught(snapdragon):
    misconception = next(m for m in snapdragon["misconceptions"] if m["id"] == "heterozygote-blends-permanently")
    misconception["signature"]["wrong_answer"] = {"red": "1/4", "pink": "1/2", "white": "1/4"}
    assert "actually correct" in messages(validate_concepts(snapdragon, ROOT, FakeAdapters()))


def test_unknown_adapter_is_caught(snapdragon):
    concept(snapdragon, "incomplete-dominance")["adapter"] = "blending_adapter"
    assert "unknown adapter 'blending_adapter'" in messages(validate_concepts(snapdragon, ROOT, FakeAdapters()))


def test_template_that_adapter_cannot_answer_is_caught(snapdragon):
    concept(snapdragon, "incomplete-dominance")["problem_templates"][0]["ask"] = "phenotype_ratio_by_sex"
    assert "cannot be answered" in messages(validate_concepts(snapdragon, ROOT, FakeAdapters()))


def test_adapter_failure_is_caught(snapdragon):
    concept(snapdragon, "incomplete-dominance")["textbook_checks"][0]["gene"] = "unknown_gene"
    assert "adapter 'incomplete_dominance' failed" in messages(validate_concepts(snapdragon, ROOT, FakeAdapters()))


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
