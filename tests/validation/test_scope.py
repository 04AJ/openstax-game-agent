"""Per-section scope: the concept map's out_of_scope terms drive validation and grounding; there is no global fallback."""

import copy
import json
from pathlib import Path

import pytest

from core.validation import NO_SCOPE, errors, scope_pattern, scope_topics, validate_concepts

ROOT = Path(__file__).resolve().parents[2]
CONCEPTS = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))


def messages(issues):
    return "\n".join(str(i) for i in errors(issues))


def monohybrid(data):
    return next(c for c in data["concepts"] if c["id"] == "monohybrid-cross")


# --------------------------------------------------------------------------- matching


@pytest.mark.parametrize(
    "text",
    ["a dihybrid cross", "Epistasis hides it", "epistatic genes", "independent assortment", "gene linkage", "crossing over"],
)
def test_golden_terms_flag_neighboring_topics(text):
    assert scope_pattern(CONCEPTS).search(text)


@pytest.mark.parametrize("text", ["X-linked genes", "a monohybrid cross", "linkedin", "the parents"])
def test_golden_terms_leave_section_topics_alone(text):
    assert not scope_pattern(CONCEPTS).search(text)


def test_there_is_no_genetics_fallback():
    """Scope comes only from the concept map: without out_of_scope nothing is flagged (and a v0.1 map is warned)."""
    data = {k: v for k, v in CONCEPTS.items() if k != "out_of_scope"}
    assert scope_pattern(data) is NO_SCOPE and not NO_SCOPE.search("a dihybrid cross")
    assert scope_topics(data) == ()


# --------------------------------------------------------------------------- validation


def test_custom_terms_are_enforced_and_old_ones_dropped():
    data = copy.deepcopy(CONCEPTS)
    data["out_of_scope"] = {"topics": ["meiosis"], "terms": ["meio*"]}
    monohybrid(data)["summary"] += " This happens during meiosis."
    assert "out of scope for this section: 'meiosis'" in messages(validate_concepts(data, ROOT))
    data = copy.deepcopy(CONCEPTS)
    data["out_of_scope"] = {"topics": ["meiosis"], "terms": ["meio*"]}
    monohybrid(data)["summary"] += " Unlike a dihybrid cross."
    assert not errors(validate_concepts(data, ROOT))


def test_the_term_list_itself_is_not_flagged():
    assert not errors(validate_concepts(CONCEPTS, ROOT))


@pytest.mark.parametrize("terms", [["Dihybrid"], ["two  spaces"], ["*wild"], []])
def test_badly_formed_terms_fail_the_schema(terms):
    data = {**CONCEPTS, "out_of_scope": {"topics": ["x"], "terms": terms}}
    assert "schema" in messages(validate_concepts(data, ROOT))
