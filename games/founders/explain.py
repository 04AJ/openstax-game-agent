"""Scripted opponent explanations and misprediction diagnosis.

Explanations follow core/schema/explanation.schema.json: every number in the text is
also listed as a claim pointing into the adapter output, and every claim's passage is
cited. This is the fallback when the LLM opponent is unavailable, and the template the
Grounding post-check falls back to.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any

from core.genetics import CrossResult, Gene, format_ratio, ratio

from .pack import FoundersPack, Habitat

QUOTE_CHARS = 220


# --------------------------------------------------------------------------- formatting


def ratio_text(distribution: dict[str, Fraction]) -> str:
    """{"gray": 1/2, "black": 1/4, ...} -> "1 black : 2 gray : 1 white"."""
    return " : ".join(f"{n} {label}" for label, n in ratio(distribution))


def distributions(gene: Gene, result: CrossResult) -> dict[str, dict[str, Fraction]]:
    """The distributions a student predicts: by sex for X-linked genes, overall otherwise."""
    if gene.x_linked:
        return {"female": result.phenotypes("female"), "male": result.phenotypes("male")}
    return {"all": result.phenotypes()}


def distribution_text(dists: dict[str, dict[str, Fraction]]) -> str:
    if set(dists) == {"all"}:
        return ratio_text(dists["all"])
    return "; ".join(f"{sex}s {ratio_text(d)}" for sex, d in dists.items())


def ratio_claims(gene: Gene, result: CrossResult) -> list[dict[str, Any]]:
    """Claims that point into CrossResult.to_dict()."""
    if gene.x_linked:
        return [
            {"field": f"by_sex.{sex}.phenotype_ratio", "value": [list(p) for p in result.phenotype_ratio(sex)]}
            for sex in ("female", "male")
        ]
    return [{"field": "phenotype_ratio", "value": [list(p) for p in result.phenotype_ratio()]}]


def quote(pack: FoundersPack, passage_id: str) -> str:
    text = pack.passages[passage_id]["text"]
    return text if len(text) <= QUOTE_CHARS else text[: QUOTE_CHARS].rsplit(" ", 1)[0] + "..."


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


# --------------------------------------------------------------------------- diagnosis


def diagnose(
    pack: FoundersPack,
    gene: Gene,
    true_parents: tuple[str, str],
    assumed_parents: tuple[str, str],
    predicted: dict[str, dict[str, Fraction]],
    assumed_result: CrossResult,
    male_parent_phenotype: str | None,
) -> list[str]:
    """Misconception ids that explain a wrong prediction, most specific first.

    Two kinds of error: assuming the wrong parent genotypes (inference), and
    misapplying the Punnett square to the assumed genotypes.
    """
    found: list[str] = []
    if assumed_parents != true_parents:
        found.append("same-phenotype-same-genotype")

    expected = distributions(gene, assumed_result)
    if predicted != expected:
        het_cross = all(g.split("/")[0] != g.split("/")[1] for g in assumed_parents)
        pattern = gene.pattern
        if pattern == "complete_dominance" and het_cross:
            dominant, recessive = (gene.phenotypes[f"{a}/{a}"] for a in gene.alleles)
            if predicted.get("all") == {dominant: Fraction(2, 3), recessive: Fraction(1, 3)}:
                found.append("heterozygote-counted-once")
        if pattern == "incomplete_dominance" and het_cross:
            if predicted.get("all") == {gene.phenotypes[assumed_parents[0]]: Fraction(1)}:
                found.append("heterozygote-blends-permanently")
        if pattern == "recessive_lethal" and assumed_result.lethal_fraction:
            if predicted.get("all") == _lethal_ignored(gene, assumed_result):
                found.append("lethal-ignored-in-ratio")
        if pattern == "x_linked" and male_parent_phenotype is not None:
            if predicted["male"] == {male_parent_phenotype: Fraction(1)} != expected["male"]:
                found.append("sons-inherit-x-from-father")
        if pattern == "dominant_lethal":
            affected = gene.phenotypes[f"{gene.alleles[0]}/{gene.alleles[0]}"]
            if expected["all"].get(affected) and not predicted["all"].get(affected):
                found.append("dominant-lethal-cannot-persist")
    return [m for m in _unique(found) if m in pack.misconceptions]


def _lethal_ignored(gene: Gene, result: CrossResult) -> dict[str, Fraction]:
    """The distribution a student gets by counting lethal boxes as if they survived."""
    a, b = gene.alleles
    heterozygote = gene.phenotypes[gene.genotype((a, b))]
    cells = [c for row in result.square for c in row]
    counts: dict[str, Fraction] = {}
    for cell in cells:
        label = cell.phenotype if cell.viable else heterozygote
        counts[label] = counts.get(label, Fraction(0)) + Fraction(1, len(cells))
    return counts


# --------------------------------------------------------------------------- explanations


def explain_breed(
    pack: FoundersPack,
    habitat: Habitat,
    gene: Gene,
    parents: tuple[dict[str, str], dict[str, str]],
    result: CrossResult,
    offspring: dict[str, str],
    evaluation: dict[str, Any],
    settled: bool,
) -> dict[str, Any]:
    """Explain a student's cross. `parents` and `offspring` are {phenotype, genotype} dicts."""
    p1, p2 = parents
    dists = distributions(gene, result)
    required = result.probability(phenotype=habitat.required_phenotype)

    lines = [
        "Your prediction was right." if evaluation["correct"] else "Your prediction was off, so I am contesting this.",
        f"You crossed {p1['phenotype']} ({p1['genotype']}) with {p2['phenotype']} ({p2['genotype']}).",
        f"Gametes: {' or '.join(dict.fromkeys(result.gametes[0]))} from one parent and "
        f"{' or '.join(dict.fromkeys(result.gametes[1]))} from the other, "
        f"so the Punnett square gives {distribution_text(dists)}.",
    ]
    if result.lethal_fraction:
        lines.append(f"{result.lethal_fraction} of the boxes die before birth and are not counted.")
    lines.append(f"Chance of {habitat.required_phenotype} for {habitat.name}: {required}.")
    if settled:
        lines.append(f"Your new colony is {offspring['phenotype']} ({offspring['genotype']}) and settles {habitat.name}.")
    else:
        lines.append(
            f"Your offspring is {offspring['phenotype']} ({offspring['genotype']}), which does not fit {habitat.name}, "
            "so it joins your harbor as a breeding colony."
        )
    if not evaluation["inference_correct"]:
        assumed = " and ".join(evaluation["assumed"])
        lines.append(f"You assumed the parents were {assumed}: the same phenotypes can hide different genotypes.")

    citations = list(habitat.passages)
    for misconception_id in evaluation["misconceptions"]:
        misconception = pack.misconceptions[misconception_id]
        lines.append(misconception["correction"])
        citations += misconception["passages"]
    primary = pack.concepts[habitat.concept]["primary_passage"]
    citations.append(primary)
    lines.append(f'From the textbook: "{quote(pack, primary)}" [{primary}]')

    explanation: dict[str, Any] = {
        "habitat": habitat.id,
        "text": " ".join(lines),
        "citations": _unique(citations),
        "claims": [{"field": "parents", "value": [p1["genotype"], p2["genotype"]]}, *ratio_claims(gene, result)],
    }
    if evaluation["misconceptions"]:
        explanation["misconception"] = evaluation["misconceptions"][0]
    return explanation


def explain_test_cross(
    pack: FoundersPack,
    habitat: Habitat,
    phenotype: str,
    tester_genotype: str,
    observed: list[str],
    consistent: list[str],
) -> dict[str, Any]:
    concept = pack.concepts[pack.data["test_cross"]["concept"]]
    counts = {ph: observed.count(ph) for ph in dict.fromkeys(observed)}
    seen = ", ".join(f"{n} {ph}" for ph, n in counts.items())
    if len(consistent) == 1:
        verdict = f"Only {consistent[0]} can produce that, so the genotype is now known."
    else:
        verdict = (
            f"That fits {' or '.join(consistent)}. All-dominant offspring cannot prove a homozygote, "
            "because a heterozygote gives dominant offspring half the time."
        )
    misconception = "all-dominant-proves-homozygous" if len(consistent) > 1 else None
    primary = concept["primary_passage"]
    citations = [primary] + (pack.misconceptions[misconception]["passages"] if misconception else [])
    explanation: dict[str, Any] = {
        "habitat": habitat.id,
        "text": (
            f"Test cross: your {phenotype} colony x a {tester_genotype} tester gave {seen}. {verdict} "
            f'From the textbook: "{quote(pack, primary)}" [{primary}]'
        ),
        "citations": _unique(citations),
        "claims": [{"field": "tester", "value": tester_genotype}],
    }
    if misconception:
        explanation["misconception"] = misconception
    return explanation


def explain_onset(pack: FoundersPack, habitat: Habitat, genotype: str) -> dict[str, Any]:
    primary = pack.concepts[habitat.concept]["primary_passage"]
    return {
        "habitat": habitat.id,
        "text": (
            f"A {genotype} colony reached the onset age and was lost to late-onset wasting. "
            "The allele was invisible until now, so it could already have been passed on. "
            f'From the textbook: "{quote(pack, primary)}" [{primary}]'
        ),
        "citations": [primary],
        "claims": [],
        "misconception": "dominant-lethal-cannot-persist",
    }


def trade_pitch(phenotype: str, price: int, species: str = "shorehopper") -> str:
    return f"I'll trade you one of my {phenotype} {species}s for {price} supplies. It looks just like yours."
