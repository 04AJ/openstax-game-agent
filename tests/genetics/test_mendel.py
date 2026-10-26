"""Cross-engine mechanics: notation, Punnett squares, probabilities, and errors."""

from fractions import Fraction as F

import pytest

import core.genetics as G

EX = G.TEXTBOOK_EXAMPLES
ALL_CROSSES = [
    (name, p1, p2)
    for name, gene in EX.items()
    for p1 in gene.viable_genotypes()
    for p2 in gene.viable_genotypes()
    if not gene.x_linked or sorted([gene.sex(p1), gene.sex(p2)]) == ["female", "male"]
]


@pytest.mark.parametrize(("name", "p1", "p2"), ALL_CROSSES)
def test_every_cross_is_a_probability_distribution(name, p1, p2):
    result = G.cross(EX[name], p1, p2)
    assert sum(result.genotypes.values()) == 1
    assert sum(result.phenotypes().values()) == 1
    assert all(p > 0 for p in result.genotypes.values())
    assert not set(result.genotypes) & EX[name].lethal


@pytest.mark.parametrize(("name", "p1", "p2"), ALL_CROSSES)
def test_parent_order_does_not_change_offspring(name, p1, p2):
    assert G.cross(EX[name], p1, p2).genotypes == G.cross(EX[name], p2, p1).genotypes


def test_genotype_notation_is_canonical():
    gene = EX["abo_blood_type"]
    assert gene.genotype("i/IA") == "IA/i"
    assert gene.genotype(("IB", "IA")) == "IA/IB"
    assert gene.genotype(" i / IB ") == "IB/i"
    assert EX["drosophila_eye_color"].genotype("Y/w") == "w/Y"


@pytest.mark.parametrize(
    ("name", "bad"),
    [
        ("pea_seed_shape", "Rr"),  # no separator
        ("pea_seed_shape", "R/r/r"),
        ("pea_seed_shape", "R/x"),  # unknown allele
        ("pea_seed_shape", "R/Y"),  # Y on an autosomal gene
        ("drosophila_eye_color", "Y/Y"),
    ],
)
def test_bad_genotypes_are_rejected(name, bad):
    with pytest.raises(G.GeneticsError):
        EX[name].genotype(bad)


def test_punnett_square_layout():
    result = G.cross(EX["drosophila_eye_color"], "W/w", "W/Y")
    assert result.gametes == (("W", "w"), ("W", "Y"))
    grid = [[cell.genotype for cell in row] for row in result.square]
    assert grid == [["W/W", "W/w"], ["W/Y", "w/Y"]]
    assert [[cell.sex for cell in row] for row in result.square] == [["female", "female"], ["male", "male"]]


def test_square_is_2x2_even_for_homozygous_parents():
    result = G.cross(EX["pea_seed_shape"], "R/R", "r/r")
    assert len(result.square) == 2 and all(len(row) == 2 for row in result.square)


def test_probability_filters_combine():
    result = G.cross(EX["drosophila_eye_color"], "W/w", "W/Y")
    assert result.probability(sex="female") == F(1, 2)
    assert result.probability(genotype="W/w") == F(1, 4)
    assert result.probability(phenotype="red eyes") == F(3, 4)
    assert result.probability(phenotype="red eyes", sex="female") == F(1, 2)


def test_lethal_parent_is_rejected():
    with pytest.raises(G.GeneticsError, match="lethal"):
        G.cross(EX["drosophila_curly_wings"], "Cy/Cy", "+/+")


def test_x_linked_cross_needs_one_of_each_sex():
    gene = EX["drosophila_eye_color"]
    with pytest.raises(G.GeneticsError, match="one female and one male"):
        G.cross(gene, "W/w", "w/w")
    with pytest.raises(G.GeneticsError, match="one female and one male"):
        G.cross(gene, "W/Y", "w/Y")


def test_sex_filter_rejected_for_autosomal_genes():
    with pytest.raises(G.GeneticsError):
        G.cross(EX["pea_seed_shape"], "R/r", "R/r").phenotypes("male")


def test_unknown_phenotype_is_rejected():
    result = G.cross(EX["pea_seed_shape"], "R/r", "R/r")
    with pytest.raises(G.GeneticsError):
        result.probability(phenotype="purple")
    with pytest.raises(G.GeneticsError):
        G.consistent_genotypes(EX["pea_seed_shape"], "round", ["purple"])


def test_x_linked_test_cross_uses_a_recessive_male():
    gene = EX["drosophila_eye_color"]
    assert G.tester(gene) == "w/Y"
    outcomes = G.test_cross(gene, "red eyes")
    assert set(outcomes) == {"W/W", "W/w"}  # only females are unknown
    assert outcomes["W/W"].phenotypes() == {"red eyes": F(1)}


def test_no_test_cross_partner_when_tester_is_lethal():
    gene = G.patterns.recessive_lethal("essential gene", "A", "a", "normal")
    with pytest.raises(G.GeneticsError, match="lethal"):
        G.tester(gene)


def test_ratio_reduces_to_smallest_integers():
    assert G.ratio({"a": F(2, 8), "b": F(6, 8)}) == [("a", 1), ("b", 3)]
    assert G.ratio({"a": F(1)}) == [("a", 1)]
    assert G.ratio({}) == []
    assert G.format_ratio([("a", 1), ("b", 2), ("c", 1)]) == "1:2:1"


def test_to_dict_is_json_ready():
    import json

    data = G.cross(EX["drosophila_eye_color"], "W/w", "W/Y").to_dict()
    assert json.loads(json.dumps(data)) == data
    assert data["genotypes"] == {"W/W": "1/4", "W/w": "1/4", "W/Y": "1/4", "w/Y": "1/4"}
    assert data["by_sex"]["male"]["phenotype_ratio"] == [["red eyes", 1], ["white eyes", 1]]
    assert data["by_sex"]["female"]["phenotypes"] == {"red eyes": "1"}
