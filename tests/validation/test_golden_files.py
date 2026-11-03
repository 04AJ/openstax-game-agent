"""The golden files validate, and each kind of mistake in them is caught."""

import copy
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

import core.genetics as G
from core.schema import load_schema
from core.validation import errors, reachable_genotypes, validate_concepts, validate_file, validate_pack

ROOT = Path(__file__).resolve().parents[2]
CONCEPTS = ROOT / "packs/concepts/bio2e-12-2.concepts.json"
PACK = ROOT / "packs/founders/bio2e-12-2.json"


@pytest.fixture
def concepts():
    return json.loads(CONCEPTS.read_text(encoding="utf-8"))


@pytest.fixture
def pack():
    return json.loads(PACK.read_text(encoding="utf-8"))


def messages(issues):
    return "\n".join(str(i) for i in errors(issues))


def concept(data, concept_id):
    return next(c for c in data["concepts"] if c["id"] == concept_id)


def habitat(data, habitat_id):
    return next(h for h in data["habitats"] if h["id"] == habitat_id)


# --------------------------------------------------------------------------- golden files pass


@pytest.mark.parametrize("path", [CONCEPTS, PACK], ids=["concepts", "founders"])
def test_golden_file_is_valid(path):
    assert not errors(validate_file(path)), messages(validate_file(path))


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


# --------------------------------------------------------------------------- pack mistakes


def test_unsolvable_habitat_is_caught(pack):
    pack["parent_pool"] = [c for c in pack["parent_pool"] if c["genotype"] != "CW/CW"]
    assert "unsolvable" in messages(validate_pack(pack, ROOT))


def test_mislabeled_gene_pattern_is_caught(pack):
    pack["genes"]["coat-shade"]["pattern"] = "complete_dominance"
    assert "not complete_dominance" in messages(validate_pack(pack, ROOT))


def test_habitat_citing_another_concepts_passage_is_caught(pack):
    habitat(pack, "ash-dunes")["passages"].append("fs-id1684660")  # a codominance passage
    assert "is not one of 'incomplete-dominance'" in messages(validate_pack(pack, ROOT))


def test_a_trade_offer_names_a_calculator_concept_that_fits_its_gene(pack):
    offer = pack["trade_offers"][0]
    offer["concept"] = "no-such-concept"
    assert "unknown concept 'no-such-concept'" in messages(validate_pack(pack, ROOT))
    offer["concept"] = "pedigree-analysis"
    assert "has no genetics calculator, so no trade can test it" in messages(validate_pack(pack, ROOT))
    offer["concept"] = "x-linked"  # tail-length follows complete dominance
    assert "does not fit 'x-linked'" in messages(validate_pack(pack, ROOT))
    del offer["concept"]
    assert "schema" in messages(validate_pack(pack, ROOT))  # names neither a concept nor (older packs) a misconception


def test_required_phenotype_must_exist(pack):
    habitat(pack, "tall-grass")["required_phenotype"] = "medium tail"
    assert "not a viable phenotype" in messages(validate_pack(pack, ROOT))


def test_lethal_starting_colony_is_caught(pack):
    pack["starting_colonies"]["student"].append({"gene": "whisker-shape", "genotype": "Cw/Cw"})
    assert "lethal before birth" in messages(validate_pack(pack, ROOT))


def test_concept_neither_used_nor_excused_is_caught(pack):
    pack["habitats"] = [h for h in pack["habitats"] if h["id"] != "old-grove"]
    pack["trade_offers"] = [t for t in pack["trade_offers"] if t["gene"] != "vigor"]
    for hex_ in pack["map"]["hexes"]:
        if hex_["terrain"] == "old-grove":
            hex_["terrain"] = "landing"
    assert "'dominant-lethal' has a genetics calculator but the pack neither uses it" in messages(validate_pack(pack, ROOT))
    pack["concepts_not_used"] = [{"concept": "dominant-lethal", "reason": "testing"}]
    assert not errors(validate_pack(pack, ROOT))


def test_map_hole_is_caught(pack):
    pack["map"]["hexes"] = pack["map"]["hexes"][1:]
    assert "holes" in messages(validate_pack(pack, ROOT))


def test_harbor_must_be_a_harbor_hex(pack):
    pack["map"]["harbors"]["student"] = "0,0"
    assert "not a harbor" in messages(validate_pack(pack, ROOT))


def test_broken_concept_map_fails_the_pack(pack, tmp_path, concepts):
    concept(concepts, "codominance")["passages"].append("fs-id0000000")
    (tmp_path / "packs/concepts").mkdir(parents=True)
    (tmp_path / "content/extracted").mkdir(parents=True)
    (tmp_path / pack["concepts"]).write_text(json.dumps(concepts), encoding="utf-8")
    extract = ROOT / pack["source"]["extract"]
    (tmp_path / pack["source"]["extract"]).write_text(extract.read_text(encoding="utf-8"), encoding="utf-8")
    assert "unknown passage" in messages(validate_pack(pack, tmp_path))


# --------------------------------------------------------------------------- solvability helper


def test_reachability_respects_x_linked_sexes():
    gene = G.TEXTBOOK_EXAMPLES["drosophila_eye_color"]
    reached = reachable_genotypes(gene, [], ["W/w", "W/Y"])
    assert {"w/Y", "w/w"} <= reached  # w/Y first, then w/Y x W/w gives w/w


def test_single_starting_colony_cannot_breed_with_itself():
    gene = G.TEXTBOOK_EXAMPLES["pea_seed_shape"]
    assert "r/r" not in reachable_genotypes(gene, ["R/r"], [])
    assert "r/r" in reachable_genotypes(gene, ["R/r", "R/r"], [])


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
