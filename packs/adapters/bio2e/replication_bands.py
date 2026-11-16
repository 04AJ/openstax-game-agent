"""Density-gradient bands of DNA after rounds of replication in a new nitrogen isotope.

Biology 2e §14.3 (Meselson and Stahl). E. coli grown in heavy nitrogen is moved to a medium with
the other isotope and the DNA is spun in a density gradient: DNA forms a band by its buoyant
density (fs-id2589720), so each molecule bands by how much of its nitrogen is the new isotope.
The three models of replication (fs-id2682756):
    semi-conservative  each parental strand is a template; every daughter keeps one old strand
                       and gets one new strand.
    conservative       the parental double helix is kept whole; the daughter is entirely new.
    dispersive         both copies have segments of parental and newly made DNA: each daughter
                       strand is half parental material, half new.
Shown in fig-ch14_03_02 and asked about in eip-281.

Inputs:
    model      "semi-conservative", "conservative" or "dispersive"
    grown_in   the isotope the DNA was first grown in, e.g. "15N"
    moved_to   the isotope of the new medium, e.g. "14N"
    rounds     whole number of rounds of replication after the move (0 or more)

Output:
    band_count               how many distinct bands form
    bands                    {grown_in: bool, "intermediate": bool, moved_to: bool, ...}: whether DNA
                             bands at the old-isotope, halfway and new-isotope positions (any
                             other position, as in dispersive replication, is labelled by its
                             percent of the new isotope)
    band_positions           [[band, percent of the new isotope], ...] from heaviest to lightest
    dna_fraction             {band: fraction of the DNA molecules in it} as exact fraction strings
    dna_percent              {band: percent of the DNA molecules in it}
    hybrid_fraction          fraction of the DNA that is hybrid (intermediate), as a fraction string
    percent_<moved_to>_in_dna  percent of all the DNA's nitrogen that is the new isotope
"""

import re
from collections import Counter
from fractions import Fraction

_MODELS = ("semi-conservative", "conservative", "dispersive")


def run(inputs):
    model = str(inputs.get("model", "")).strip().lower()
    if model not in _MODELS:
        raise ValueError(f"model must be one of {list(_MODELS)}, got {inputs.get('model')!r}")
    old, new = _isotope(inputs, "grown_in"), _isotope(inputs, "moved_to")
    if old == new:
        raise ValueError("grown_in and moved_to must be different isotopes")
    rounds = inputs.get("rounds")
    if isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 0:
        raise ValueError(f"rounds must be a whole number of rounds, 0 or more; got {rounds!r}")
    if rounds > 64:
        raise ValueError("rounds must be 64 or fewer")

    # A molecule is (strand, strand), each strand the fraction of its nitrogen that is the new isotope.
    molecules = Counter({(Fraction(0), Fraction(0)): 1})
    for _ in range(rounds):
        molecules = _replicate(molecules, model)

    total = sum(molecules.values())
    by_band = Counter()
    for (a, b), n in molecules.items():
        by_band[(a + b) / 2] += n
    labels = {share: _label(share, old, new) for share in by_band}

    bands = {old: False, "intermediate": False, new: False}
    for share in by_band:
        bands[labels[share]] = True
    order = sorted(by_band)  # least new isotope = heaviest = lowest in the tube
    fractions = {labels[s]: Fraction(by_band[s], total) for s in order}
    new_share = sum(s * n for s, n in by_band.items()) / total

    return {
        "model": model,
        "rounds": rounds,
        "band_count": len(by_band),
        "bands": bands,
        "band_positions": [[labels[s], _number(s * 100)] for s in order],
        "dna_fraction": {k: str(v) for k, v in fractions.items()},
        "dna_percent": {k: _number(v * 100) for k, v in fractions.items()},
        "hybrid_fraction": str(fractions.get("intermediate", Fraction(0))),
        f"percent_{new}_in_dna": _number(new_share * 100),
    }


def _replicate(molecules, model):
    out = Counter()
    for (a, b), n in molecules.items():
        if model == "semi-conservative":
            daughters = [(a, Fraction(1)), (b, Fraction(1))]
        elif model == "conservative":
            daughters = [(a, b), (Fraction(1), Fraction(1))]
        else:  # dispersive: each new strand is half parental material, half newly made
            parent = (a + b) / 2
            strand = (parent + 1) / 2
            daughters = [(strand, strand), (strand, strand)]
        for d in daughters:
            out[tuple(sorted(d))] += n
    return out


def _label(share, old, new):
    if share == 0:
        return old
    if share == 1:
        return new
    if share * 2 == 1:
        return "intermediate"
    return f"{_number(share * 100)}% {new}"


def _isotope(inputs, key):
    value = str(inputs.get(key, "")).strip()
    if not re.fullmatch(r"\d+[A-Z][a-z]?", value):
        raise ValueError(f"{key} must be an isotope such as '15N', got {inputs.get(key)!r}")
    return value


def _number(x):
    x = Fraction(x)
    return x.numerator if x.denominator == 1 else float(x)
