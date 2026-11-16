"""Scripted opponent explanations.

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
    primary = pack.concepts[habitat.concept]["primary_passage"]
    citations.append(primary)
    lines.append(f'From the textbook: "{quote(pack, primary)}" [{primary}]')

    explanation: dict[str, Any] = {
        "habitat": habitat.id,
        "text": " ".join(lines),
        "citations": _unique(citations),
        "claims": [{"field": "parents", "value": [p1["genotype"], p2["genotype"]]}, *ratio_claims(gene, result)],
    }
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
    primary = concept["primary_passage"]
    citations = [primary]
    explanation: dict[str, Any] = {
        "habitat": habitat.id,
        "text": (
            f"Test cross: your {phenotype} colony x a {tester_genotype} tester gave {seen}. {verdict} "
            f'From the textbook: "{quote(pack, primary)}" [{primary}]'
        ),
        "citations": _unique(citations),
        "claims": [{"field": "tester", "value": tester_genotype}],
    }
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
    }


def trade_pitch(phenotype: str, price: int, species: str = "shorehopper") -> str:
    return f"I'll trade you one of my {phenotype} {species}s for {price} supplies. It looks just like yours."
