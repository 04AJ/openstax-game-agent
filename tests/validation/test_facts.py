"""Textbook facts (core/facts.py) and concept maps (v0.2 and later): every answer a game can give is a quoted textbook statement."""

import copy
import json
from pathlib import Path

import pytest

from core.facts import FactBook, fact_issues, quote_supports
from core.validation import errors, validate_concepts

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))
CELL_CYCLE = json.loads((ROOT / "packs/concepts/bio2e-10-2.concepts.json").read_text(encoding="utf-8"))
EXTRACT = json.loads((ROOT / "content/extracted/bio2e-12-2.json").read_text(encoding="utf-8"))
PASSAGES = {p["id"]: p for p in EXTRACT["passages"]}
CONCEPT_PASSAGES = {c["id"]: c["passages"] for c in GOLDEN["concepts"]}


@pytest.fixture
def concepts():
    return copy.deepcopy(GOLDEN)


def fact(concepts, fact_id):
    return next(f for f in concepts["facts"] if f["id"] == fact_id)


def messages(issues):
    return "\n".join(str(i) for i in errors(issues))


def problems(*facts):
    return [f"{where}: {message}" for where, message in fact_issues(list(facts), PASSAGES, CONCEPT_PASSAGES)]


# --------------------------------------------------------------------------- quote support


@pytest.mark.parametrize(
    "value, supported",
    [
        ("monohybrid cross", True),
        ("Monohybrid  Cross", True),  # case and spacing don't matter
        ("monohybrid crosses", True),  # nor a plural ending
        ("hybrid cross", False),  # but words must be whole
        ("dihybrid cross", False),
        (2, True),  # "two"
        (1, True),  # "first"
        (3, False),
        (True, False),
    ],
)
def test_quote_support(value, supported):
    quote = "The first two parents form a monohybrid cross."
    assert quote_supports(quote, value) is supported


def test_quotes_with_curly_apostrophes_and_digits():
    assert quote_supports("Mendel’s 7 traits", "Mendel's") and quote_supports("Mendel’s 7 traits", 7)
    assert not quote_supports("ages 40 and 41", 4)


# --------------------------------------------------------------------------- fact checks


def test_the_golden_facts_are_all_backed_by_the_textbook():
    assert len(GOLDEN["facts"]) == 40 and problems(*GOLDEN["facts"]) == []
    assert {f["kind"] for f in GOLDEN["facts"]} >= {"definition", "property", "cause_effect", "quantity", "example", "function", "location", "comparison"}


def test_each_kind_of_unsupported_fact_is_caught():
    good = fact(GOLDEN, "hemizygous-definition")
    cases = {
        "not word for word in passage": {**good, "quote": "Males are hemizygous because they have one allele"},
        "unknown passage": {**good, "passage": "fs-id0000000"},
        "is not one of 'x-linked'": {**good, "passage": "fs-id1983358"},
        "unknown concept": {**good, "concept": "photosynthesis"},
        "needs 'meaning'": {**good, "fields": {"term": "hemizygous"}},
        "not a field of a definition": {**good, "fields": {**good["fields"], "example": "males"}},
        "'two alleles' is not in the quote": {**good, "fields": {"term": "hemizygous", "meaning": "two alleles"}},
        "unknown kind": {**good, "kind": "anecdote"},
        "value: must be a number": {**fact(GOLDEN, "four-rabbit-alleles"), "fields": {"subject": "c gene", "value": "four"}},
        "position: must be a whole number": {**good, "kind": "sequence", "fields": {"sequence": "males", "item": "allele", "position": 1.5}},
    }
    for expected, bad in cases.items():
        found = problems(bad)
        assert any(expected in p for p in found), (expected, found)


def test_duplicate_fact_ids_are_caught():
    good = fact(GOLDEN, "hemizygous-definition")
    assert any("duplicate fact id" in p for p in problems(good, good))


# --------------------------------------------------------------------------- concept map v0.2


def test_validation_runs_the_fact_checks(concepts):
    fact(concepts, "test-cross-partner")["fields"]["property"] = "crossed with a homozygous dominant organism"
    assert "is not in the quote" in messages(validate_concepts(concepts, ROOT))


# Misconceptions as a v0.2 map held them (v0.3 has none); library versions made before v0.3 still carry them.
CARRIERS = {
    "id": "males-can-be-carriers", "concept": "x-linked", "wrong_idea": "A male can be an unaffected carrier of an X-linked recessive allele.",
    "correction": "Males are hemizygous: with only one X-linked allele, whatever they carry is expressed.",
    "passages": ["fs-id1837277", "fs-id1341900", "fs-id1805225"], "corrected_by": ["hemizygous-definition"],
}
BLENDS = {
    "id": "heterozygote-blends-permanently", "concept": "incomplete-dominance",
    "wrong_idea": "An intermediate heterozygote means the alleles blended, so pink x pink gives only pink.",
    "correction": "Alleles keep their integrity; a pink self-cross gives red, pink, and white offspring in a 1:2:1 ratio.",
    "passages": ["fs-id2951937", "fs-id1871522"],
    "signature": {"gene": "snapdragon_flower_color", "parent1": "CR/CW", "parent2": "CR/CW", "field": "phenotypes", "wrong_answer": {"pink": "1"}},
}


def as_v02(concepts, *misconceptions):
    """The map as a v0.2 map with these misconceptions."""
    return {**concepts, "schema_version": "0.2", "misconceptions": [copy.deepcopy(m) for m in misconceptions]}


def without_calculator(concepts, concept_id):
    c = next(c for c in concepts["concepts"] if c["id"] == concept_id)
    c["adapter"] = None
    for key in ("example_gene", "problem_templates", "textbook_checks"):
        c.pop(key, None)
    return c


def test_facts_alone_cover_a_learning_objective(concepts):
    without_calculator(concepts, "test-cross")  # objective 2 is taught only by the test cross
    assert not errors(validate_concepts(concepts, ROOT))
    concepts["facts"] = [f for f in concepts["facts"] if f["concept"] != "test-cross"]
    assert "objective 2 has no concept with a fact or a calculator" in messages(validate_concepts(concepts, ROOT))


def test_a_v03_map_has_no_misconceptions(concepts):
    assert concepts["schema_version"] == "0.3" and "misconceptions" not in concepts
    assert "schema" in messages(validate_concepts({**concepts, "misconceptions": [CARRIERS]}, ROOT))


def test_older_maps_misconceptions_still_need_a_correcting_fact_or_a_signature(concepts):
    old = as_v02(concepts, CARRIERS)
    assert not errors(validate_concepts(old, ROOT))
    assert "'misconceptions' is a required property" in messages(validate_concepts(concepts | {"schema_version": "0.2"}, ROOT))
    m = old["misconceptions"][0]
    del m["corrected_by"]
    assert "needs corrected_by" in messages(validate_concepts(old, ROOT))
    m["corrected_by"] = ["no-such-fact"]
    assert "unknown fact 'no-such-fact'" in messages(validate_concepts(old, ROOT))
    m["corrected_by"] = ["codominance-definition"]
    assert "belongs to 'codominance', not 'x-linked'" in messages(validate_concepts(old, ROOT))


def test_v02_requires_facts_and_scope(concepts):
    for key in ("facts", "out_of_scope"):
        broken = {k: v for k, v in concepts.items() if k != key}
        assert f"'{key}' is a required property" in messages(validate_concepts(broken, ROOT))


def test_v01_maps_still_validate_but_cannot_hold_facts(concepts):
    old = {k: v for k, v in concepts.items() if k != "facts"}
    old["schema_version"] = "0.1"
    old["misconceptions"] = [{k: v for k, v in CARRIERS.items() if k != "corrected_by"}]
    assert not errors(validate_concepts(old, ROOT))
    assert "schema" in messages(validate_concepts({**old, "facts": concepts["facts"]}, ROOT))
    c = next(c for c in old["concepts"] if c["id"] == "zw-sex-linkage")
    del c["unsupported_reason"]
    assert "needs unsupported_reason" in messages(validate_concepts(old, ROOT))
    del c["adapter"]
    assert "'adapter' is a required property" in messages(validate_concepts(old, ROOT))


def test_a_calculator_concept_needs_its_checks_and_a_fact_concept_cannot_have_them(concepts):
    c = without_calculator(concepts, "test-cross")
    c["textbook_checks"] = [{"passage": "fs-id1404094", "gene": "pea_seed_color", "expect": {"x": 1}}]
    assert "schema" in messages(validate_concepts(concepts, ROOT))
    c.pop("textbook_checks")
    c["adapter"] = "test_cross"
    assert "'textbook_checks' is a required property" in messages(validate_concepts(concepts, ROOT))
    c["textbook_checks"] = []
    assert "a genetics concept needs example_gene" in messages(validate_concepts(concepts, ROOT))  # the plugin's own rules


# --------------------------------------------------------------------------- lookups


def test_fact_book_lookups():
    book = FactBook(GOLDEN)
    assert len(book) == 40 and "hemizygous-definition" in book
    assert book.value("four-rabbit-alleles", "value") == 4
    assert {f["id"] for f in book.for_concept("haploid-inheritance")} == {"haploid-one-allele"}
    assert all(f["kind"] == "example" for f in book.of_kind("example"))
    with pytest.raises(KeyError, match="no fact"):
        book.get("nope")
    with pytest.raises(KeyError, match="no field"):
        book.value("four-rabbit-alleles", "unit")


def test_the_cell_cycle_map_needs_no_calculator():
    """§10.2 is taught through facts alone, and validates with no errors. Its only warning lists the
    cited paragraphs no fact quotes yet (the "every fact" check)."""
    issues = validate_concepts(CELL_CYCLE, ROOT)
    assert [(i.level, i.where) for i in issues] == [("warning", "facts")]
    assert "7 cited body paragraph(s) have no fact quoting them" in issues[0].message
    assert not any(c.get("adapter") for c in CELL_CYCLE["concepts"])
    book = FactBook(CELL_CYCLE)
    assert book.order("mitosis") == ["prophase", "prometaphase", "metaphase", "anaphase", "telophase"]
    assert book.order("interphase") == ["G₁", "S", "G₂"]
    assert [f["fields"]["item"] for f in book.sequence("interphase")] == ["G₁ phase", "S phase", "G₂ phase"]


def test_orderings_must_follow_the_quote():
    extract = json.loads((ROOT / "content/extracted/bio2e-10-2.json").read_text(encoding="utf-8"))
    passages = {p["id"]: p for p in extract["passages"]}
    concept_passages = {c["id"]: c["passages"] for c in CELL_CYCLE["concepts"]}
    good = next(f for f in CELL_CYCLE["facts"] if f["id"] == "mitosis-order")

    def check(items):
        return [m for _, m in fact_issues([{**good, "fields": {**good["fields"], "items": items}}], passages, concept_passages)]

    assert check(good["fields"]["items"]) == []
    assert "not name these items in this order" in check(["metaphase", "prophase"])[0]
    assert "not in the quote" in check(["prophase", "cytokinesis"])[0]
    assert "at least two items" in check(["prophase"])[0]


def test_sequences_come_back_in_order():
    book = FactBook({"facts": [
        {"id": "b", "concept": "c", "kind": "sequence", "fields": {"sequence": "Interphase", "item": "S", "position": 2}},
        {"id": "a", "concept": "c", "kind": "sequence", "fields": {"sequence": "interphase", "item": "G1", "position": 1}},
        {"id": "z", "concept": "c", "kind": "sequence", "fields": {"sequence": "mitosis", "item": "prophase", "position": 1}},
    ]})
    assert [f["id"] for f in book.sequence("interphase")] == ["a", "b"]


def test_every_fact_a_cited_paragraph_states_should_be_recorded():
    """A cited body paragraph that no fact quotes is listed, so a reviewer can look for facts the map missed."""
    data = copy.deepcopy(CELL_CYCLE)
    extract = json.loads((ROOT / data["source"]["extract"]).read_text(encoding="utf-8"))
    body = {p["id"] for p in extract["passages"] if p["role"] == "body" and p["kind"] == "paragraph" and len(p["text"]) > 80}
    quoted = next(f["passage"] for f in data["facts"] if f["passage"] in body)
    before = next(i for i in validate_concepts(data, ROOT) if i.where == "facts").message
    assert quoted not in before
    data["facts"] = [f for f in data["facts"] if f["passage"] != quoted]
    after = next(i for i in validate_concepts(data, ROOT) if i.where == "facts").message
    assert quoted in after
