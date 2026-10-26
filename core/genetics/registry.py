"""Named adapters: the computable concepts a concept map can point to.

A concept in `packs/concepts/*.concepts.json` names an adapter here. If no adapter
exists for a concept, no game can use it, because nothing could check the answers.
`run` returns JSON-ready results; validation and the game server both call it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

from .mendel import Gene, GeneticsError, cross, test_cross, tester
from .patterns import TEXTBOOK_EXAMPLES, check_pattern


@dataclass(frozen=True)
class Adapter:
    name: str
    patterns: tuple[str, ...]  # gene patterns this adapter accepts
    operation: str  # "cross" (two parents) or "test_cross" (one phenotype)
    description: str
    example: str  # key in TEXTBOOK_EXAMPLES
    section: str = "12.2"


ADAPTERS: dict[str, Adapter] = {
    a.name: a
    for a in (
        Adapter(
            "monohybrid_cross",
            ("complete_dominance",),
            "cross",
            "Monohybrid cross with one dominant and one recessive allele (Punnett square; Aa x Aa gives 3:1).",
            "pea_seed_shape",
        ),
        Adapter(
            "test_cross",
            ("complete_dominance", "multiple_alleles", "x_linked"),
            "test_cross",
            "Cross a dominant-phenotype individual with a homozygous recessive tester to reveal its genotype.",
            "pea_seed_shape",
        ),
        Adapter(
            "incomplete_dominance",
            ("incomplete_dominance",),
            "cross",
            "Heterozygote is intermediate between the homozygotes (red x white snapdragons give pink; 1:2:1).",
            "snapdragon_flower_color",
        ),
        Adapter(
            "codominance",
            ("codominance",),
            "cross",
            "Heterozygote expresses both alleles fully (MN blood groups; 1:2:1).",
            "mn_blood_group",
        ),
        Adapter(
            "multiple_alleles",
            ("multiple_alleles",),
            "cross",
            "Three or more alleles in the population with a dominance hierarchy or codominant pairs (ABO, rabbit coat).",
            "abo_blood_type",
        ),
        Adapter(
            "x_linked",
            ("x_linked",),
            "cross",
            "Gene on the X chromosome; males are hemizygous, so outcomes depend on offspring sex.",
            "drosophila_eye_color",
        ),
        Adapter(
            "recessive_lethal",
            ("recessive_lethal",),
            "cross",
            "Homozygous recessive dies before birth; heterozygote crosses give 1:2 (2:1) among survivors.",
            "drosophila_curly_wings",
        ),
        Adapter(
            "dominant_lethal",
            ("dominant_lethal",),
            "cross",
            "One copy is lethal; it is passed on only if it acts after reproductive age (Huntington disease).",
            "huntington_disease",
        ),
    )
}


def get_adapter(name: str) -> Adapter:
    try:
        return ADAPTERS[name]
    except KeyError:
        raise GeneticsError(f"unknown adapter {name!r}; adapters are {sorted(ADAPTERS)}") from None


def list_adapters() -> list[dict[str, Any]]:
    """JSON-ready description of every adapter, for the concept-mapper skill."""
    return [asdict(a) | {"patterns": list(a.patterns)} for a in ADAPTERS.values()]


def load_gene(spec: Mapping[str, Any] | Gene) -> Gene:
    """Build a gene from a pack's JSON spec and check it matches its pattern label."""
    gene = spec if isinstance(spec, Gene) else Gene.from_spec(spec)
    check_pattern(gene)
    return gene


def example_gene(adapter_name: str) -> Gene:
    """The textbook gene that illustrates an adapter."""
    return TEXTBOOK_EXAMPLES[get_adapter(adapter_name).example]


def run(
    adapter_name: str,
    gene: Mapping[str, Any] | Gene,
    *,
    parent1: str | None = None,
    parent2: str | None = None,
    phenotype: str | None = None,
) -> dict[str, Any]:
    """Run an adapter and return a JSON-ready answer.

    A "cross" adapter takes `parent1` and `parent2`. The "test_cross" adapter takes the
    unknown parent's `phenotype` and returns the outcome for each genotype it could have.
    """
    adapter = get_adapter(adapter_name)
    gene = load_gene(gene)
    if gene.pattern not in adapter.patterns:
        raise GeneticsError(
            f"adapter {adapter.name!r} does not handle {gene.pattern!r} genes; it handles {list(adapter.patterns)}"
        )

    if adapter.operation == "cross":
        if parent1 is None or parent2 is None:
            raise GeneticsError(f"adapter {adapter.name!r} needs parent1 and parent2")
        result = cross(gene, parent1, parent2).to_dict()
    else:
        if phenotype is None:
            raise GeneticsError(f"adapter {adapter.name!r} needs the unknown parent's phenotype")
        result = {
            "gene": gene.name,
            "pattern": gene.pattern,
            "phenotype": phenotype,
            "tester": tester(gene),
            "candidates": {g: r.to_dict() for g, r in test_cross(gene, phenotype).items()},
        }
    return {"adapter": adapter.name, **result}
