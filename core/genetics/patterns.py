"""Constructors and structural checks for each §12.2 inheritance pattern.

A `Gene` carries a `pattern` label; `check_pattern` confirms the gene really behaves
that way (for example, that an "incomplete_dominance" heterozygote looks different
from both homozygotes), so a pack cannot mislabel a habitat.

`TEXTBOOK_EXAMPLES` are the examples Biology 2e §12.2 itself uses, with the textbook's
allele symbols (superscripts dropped: C^R -> CR, I^A -> IA, X^W -> W).
"""

from __future__ import annotations

from typing import Callable, Mapping, Sequence

from .mendel import SEP, Gene, GeneticsError

PATTERNS = (
    "complete_dominance",
    "incomplete_dominance",
    "codominance",
    "multiple_alleles",
    "x_linked",
    "recessive_lethal",
    "dominant_lethal",
)


def _g(a: str, b: str) -> str:
    return f"{a}{SEP}{b}"


# --------------------------------------------------------------------------- constructors


def complete_dominance(
    name: str, dominant: str, recessive: str, dominant_phenotype: str, recessive_phenotype: str
) -> Gene:
    return _checked(
        Gene(
            name=name,
            pattern="complete_dominance",
            alleles=(dominant, recessive),
            phenotypes={
                _g(dominant, dominant): dominant_phenotype,
                _g(dominant, recessive): dominant_phenotype,
                _g(recessive, recessive): recessive_phenotype,
            },
        )
    )


def incomplete_dominance(
    name: str, a: str, b: str, a_phenotype: str, heterozygote_phenotype: str, b_phenotype: str
) -> Gene:
    """The heterozygote is intermediate between the homozygotes (red x white -> pink)."""
    return _two_allele_blend("incomplete_dominance", name, a, b, a_phenotype, heterozygote_phenotype, b_phenotype)


def codominance(
    name: str, a: str, b: str, a_phenotype: str, heterozygote_phenotype: str, b_phenotype: str
) -> Gene:
    """The heterozygote expresses both alleles fully (M and N antigens -> MN)."""
    return _two_allele_blend("codominance", name, a, b, a_phenotype, heterozygote_phenotype, b_phenotype)


def multiple_alleles(
    name: str,
    alleles: Sequence[str],
    homozygote_phenotypes: Mapping[str, str],
    heterozygote_phenotypes: Mapping[str, str] | None = None,
) -> Gene:
    """Three or more alleles, listed most dominant first.

    By default a heterozygote shows the phenotype of its more dominant allele;
    `heterozygote_phenotypes` overrides codominant or incompletely dominant pairs
    (e.g. {"IA/IB": "AB"}).
    """
    phenotypes: dict[str, str] = {}
    for i, a in enumerate(alleles):
        for b in alleles[i:]:
            phenotypes[_g(a, b)] = homozygote_phenotypes[a]
    gene = Gene(name, "multiple_alleles", tuple(alleles), phenotypes)
    overrides = {gene.genotype(g): ph for g, ph in (heterozygote_phenotypes or {}).items()}
    return _checked(Gene(name, "multiple_alleles", tuple(alleles), {**gene.phenotypes, **overrides}))


def x_linked(
    name: str, dominant: str, recessive: str, dominant_phenotype: str, recessive_phenotype: str
) -> Gene:
    """A gene on the X chromosome with a dominant and a recessive allele; males are hemizygous."""
    return _checked(
        Gene(
            name=name,
            pattern="x_linked",
            alleles=(dominant, recessive),
            x_linked=True,
            phenotypes={
                _g(dominant, dominant): dominant_phenotype,
                _g(dominant, recessive): dominant_phenotype,
                _g(recessive, recessive): recessive_phenotype,
                _g(dominant, "Y"): dominant_phenotype,
                _g(recessive, "Y"): recessive_phenotype,
            },
        )
    )


def recessive_lethal(
    name: str,
    wild_type: str,
    lethal_allele: str,
    wild_phenotype: str,
    heterozygote_phenotype: str | None = None,
    lethal_phenotype: str = "dies before birth",
) -> Gene:
    """Two copies of `lethal_allele` kill before birth.

    If the heterozygote has its own visible phenotype (Drosophila Curly wings), the
    lethal allele is dominant for that trait, so it is listed first.
    """
    alleles = (lethal_allele, wild_type) if heterozygote_phenotype else (wild_type, lethal_allele)
    return _checked(
        Gene(
            name=name,
            pattern="recessive_lethal",
            alleles=alleles,
            phenotypes={
                _g(wild_type, wild_type): wild_phenotype,
                _g(wild_type, lethal_allele): heterozygote_phenotype or wild_phenotype,
                _g(lethal_allele, lethal_allele): lethal_phenotype,
            },
            lethal=frozenset({_g(lethal_allele, lethal_allele)}),
        )
    )


def dominant_lethal(
    name: str,
    lethal_allele: str,
    normal: str,
    affected_phenotype: str,
    normal_phenotype: str,
    late_onset: bool = True,
) -> Gene:
    """One copy of `lethal_allele` is lethal.

    With `late_onset` (Huntington disease) carriers are born and can reproduce, so
    the allele is passed on. Otherwise every carrier dies before birth and the allele
    cannot be inherited at all.
    """
    carriers = {_g(lethal_allele, lethal_allele), _g(lethal_allele, normal)}
    return _checked(
        Gene(
            name=name,
            pattern="dominant_lethal",
            alleles=(lethal_allele, normal),
            phenotypes={
                _g(lethal_allele, lethal_allele): affected_phenotype,
                _g(lethal_allele, normal): affected_phenotype,
                _g(normal, normal): normal_phenotype,
            },
            lethal=frozenset() if late_onset else frozenset(carriers),
            notes="lethal after reproductive age" if late_onset else "lethal before birth",
        )
    )


def _two_allele_blend(
    pattern: str, name: str, a: str, b: str, a_phenotype: str, heterozygote_phenotype: str, b_phenotype: str
) -> Gene:
    return _checked(
        Gene(
            name=name,
            pattern=pattern,
            alleles=(a, b),
            phenotypes={_g(a, a): a_phenotype, _g(a, b): heterozygote_phenotype, _g(b, b): b_phenotype},
        )
    )


def _checked(gene: Gene) -> Gene:
    check_pattern(gene)
    return gene


# --------------------------------------------------------------------------- checks


def check_pattern(gene: Gene) -> None:
    """Raise GeneticsError unless `gene` structurally matches its `pattern` label."""
    checker = _CHECKS.get(gene.pattern)
    if checker is None:
        raise GeneticsError(f"{gene.name}: unknown pattern {gene.pattern!r}; patterns are {list(PATTERNS)}")
    problem = checker(gene)
    if problem:
        raise GeneticsError(f"{gene.name}: not {gene.pattern}: {problem}")


def _two_alleles(gene: Gene) -> tuple[str, str, str]:
    """Phenotypes of (first homozygote, heterozygote, second homozygote) for a two-allele gene."""
    a, b = gene.alleles
    ph = gene.phenotypes
    return ph[_g(a, a)], ph[_g(a, b)], ph[_g(b, b)]


def _autosomal_two_alleles(gene: Gene) -> str | None:
    if gene.x_linked:
        return "gene is X-linked"
    if len(gene.alleles) != 2:
        return f"expected 2 alleles, got {len(gene.alleles)}"
    return None


def _check_complete_dominance(gene: Gene) -> str | None:
    problem = _autosomal_two_alleles(gene)
    if problem:
        return problem
    if gene.lethal:
        return "has lethal genotypes"
    aa, ab, bb = _two_alleles(gene)
    if not (ab == aa != bb):
        return "heterozygote must look like the dominant homozygote, and the recessive homozygote must differ"
    return None


def _check_blend(gene: Gene) -> str | None:
    problem = _autosomal_two_alleles(gene)
    if problem:
        return problem
    if gene.lethal:
        return "has lethal genotypes"
    aa, ab, bb = _two_alleles(gene)
    if len({aa, ab, bb}) != 3:
        return "the two homozygotes and the heterozygote must have three different phenotypes"
    return None


def _check_multiple_alleles(gene: Gene) -> str | None:
    if gene.x_linked:
        return "gene is X-linked"
    if len(gene.alleles) < 3:
        return f"expected 3 or more alleles, got {len(gene.alleles)}"
    if gene.lethal:
        return "has lethal genotypes"
    return None


def _check_x_linked(gene: Gene) -> str | None:
    if not gene.x_linked:
        return "gene is not X-linked"
    if gene.lethal:
        return "has lethal genotypes"
    return None


def _check_recessive_lethal(gene: Gene) -> str | None:
    problem = _autosomal_two_alleles(gene)
    if problem:
        return problem
    homozygotes = {_g(a, a) for a in gene.alleles}
    if len(gene.lethal) != 1 or not gene.lethal <= homozygotes:
        return "exactly one homozygote, and nothing else, must be lethal"
    return None


def _check_dominant_lethal(gene: Gene) -> str | None:
    problem = _autosomal_two_alleles(gene)
    if problem:
        return problem
    aa, ab, bb = _two_alleles(gene)
    if not (ab == aa != bb):
        return "the heterozygote must be affected like the homozygote, and the normal homozygote must differ"
    a, b = gene.alleles
    if gene.lethal not in (frozenset(), frozenset({_g(a, a), _g(a, b)})):
        return "either no genotype is lethal before birth (late onset) or every carrier is"
    return None


_CHECKS: dict[str, Callable[[Gene], str | None]] = {
    "complete_dominance": _check_complete_dominance,
    "incomplete_dominance": _check_blend,
    "codominance": _check_blend,
    "multiple_alleles": _check_multiple_alleles,
    "x_linked": _check_x_linked,
    "recessive_lethal": _check_recessive_lethal,
    "dominant_lethal": _check_dominant_lethal,
}


# --------------------------------------------------------------------------- textbook examples


TEXTBOOK_EXAMPLES: dict[str, Gene] = {
    # Monohybrid cross: yellow (Y) is dominant to green (y).
    "pea_seed_color": complete_dominance("pea seed color", "Y", "y", "yellow", "green"),
    # Test cross exercise: round (R) is dominant to wrinkled (r).
    "pea_seed_shape": complete_dominance("pea seed shape", "R", "r", "round", "wrinkled"),
    # Review question: black x white chickens give black-with-white-speckled offspring.
    "chicken_feather_color": codominance(
        "chicken feather color", "FB", "FW", "black", "black with white speckles", "white"
    ),
    # Incomplete dominance: C^R C^R red, C^R C^W pink, C^W C^W white.
    "snapdragon_flower_color": incomplete_dominance(
        "snapdragon flower color", "CR", "CW", "red", "pink", "white"
    ),
    # Codominance: MN blood groups, L^M L^N expresses both antigens.
    "mn_blood_group": codominance("MN blood group", "LM", "LN", "M", "MN", "N"),
    # Multiple alleles with codominance: I^A and I^B codominant, both dominant to i.
    "abo_blood_type": multiple_alleles(
        "ABO blood type",
        ["IA", "IB", "i"],
        {"IA": "A", "IB": "B", "i": "O"},
        {"IA/IB": "AB"},
    ),
    # Multiple alleles with a dominance hierarchy: wild type > chinchilla > Himalayan > albino.
    # The textbook says chinchilla is incompletely dominant over Himalayan and albino;
    # the intermediate is the light chinchilla coat.
    "rabbit_coat_color": multiple_alleles(
        "rabbit coat color",
        ["C+", "cch", "ch", "c"],
        {"C+": "brown", "cch": "chinchilla", "ch": "Himalayan", "c": "albino"},
        {"cch/ch": "light chinchilla", "cch/c": "light chinchilla"},
    ),
    # X-linked: Drosophila red eyes (X^W) dominant to white (X^w).
    "drosophila_eye_color": x_linked("Drosophila eye color", "W", "w", "red eyes", "white eyes"),
    # Recessive lethal: the textbook's hypothetical essential gene (wild type A, nonfunctional a).
    "essential_gene": recessive_lethal("hypothetical essential gene", "A", "a", "normal"),
    # Recessive lethal with a visible heterozygote: Curly wings.
    "drosophila_curly_wings": recessive_lethal(
        "Drosophila wing shape", "+", "Cy", "straight wings", heterozygote_phenotype="curly wings"
    ),
    # Dominant lethal that acts after reproductive age.
    "huntington_disease": dominant_lethal(
        "Huntington disease", "H", "h", "Huntington disease (late onset)", "unaffected"
    ),
}
