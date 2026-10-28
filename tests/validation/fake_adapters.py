"""A tiny adapter provider for testing the validation gate, not for answering students.

It knows one textbook gene (snapdragon flower color, §12.2's incomplete dominance
example) and one adapter, enough to prove the gate catches a wrong textbook claim, a
"wrong" answer that is actually right, an unknown adapter, and an unanswerable template.
Outputs follow the shape the concept map's checks expect: exact fractions as strings,
and ratios as [label, count] pairs reduced to lowest terms.
"""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
from math import gcd
from typing import Any, Mapping

from core.adapters import AdapterError, AdapterInfo

GENES = {
    "snapdragon_flower_color": {
        "alleles": ["CR", "CW"],
        "phenotypes": {"CR/CR": "red", "CR/CW": "pink", "CW/CW": "white"},
    }
}

ADAPTERS = {
    "incomplete_dominance": AdapterInfo(
        "incomplete_dominance",
        "Single-gene cross where the heterozygote shows an intermediate phenotype.",
        ("genotype_ratio", "phenotype_ratio", "phenotype_probability"),
    )
}


class FakeAdapters:
    def list(self) -> Mapping[str, AdapterInfo]:
        return ADAPTERS

    def run(self, name: str, inputs: Mapping[str, Any]) -> dict[str, Any]:
        if name not in ADAPTERS:
            raise AdapterError(f"unknown adapter {name!r}")
        gene = GENES.get(inputs.get("gene"))
        if gene is None:
            raise AdapterError(f"unknown gene {inputs.get('gene')!r}")
        try:
            parents = [inputs["parent1"].split("/"), inputs["parent2"].split("/")]
        except KeyError as e:
            raise AdapterError(f"missing {e.args[0]}") from None
        order = gene["alleles"].index
        genotypes = Counter("/".join(sorted((a, b), key=order)) for a in parents[0] for b in parents[1])
        phenotypes = Counter()
        for genotype, n in genotypes.items():
            phenotypes[gene["phenotypes"][genotype]] += n
        return {
            "adapter": name,
            "genotypes": _fractions(genotypes),
            "phenotypes": _fractions(phenotypes),
            "genotype_ratio": _ratio(genotypes),
            "phenotype_ratio": _ratio(phenotypes),
        }


def _fractions(counts: Counter) -> dict[str, str]:
    total = sum(counts.values())
    return {k: str(Fraction(n, total)) for k, n in counts.items()}


def _ratio(counts: Counter) -> list[list[Any]]:
    divisor = 0
    for n in counts.values():
        divisor = gcd(divisor, n)
    return [[k, n // divisor] for k, n in counts.items()]
