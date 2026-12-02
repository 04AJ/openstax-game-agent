"""Moves a simulated student could make in Founders, for the demo class seeder (server/demo_class.py).

Generated engines list their legal moves (student_moves()); Founders takes a free-form
prediction with each breed, so this builds them: every pair of the student's colonies at a gene
with a free habitat hex, each with the prediction a student would make from each pair of genotypes
they can't rule out (the right one among them), and with a Punnett slip (every phenotype equally
likely). Plus recruiting, test crosses, answering a trade, and passing. Which ones are right is
decided by playing them, not here.
"""

from __future__ import annotations

from itertools import combinations, product
from math import lcm
from typing import Any

from core.genetics import GeneticsError, cross

from . import explain


def student_candidates(game: Any) -> list[dict[str, Any]]:
    if game.over:
        return []
    if game.pending_trade:
        return [{"type": "trade", "accept": True}, {"type": "trade", "accept": False}]
    moves: list[dict[str, Any]] = []
    own = [c for c in game.colonies.values() if c.owner == "student"]
    for a, b in combinations(own, 2):
        if a.gene != b.gene:
            continue
        hexes = game.free_hexes(a.gene, "student")
        if not hexes:
            continue
        base = {"type": "breed", "parent1": a.id, "parent2": b.id, "hex": hexes[0]}
        moves += [{**base, "prediction": p} for p in _predictions(game, a, b)]
    moves += [{"type": "test_cross", "colony": c.id} for c in own if not game.known(c)]
    moves += [{"type": "recruit", "pool_index": i} for i in range(len(game.pack.data.get("parent_pool", [])))]
    moves.append({"type": "pass"})
    return moves


def _predictions(game: Any, a: Any, b: Any) -> list[dict[str, Any]]:
    gene = game.gene(a)
    out: list[dict[str, Any]] = []
    for assumed in product(game.candidates(a), game.candidates(b)):
        try:
            dists = explain.distributions(gene, cross(gene, *assumed))
        except GeneticsError:
            continue
        out.append(_prediction(gene, list(assumed), dists))
        even = {sex: {p: 1 for p in d} for sex, d in dists.items()}
        slip = _prediction(gene, list(assumed), even, already_counts=True)
        if slip not in out:
            out.append(slip)
    return out


def _prediction(gene: Any, assumed: list[str], dists: dict[str, Any], already_counts: bool = False) -> dict[str, Any]:
    counts = dists if already_counts else {sex: _counts(d) for sex, d in dists.items()}
    if gene.x_linked:
        return {"assumed": assumed, "by_sex": {sex: counts[sex] for sex in ("female", "male") if sex in counts}}
    return {"assumed": assumed, "phenotype_ratio": counts["all"]}


def _counts(dist: dict[str, Any]) -> dict[str, int]:
    """Exact fractions as whole-number counts, the way the play page submits them."""
    scale = lcm(*(p.denominator for p in dist.values()))
    return {k: int(p * scale) for k, p in dist.items()}
