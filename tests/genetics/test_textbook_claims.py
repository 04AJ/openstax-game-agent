"""Every ratio Biology 2e §12.2 states, recomputed by the adapters.

Each test names the passage ID (content/extracted/bio2e-12-2.json) that makes the claim.
"""

from fractions import Fraction as F

import core.genetics as G

EX = G.TEXTBOOK_EXAMPLES


def phenotype_ratio(result, sex=None):
    return dict(result.phenotype_ratio(sex))


# --------------------------------------------------------------------------- monohybrid


def test_monohybrid_heterozygote_cross_is_3_to_1():
    result = G.cross(EX["pea_seed_shape"], "R/r", "R/r")
    assert result.genotypes == {"R/R": F(1, 4), "R/r": F(1, 2), "r/r": F(1, 4)}
    assert G.format_ratio(result.genotype_ratio()) == "1:2:1"
    assert phenotype_ratio(result) == {"round": 3, "wrinkled": 1}


def test_true_breeding_parents_give_uniform_f1():
    # fs-id2121321: homozygous P1 parents with contrasting traits give a uniform F1.
    result = G.cross(EX["pea_seed_shape"], "R/R", "r/r")
    assert result.genotypes == {"R/r": F(1)}
    assert result.phenotypes() == {"round": F(1)}


# --------------------------------------------------------------------------- test cross


def test_test_cross_homozygote_gives_all_dominant_heterozygote_gives_1_to_1():
    # fs-id1404094 / fs-id1375603: cross with a homozygous recessive to reveal genotype.
    gene = EX["pea_seed_shape"]
    assert G.tester(gene) == "r/r"
    outcomes = G.test_cross(gene, "round")
    assert set(outcomes) == {"R/R", "R/r"}
    assert outcomes["R/R"].phenotypes() == {"round": F(1)}
    assert phenotype_ratio(outcomes["R/r"]) == {"round": 1, "wrinkled": 1}


def test_test_cross_inference():
    # fs-id2306577: three round offspring cannot rule out R/r; one wrinkled offspring proves it.
    gene = EX["pea_seed_shape"]
    assert G.consistent_genotypes(gene, "round", ["round"]) == ["R/R", "R/r"]
    assert G.consistent_genotypes(gene, "round", ["round", "wrinkled"]) == ["R/r"]


# --------------------------------------------------------------------------- incomplete dominance


def test_snapdragon_parents_red_and_white_give_pink():
    # fs-id1871522: C^W C^W x C^R C^R gives pink C^R C^W.
    result = G.cross(EX["snapdragon_flower_color"], "CW/CW", "CR/CR")
    assert result.genotypes == {"CR/CW": F(1)}
    assert result.phenotypes() == {"pink": F(1)}


def test_snapdragon_pink_self_cross_is_1_to_2_to_1():
    # fs-id1871522: 1 C^R C^R : 2 C^R C^W : 1 C^W C^W, and 1:2:1 red:pink:white.
    result = G.cross(EX["snapdragon_flower_color"], "CR/CW", "CR/CW")
    assert result.genotype_ratio() == [("CR/CR", 1), ("CR/CW", 2), ("CW/CW", 1)]
    assert result.phenotype_ratio() == [("red", 1), ("pink", 2), ("white", 1)]


# --------------------------------------------------------------------------- codominance


def test_mn_heterozygote_cross_keeps_1_to_2_to_1():
    # fs-id1684660: three distinct phenotypes, 1:2:1 genotypic ratio still applies.
    result = G.cross(EX["mn_blood_group"], "LM/LN", "LM/LN")
    assert result.genotype_ratio() == [("LM/LM", 1), ("LM/LN", 2), ("LN/LN", 1)]
    assert result.phenotype_ratio() == [("M", 1), ("MN", 2), ("N", 1)]


# --------------------------------------------------------------------------- multiple alleles


def test_abo_a_by_b_heterozygotes_give_a_quarter_ab():
    # fs-id1209293: I^A i x I^B i gives one quarter AB.
    result = G.cross(EX["abo_blood_type"], "IA/i", "IB/i")
    assert result.probability(phenotype="AB") == F(1, 4)
    assert phenotype_ratio(result) == {"A": 1, "AB": 1, "B": 1, "O": 1}


def test_rabbit_wild_type_is_dominant_over_all():
    # fs-id1788534: the wild-type allele is dominant over all the others.
    gene = EX["rabbit_coat_color"]
    for other in ("cch", "ch", "c"):
        assert gene.phenotypes[gene.genotype(("C+", other))] == "brown"
    assert gene.phenotypes["ch/c"] == "Himalayan"  # Himalayan dominant over albino
    assert gene.phenotypes["cch/ch"] == "light chinchilla"  # incompletely dominant


def test_rabbit_cross_hides_albino_until_two_c_alleles_meet():
    result = G.cross(EX["rabbit_coat_color"], "C+/c", "ch/c")
    assert phenotype_ratio(result) == {"brown": 2, "Himalayan": 1, "albino": 1}


# --------------------------------------------------------------------------- X-linked


def test_x_linked_white_eyed_male_by_red_female_gives_all_red_f1():
    # fs-id2026183: P1 white-eyed male x homozygous red female -> all red F1.
    result = G.cross(EX["drosophila_eye_color"], "W/W", "w/Y")
    assert result.phenotypes() == {"red eyes": F(1)}
    assert set(result.genotypes) == {"W/w", "W/Y"}


def test_x_linked_f2_females_all_red_males_half_white():
    # fs-id2026183: X^W X^w x X^W Y -> only red-eyed females, red and white males.
    result = G.cross(EX["drosophila_eye_color"], "W/w", "W/Y")
    assert result.phenotypes("female") == {"red eyes": F(1)}
    assert phenotype_ratio(result, "male") == {"red eyes": 1, "white eyes": 1}
    assert result.probability(phenotype="white eyes", sex="male") == F(1, 4)


def test_x_linked_reciprocal_cross():
    # fs-id2026183: white female x red male -> red heterozygous females, white males.
    gene = EX["drosophila_eye_color"]
    f1 = G.cross(gene, "w/w", "W/Y")
    assert f1.genotypes == {"W/w": F(1, 2), "w/Y": F(1, 2)}
    assert f1.phenotypes("female") == {"red eyes": F(1)}
    assert f1.phenotypes("male") == {"white eyes": F(1)}
    # ...and half of each F2 sex is white-eyed.
    f2 = G.cross(gene, "W/w", "w/Y")
    assert phenotype_ratio(f2, "female") == {"red eyes": 1, "white eyes": 1}
    assert phenotype_ratio(f2, "male") == {"red eyes": 1, "white eyes": 1}


# --------------------------------------------------------------------------- lethal alleles


def test_recessive_lethal_heterozygote_cross_is_2_to_1():
    # fs-id1381737: only wild-type homozygotes and heterozygotes survive, 2:1.
    # fs-id1381227 (review question): answer 1:2:0.
    gene = G.patterns.recessive_lethal("essential gene", "A", "a", "normal")
    result = G.cross(gene, "A/a", "A/a")
    assert result.genotypes == {"A/A": F(1, 3), "A/a": F(2, 3)}
    assert result.lethal_fraction == F(1, 4)
    assert result.phenotypes() == {"normal": F(1)}


def test_curly_heterozygote_is_visible_and_homozygote_lethal():
    # fs-id1381737: Curly affects wing shape in heterozygotes, lethal when homozygous.
    result = G.cross(EX["drosophila_curly_wings"], "Cy/+", "Cy/+")
    assert phenotype_ratio(result) == {"curly wings": 2, "straight wings": 1}
    assert all(not cell.viable for row in result.square for cell in row if cell.genotype == "Cy/Cy")


def test_huntington_is_transmitted_because_it_acts_late():
    # fs-id1442169: dominant lethal persists only if it acts after reproductive age.
    result = G.cross(EX["huntington_disease"], "H/h", "h/h")
    assert result.probability(phenotype="Huntington disease (late onset)") == F(1, 2)
    assert result.lethal_fraction == 0


def test_early_dominant_lethal_cannot_be_inherited():
    # fs-id1442169: an early dominant lethal lasts one generation and is not transmitted.
    gene = G.patterns.dominant_lethal("early lethal", "D", "d", "dies", "normal", late_onset=False)
    assert G.cross(gene, "d/d", "d/d").genotypes == {"d/d": F(1)}
