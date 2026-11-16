"""Single-gene cross engine: gametes, Punnett squares, and offspring distributions.

Every genotype, phenotype, ratio, and probability the game shows comes from here,
never from the LLM. Probabilities are exact Fractions.

Notation:
    A genotype is two allele names joined by "/", e.g. "R/W" or "IA/i".
    Alleles are listed most dominant first, and genotypes are written in that order.
    For X-linked genes the alleles are the ones on the X; a male is "<allele>/Y", so "Y"
    cannot be an allele name there. Autosomal genes may use "Y" (yellow pea seeds).
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations_with_replacement
from math import gcd, lcm
from typing import Any, Iterable, Mapping, Sequence

SEP = "/"
Y = "Y"
SEXES = ("female", "male")


class GeneticsError(ValueError):
    """An invalid gene definition, genotype, or cross."""


# --------------------------------------------------------------------------- gene


@dataclass(frozen=True)
class Gene:
    """One gene: its alleles, the phenotype of every genotype, and which genotypes die.

    `lethal` lists genotypes that die before birth; they never appear among offspring
    and cannot be parents. A late-acting lethal (Huntington disease) is not listed here,
    because those individuals are born and can reproduce.
    """

    name: str
    pattern: str
    alleles: tuple[str, ...]
    phenotypes: Mapping[str, str]
    x_linked: bool = False
    lethal: frozenset[str] = frozenset()
    notes: str = ""

    def __post_init__(self) -> None:
        alleles = tuple(self.alleles)
        if len(alleles) < 2:
            raise GeneticsError(f"{self.name}: a gene needs at least two alleles")
        if len(set(alleles)) != len(alleles):
            raise GeneticsError(f"{self.name}: duplicate allele names in {alleles}")
        for allele in alleles:
            if not allele or allele != allele.strip() or SEP in allele or (self.x_linked and allele == Y):
                raise GeneticsError(f"{self.name}: invalid allele name {allele!r}")
        object.__setattr__(self, "alleles", alleles)

        phenotypes: dict[str, str] = {}
        for key, phenotype in self.phenotypes.items():
            genotype = self.genotype(key)
            if genotype in phenotypes:
                raise GeneticsError(f"{self.name}: genotype {genotype} is listed twice")
            phenotypes[genotype] = phenotype
        missing = [g for g in self.all_genotypes() if g not in phenotypes]
        if missing:
            raise GeneticsError(f"{self.name}: no phenotype given for {', '.join(missing)}")
        object.__setattr__(self, "phenotypes", {g: phenotypes[g] for g in self.all_genotypes()})

        lethal = frozenset(self.genotype(g) for g in self.lethal)
        object.__setattr__(self, "lethal", lethal)
        if not self.viable_genotypes():
            raise GeneticsError(f"{self.name}: every genotype is lethal")

    def genotype(self, value: str | Sequence[str]) -> str:
        """Validate a genotype and return it in canonical form ("w/W" -> "W/w")."""
        parts = value.split(SEP) if isinstance(value, str) else list(value)
        parts = [p.strip() for p in parts]
        if len(parts) != 2:
            example = SEP.join(self.alleles[:2])
            raise GeneticsError(f"{self.name}: genotype {value!r} must be two alleles, e.g. {example!r}")
        for part in parts:
            if part not in self.alleles and not (self.x_linked and part == Y):
                raise GeneticsError(f"{self.name}: unknown allele {part!r}; alleles are {list(self.alleles)}")
        if self.x_linked and parts == [Y, Y]:
            raise GeneticsError(f"{self.name}: 'Y/Y' is not a genotype")
        order = ({Y: len(self.alleles)} if self.x_linked else {}) | {a: i for i, a in enumerate(self.alleles)}
        return SEP.join(sorted(parts, key=order.__getitem__))

    def all_genotypes(self) -> tuple[str, ...]:
        """Every genotype, in canonical order (females before males for X-linked genes)."""
        genotypes = [SEP.join(pair) for pair in combinations_with_replacement(self.alleles, 2)]
        if self.x_linked:
            genotypes += [f"{a}{SEP}{Y}" for a in self.alleles]
        return tuple(genotypes)

    def viable_genotypes(self) -> tuple[str, ...]:
        return tuple(g for g in self.all_genotypes() if g not in self.lethal)

    def sex(self, genotype: str) -> str | None:
        """"female" or "male" for X-linked genes; None for autosomal ones."""
        if not self.x_linked:
            return None
        return "male" if Y in self.genotype(genotype).split(SEP) else "female"

    def to_spec(self) -> dict[str, Any]:
        """A JSON-ready description; `Gene.from_spec` reverses it."""
        return {
            "name": self.name,
            "pattern": self.pattern,
            "alleles": list(self.alleles),
            "x_linked": self.x_linked,
            "phenotypes": dict(self.phenotypes),
            "lethal": [g for g in self.all_genotypes() if g in self.lethal],
            "notes": self.notes,
        }

    @classmethod
    def from_spec(cls, spec: Mapping[str, Any]) -> Gene:
        try:
            return cls(
                name=spec["name"],
                pattern=spec["pattern"],
                alleles=tuple(spec["alleles"]),
                phenotypes=spec["phenotypes"],
                x_linked=bool(spec.get("x_linked", False)),
                lethal=frozenset(spec.get("lethal", ())),
                notes=spec.get("notes", ""),
            )
        except KeyError as missing:
            raise GeneticsError(f"gene spec is missing {missing}") from None


# --------------------------------------------------------------------------- cross


@dataclass(frozen=True)
class Cell:
    """One box of a Punnett square."""

    genotype: str
    phenotype: str
    sex: str | None
    viable: bool

    def to_dict(self) -> dict[str, Any]:
        return {"genotype": self.genotype, "phenotype": self.phenotype, "sex": self.sex, "viable": self.viable}


@dataclass(frozen=True)
class CrossResult:
    """The outcome of crossing two parents.

    `genotypes` is the distribution among offspring that survive; `lethal_fraction`
    is the share of conceptions that die before birth. The square has parent 1's
    gametes across the top (columns) and parent 2's down the side (rows).
    """

    gene: Gene
    parents: tuple[str, str]
    gametes: tuple[tuple[str, ...], tuple[str, ...]]
    square: tuple[tuple[Cell, ...], ...]
    genotypes: Mapping[str, Fraction]
    lethal_fraction: Fraction

    def phenotypes(self, sex: str | None = None) -> dict[str, Fraction]:
        """Phenotype distribution among survivors, or among survivors of one sex."""
        if sex is not None:
            if not self.gene.x_linked:
                raise GeneticsError(f"{self.gene.name}: offspring sex only matters for X-linked genes")
            if sex not in SEXES:
                raise GeneticsError(f"unknown sex {sex!r}; use one of {SEXES}")
        pool = {g: p for g, p in self.genotypes.items() if sex is None or self.gene.sex(g) == sex}
        total = sum(pool.values(), Fraction(0))
        distribution: dict[str, Fraction] = {}
        for genotype, p in pool.items():
            phenotype = self.gene.phenotypes[genotype]
            distribution[phenotype] = distribution.get(phenotype, Fraction(0)) + p / total
        return distribution

    def probability(
        self, *, genotype: str | None = None, phenotype: str | None = None, sex: str | None = None
    ) -> Fraction:
        """P(a surviving offspring matches every filter given)."""
        wanted = self.gene.genotype(genotype) if genotype is not None else None
        if phenotype is not None and phenotype not in self.gene.phenotypes.values():
            raise GeneticsError(f"{self.gene.name}: unknown phenotype {phenotype!r}")
        if sex is not None and sex not in SEXES:
            raise GeneticsError(f"unknown sex {sex!r}; use one of {SEXES}")
        return sum(
            (
                p
                for g, p in self.genotypes.items()
                if (wanted is None or g == wanted)
                and (phenotype is None or self.gene.phenotypes[g] == phenotype)
                and (sex is None or self.gene.sex(g) == sex)
            ),
            Fraction(0),
        )

    def genotype_ratio(self) -> list[tuple[str, int]]:
        return ratio(self.genotypes)

    def phenotype_ratio(self, sex: str | None = None) -> list[tuple[str, int]]:
        return ratio(self.phenotypes(sex))

    def to_dict(self) -> dict[str, Any]:
        """JSON-ready form, with probabilities as strings like "1/4"."""
        result: dict[str, Any] = {
            "gene": self.gene.name,
            "pattern": self.gene.pattern,
            "parents": list(self.parents),
            "gametes": [list(self.gametes[0]), list(self.gametes[1])],
            "square": [[cell.to_dict() for cell in row] for row in self.square],
            "genotypes": {g: str(p) for g, p in self.genotypes.items()},
            "phenotypes": {ph: str(p) for ph, p in self.phenotypes().items()},
            "genotype_ratio": [list(pair) for pair in self.genotype_ratio()],
            "phenotype_ratio": [list(pair) for pair in self.phenotype_ratio()],
            "lethal_fraction": str(self.lethal_fraction),
        }
        if self.gene.x_linked:
            result["by_sex"] = {
                sex: {
                    "probability": str(self.probability(sex=sex)),
                    "phenotypes": {ph: str(p) for ph, p in self.phenotypes(sex).items()},
                    "phenotype_ratio": [list(pair) for pair in self.phenotype_ratio(sex)],
                }
                for sex in SEXES
            }
        return result


def gametes(gene: Gene, parent: str) -> tuple[str, ...]:
    """The two equally likely gametes a parent makes, one allele (or Y) each."""
    return tuple(gene.genotype(parent).split(SEP))


def cross(gene: Gene, parent1: str, parent2: str) -> CrossResult:
    """Cross two parents and return the Punnett square and offspring distribution."""
    p1, p2 = gene.genotype(parent1), gene.genotype(parent2)
    for parent in (p1, p2):
        if parent in gene.lethal:
            raise GeneticsError(f"{gene.name}: {parent} is lethal, so it cannot be a parent")
    if gene.x_linked and sorted([gene.sex(p1), gene.sex(p2)]) != ["female", "male"]:
        raise GeneticsError(f"{gene.name}: an X-linked cross needs one female and one male parent")

    top, side = gametes(gene, p1), gametes(gene, p2)
    square = tuple(tuple(_cell(gene, a, b) for a in top) for b in side)
    cells = [cell for row in square for cell in row]
    survivors = [cell for cell in cells if cell.viable]
    if not survivors:
        raise GeneticsError(f"{gene.name}: no offspring of {p1} x {p2} survive")

    genotypes = {}
    for genotype in gene.all_genotypes():
        count = sum(cell.genotype == genotype for cell in survivors)
        if count:
            genotypes[genotype] = Fraction(count, len(survivors))
    return CrossResult(
        gene=gene,
        parents=(p1, p2),
        gametes=(top, side),
        square=square,
        genotypes=genotypes,
        lethal_fraction=Fraction(len(cells) - len(survivors), len(cells)),
    )


def _cell(gene: Gene, a: str, b: str) -> Cell:
    genotype = gene.genotype((a, b))
    return Cell(genotype, gene.phenotypes[genotype], gene.sex(genotype), genotype not in gene.lethal)


# --------------------------------------------------------------------------- test cross


def tester(gene: Gene) -> str:
    """The test-cross partner: homozygous for the most recessive allele (a male, if X-linked)."""
    recessive = gene.alleles[-1]
    partner = gene.genotype((recessive, Y) if gene.x_linked else (recessive, recessive))
    if partner in gene.lethal:
        raise GeneticsError(f"{gene.name}: {partner} is lethal, so there is no test-cross partner")
    return partner


def test_cross(gene: Gene, phenotype: str) -> dict[str, CrossResult]:
    """Cross every genotype that could show `phenotype` with the tester.

    For X-linked genes the unknown parent is female, since a male's single X
    allele always shows.
    """
    partner = tester(gene)
    candidates = [
        g
        for g in gene.viable_genotypes()
        if gene.phenotypes[g] == phenotype and gene.sex(g) != "male"
    ]
    if not candidates:
        raise GeneticsError(f"{gene.name}: no viable (female, if X-linked) genotype shows {phenotype!r}")
    return {g: cross(gene, g, partner) for g in candidates}


test_cross.__test__ = False  # not a pytest test, despite the name


def consistent_genotypes(gene: Gene, phenotype: str, observed: Iterable[str]) -> list[str]:
    """Which genotypes of a `phenotype` parent could have produced the observed test-cross offspring."""
    observed = set(observed)
    unknown = observed - set(gene.phenotypes.values())
    if unknown:
        raise GeneticsError(f"{gene.name}: unknown phenotype(s) {sorted(unknown)}")
    return [g for g, result in test_cross(gene, phenotype).items() if observed <= set(result.phenotypes())]


# --------------------------------------------------------------------------- ratios


def ratio(distribution: Mapping[str, Fraction]) -> list[tuple[str, int]]:
    """Smallest whole-number ratio, e.g. {a: 1/4, b: 1/2, c: 1/4} -> [(a, 1), (b, 2), (c, 1)]."""
    if not distribution:
        return []
    scale = lcm(*(p.denominator for p in distribution.values()))
    counts = {k: int(p * scale) for k, p in distribution.items()}
    divisor = gcd(*counts.values())
    return [(k, n // divisor) for k, n in counts.items()]


def format_ratio(pairs: Sequence[tuple[str, int]]) -> str:
    """[(a, 3), (b, 1)] -> "3:1"."""
    return ":".join(str(n) for _, n in pairs)
