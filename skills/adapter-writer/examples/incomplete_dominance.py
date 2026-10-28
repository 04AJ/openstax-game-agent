"""Incomplete dominance: one gene, two alleles, and the heterozygote shows an in-between phenotype.

Biology 2e §12.2 (fs-id1871522): crossing red (CR/CR) and white (CW/CW) snapdragons gives
all pink (CR/CW); pink x pink gives 1 red : 2 pink : 1 white.

Inputs:
    gene     a name in EXAMPLES, or an inline gene:
             {"name": ..., "alleles": [first, second], "phenotypes": {"A/A": ..., "A/a": ..., "a/a": ...}}
    parent1  genotype such as "CR/CW", alleles in the gene's order
    parent2  genotype

Output (every probability is an exact fraction written as a string):
    genotypes        {genotype: probability}
    phenotypes       {phenotype: probability}
    genotype_ratio   [[genotype, count], ...] in lowest terms
    phenotype_ratio  [[phenotype, count], ...] in lowest terms
"""

from collections import Counter
from fractions import Fraction
from math import gcd

# Genes the concept map names instead of spelling out (its textbook checks say "gene": "<name>").
EXAMPLES = {
    "snapdragon_flower_color": {
        "name": "snapdragon flower color",
        "alleles": ["CR", "CW"],
        "phenotypes": {"CR/CR": "red", "CR/CW": "pink", "CW/CW": "white"},
    },
}


def run(inputs):
    gene = inputs.get("gene")
    if isinstance(gene, str):
        if gene not in EXAMPLES:
            raise ValueError(f"unknown gene {gene!r}; known: {sorted(EXAMPLES)}")
        gene = EXAMPLES[gene]
    alleles = gene["alleles"]
    if len(alleles) != 2:
        raise ValueError("incomplete dominance needs exactly two alleles")

    parents = [_alleles(inputs[key], alleles) for key in ("parent1", "parent2")]
    counts = Counter(_genotype(a, b, alleles) for a in parents[0] for b in parents[1])
    phenotypes = Counter()
    for genotype, n in counts.items():
        phenotypes[gene["phenotypes"][genotype]] += n
    return {
        "genotypes": _probabilities(counts),
        "phenotypes": _probabilities(phenotypes),
        "genotype_ratio": _ratio(counts),
        "phenotype_ratio": _ratio(phenotypes),
    }


def _alleles(genotype, alleles):
    parts = genotype.split("/")
    if len(parts) != 2 or any(p not in alleles for p in parts):
        raise ValueError(f"{genotype!r} is not a genotype of alleles {alleles}")
    return parts


def _genotype(a, b, alleles):
    first, second = sorted((a, b), key=alleles.index)
    return f"{first}/{second}"


def _probabilities(counts):
    total = sum(counts.values())
    return {k: str(Fraction(n, total)) for k, n in sorted(counts.items())}


def _ratio(counts):
    divisor = 0
    for n in counts.values():
        divisor = gcd(divisor, n)
    return [[k, n // divisor] for k, n in sorted(counts.items())]
