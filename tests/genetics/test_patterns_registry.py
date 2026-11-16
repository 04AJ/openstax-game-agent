"""Pattern checks, gene specs, and the adapter registry."""

import json

import pytest

import core.genetics as G
from core.genetics import patterns

EX = G.TEXTBOOK_EXAMPLES


@pytest.mark.parametrize("name", sorted(EX))
def test_textbook_examples_pass_their_pattern_check(name):
    G.check_pattern(EX[name])


@pytest.mark.parametrize("name", sorted(EX))
def test_spec_round_trips_through_json(name):
    gene = EX[name]
    spec = json.loads(json.dumps(gene.to_spec()))
    assert G.load_gene(spec) == gene


def test_every_pattern_has_an_adapter_and_example():
    covered = {p for a in G.ADAPTERS.values() for p in a.patterns}
    assert covered == set(G.PATTERNS)
    for adapter in G.ADAPTERS.values():
        assert G.example_gene(adapter.name).pattern in adapter.patterns


def test_mislabeled_pattern_is_rejected():
    spec = EX["snapdragon_flower_color"].to_spec()
    spec["pattern"] = "complete_dominance"  # pink heterozygote is not complete dominance
    with pytest.raises(G.GeneticsError, match="not complete_dominance"):
        G.load_gene(spec)


@pytest.mark.parametrize(
    "build",
    [
        lambda: patterns.complete_dominance("g", "A", "a", "same", "same"),
        lambda: patterns.incomplete_dominance("g", "A", "a", "red", "red", "white"),
        lambda: patterns.multiple_alleles("g", ["A", "a"], {"A": "x", "a": "y"}),
    ],
)
def test_constructors_reject_genes_that_do_not_fit_the_pattern(build):
    with pytest.raises(G.GeneticsError):
        build()


def test_gene_must_define_every_genotype():
    with pytest.raises(G.GeneticsError, match="no phenotype"):
        G.Gene("g", "complete_dominance", ("A", "a"), {"A/A": "x", "A/a": "x"})


def test_spec_missing_field_is_reported():
    with pytest.raises(G.GeneticsError, match="missing"):
        G.load_gene({"name": "g", "pattern": "codominance"})


def test_run_cross_adapter():
    out = G.run("incomplete_dominance", EX["snapdragon_flower_color"].to_spec(), parent1="CR/CW", parent2="CR/CW")
    assert out["adapter"] == "incomplete_dominance"
    assert out["phenotype_ratio"] == [["red", 1], ["pink", 2], ["white", 1]]


def test_run_test_cross_adapter():
    out = G.run("test_cross", EX["pea_seed_shape"], phenotype="round")
    assert out["tester"] == "r/r"
    assert set(out["candidates"]) == {"R/R", "R/r"}


def test_run_rejects_wrong_pattern_and_missing_params():
    with pytest.raises(G.GeneticsError, match="does not handle"):
        G.run("monohybrid_cross", EX["snapdragon_flower_color"], parent1="CR/CW", parent2="CR/CW")
    with pytest.raises(G.GeneticsError, match="needs parent1"):
        G.run("codominance", EX["mn_blood_group"], parent1="LM/LN")
    with pytest.raises(G.GeneticsError, match="unknown adapter"):
        G.run("epistasis", EX["pea_seed_shape"])


def test_list_adapters_is_json_ready():
    adapters = G.list_adapters()
    assert json.loads(json.dumps(adapters)) == adapters
    assert {a["name"] for a in adapters} == set(G.ADAPTERS)
