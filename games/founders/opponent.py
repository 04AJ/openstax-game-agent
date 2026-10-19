"""Scripted opponent: the fallback when the LLM opponent is unavailable.

Each turn it breeds the pair of its colonies most likely to produce a habitat's
required phenotype (if that chance is at least RULES["opponent_min_chance"]),
otherwise recruits a pool animal for a gene it lacks a breeding pair for, otherwise
passes. It reads true genotypes; it plays the house, not the student.
"""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
from itertools import combinations
from typing import TYPE_CHECKING

from core.genetics import GeneticsError, cross

if TYPE_CHECKING:
    from .engine import Game

SIDE = "opponent"


def scripted_turn(game: Game) -> None:
    from .engine import RULES

    own = sorted((c for c in game.colonies.values() if c.owner == SIDE), key=lambda c: int(c.id[1:]))
    best: tuple[Fraction, int, object, object, str, object] | None = None
    for order, (a, b) in enumerate(combinations(own, 2)):
        if a.gene != b.gene:
            continue
        hexes = game.free_hexes(a.gene, SIDE)
        if not hexes:
            continue
        habitat = game.pack.habitat_at(hexes[0])
        try:
            result = cross(game.gene(a), a.genotype, b.genotype)
        except GeneticsError:
            continue  # e.g. two females of an X-linked gene
        chance = result.probability(phenotype=habitat.required_phenotype)
        if best is None or chance > best[0]:
            best = (chance, order, a, b, hexes[0], result)

    if best is not None and best[0] >= RULES["opponent_min_chance"]:
        chance, _, a, b, hex_id, result = best
        child = game._breed(SIDE, a, b, hex_id, result)
        habitat = game.pack.habitat_at(hex_id)
        game._log(
            SIDE,
            "breed",
            {
                "hex": hex_id,
                "habitat": habitat.id,
                "phenotype": game.visible_phenotype(child),
                "settled": child.hex is not None,
                "chance": str(chance),
            },
        )
        return

    tier = game.unlocked_tier()
    counts = Counter(c.gene for c in own)
    for index, entry in enumerate(game.pack.data["parent_pool"]):
        if entry["tier"] <= tier and counts[entry["gene"]] < 2 and game.supplies[SIDE] >= RULES["recruit_cost"]:
            game._recruit(SIDE, index)
            return
    game._log(SIDE, "pass", {})
