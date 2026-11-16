"""Two-gene crosses: independent assortment, and genes that interact (epistasis).

Biology 2e §12.3. Two genes on different chromosomes sort independently, so a dihybrid cross
of RrYy x RrYy gives round yellow 9/16, round green 3/16, wrinkled yellow 3/16 and wrinkled
green 1/16 (fs-id1419827): 9:3:3:1. When one gene masks the other, the same sixteen offspring
fall into fewer phenotypes: 9 agouti : 3 solid color : 4 albino in mice (fs-id883702),
12 white : 3 yellow : 1 green in summer squash (fs-id1780846), and 15 triangular : 1 ovoid in
shepherd's purse (fs-id1478682).

Inputs (everything spelled out; nothing is looked up):
    parent1     genotype such as "RrYy": two letters per gene, the uppercase allele dominant
    parent2     genotype, the same genes in the same order
    phenotypes  the phenotype of each dominance class, keyed by gene in parent order:
                "R_Y_", "R_yy", "rrY_", "rryy" ("R_" = at least one dominant allele).
                Classes that look alike (an epistatic gene masking the other) share a phenotype.

Output (probabilities are exact fractions written as strings):
    genotypes        {genotype: probability}
    phenotypes       {phenotype: probability}
    phenotype_ratio  [[phenotype, count], ...] in lowest terms, most common first
    gametes          {parent1: [...], parent2: [...]}: each parent's gamete combinations
"""

from collections import Counter
from fractions import Fraction
from functools import reduce
from itertools import product
from math import gcd


def run(inputs):
    first = _genes(inputs["parent1"])
    second = _genes(inputs["parent2"])
    letters = [pair[0].upper() for pair in first]
    if [pair[0].upper() for pair in second] != letters:
        raise ValueError(f"the parents must name the same genes in the same order: {inputs['parent1']!r}, {inputs['parent2']!r}")
    table = inputs["phenotypes"]
    classes = {"".join(c) for c in product(*[(f"{x}_", f"{x.lower()}{x.lower()}") for x in letters])}
    if set(table) != classes:
        raise ValueError(f"phenotypes needs exactly the classes {sorted(classes)}, got {sorted(table)}")

    genotypes = Counter()
    phenotypes = Counter()
    gametes = [_gametes(first), _gametes(second)]
    for a, b in product(*gametes):
        genotype = "".join("".join(sorted(pair, key=lambda allele: (allele.islower(), allele))) for pair in zip(a, b))
        genotypes[genotype] += 1
        phenotypes[table[_dominance_class(genotype)]] += 1

    return {
        "genotypes": _probabilities(genotypes),
        "phenotypes": _probabilities(phenotypes),
        "phenotype_ratio": _ratio(phenotypes),
        "gametes": {"parent1": ["".join(g) for g in gametes[0]], "parent2": ["".join(g) for g in gametes[1]]},
    }


def _genes(genotype):
    if len(genotype) % 2 or not genotype.isalpha():
        raise ValueError(f"{genotype!r} is not two letters per gene")
    pairs = [genotype[i:i + 2] for i in range(0, len(genotype), 2)]
    for pair in pairs:
        if pair[0].upper() != pair[1].upper():
            raise ValueError(f"{pair!r} in {genotype!r} is not two alleles of one gene")
    return pairs


def _gametes(pairs):
    """Every combination of one allele per gene: genes on different chromosomes sort independently."""
    return list(product(*pairs))


def _dominance_class(genotype):
    pairs = [genotype[i:i + 2] for i in range(0, len(genotype), 2)]
    return "".join(f"{p[0].upper()}_" if any(c.isupper() for c in p) else p.lower() for p in pairs)


def _probabilities(counts):
    total = sum(counts.values())
    return {k: str(Fraction(n, total)) for k, n in sorted(counts.items())}


def _ratio(counts):
    divisor = reduce(gcd, counts.values())
    return [[k, n // divisor] for k, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
