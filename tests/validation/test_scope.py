"""Per-section scope: the concept map's out_of_scope terms drive validation, grounding, and the opponent prompt."""

import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from core.validation import OUT_OF_SCOPE, OUT_OF_SCOPE_TOPICS, errors, scope_pattern, scope_topics, validate_concepts, validate_pack
from games.founders import load_pack
from games.founders.llm_opponent import rules_prompt, system_blocks

ROOT = Path(__file__).resolve().parents[2]
CONCEPTS = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))
PACK = load_pack()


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


def test_golden_terms_match_the_fallback_on_the_golden_topics():
    samples = ["dihybrid", "epistasis", "independent assortment", "recombination", "crossing over", "linked genes", "gene linkage", "pedigree chart", "X-linked genes"]
    for text in samples:
        assert bool(scope_pattern(CONCEPTS).search(text)) == bool(OUT_OF_SCOPE.search(text)), text


def test_maps_without_out_of_scope_fall_back_to_section_12_2():
    data = {k: v for k, v in CONCEPTS.items() if k != "out_of_scope"}
    assert scope_pattern(data) is OUT_OF_SCOPE
    assert scope_topics(data) == OUT_OF_SCOPE_TOPICS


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


def test_pack_text_is_checked_against_its_concept_map(tmp_path):
    pack = json.loads((ROOT / "packs/founders/bio2e-12-2.json").read_text(encoding="utf-8"))
    pack["habitats"][0]["description"] += " Shaped by epistasis."
    assert "out of scope" in messages(validate_pack(pack, ROOT))


# --------------------------------------------------------------------------- pack, grounding, and prompt


def test_pack_carries_section_and_scope():
    assert PACK.section == {"number": "12.2", "title": "Characteristics and Traits"}
    assert PACK.out_of_scope_topics == tuple(CONCEPTS["out_of_scope"]["topics"])


def test_prompt_is_filled_from_the_pack():
    prompt = rules_prompt(PACK)
    assert "section 12.2 (Characteristics and Traits)" in prompt
    assert "the shorehopper." in prompt
    assert "Do not mention dihybrid crosses, independent assortment, epistasis, gene linkage, recombination, or pedigree charts." in prompt
    assert "$" not in prompt


def test_prompt_follows_another_section():
    other = replace(
        PACK,
        section={"number": "9.9", "title": "Made Up"},
        out_of_scope_topics=("meiosis",),
        data={**PACK.data, "species": {**PACK.data["species"], "name": "reefling"}},
    )
    prompt = rules_prompt(other)
    assert "section 9.9 (Made Up)" in prompt and "the reefling." in prompt
    assert "Do not mention meiosis." in prompt and "12.2" not in prompt
    assert system_blocks(other)[1]["text"].startswith('<textbook section="9.9"')


def test_system_prompt_is_byte_stable():
    assert system_blocks(PACK) == system_blocks(load_pack())
