"""Grounding for Founders: the check itself lives in core/grounding.py (shared by every engine).

`allowed_passages` is Founders-specific: which passages an explanation about a habitat may cite.
"""

from __future__ import annotations

from typing import Iterable

from core.grounding import FRACTION, PERCENT, RATIO, SCHEMA, ExplanationRequest, check

from .pack import FoundersPack, Habitat

__all__ = ["FRACTION", "PERCENT", "RATIO", "SCHEMA", "ExplanationRequest", "allowed_passages", "check"]


def allowed_passages(
    pack: FoundersPack, habitat: Habitat, concepts: Iterable[str] = (), misconceptions: Iterable[str] = ()
) -> frozenset[str]:
    """The habitat's passages and its concept's passages, plus those of any extra concepts and misconceptions."""
    ids = set(habitat.passages)
    for concept_id in (habitat.concept, *concepts):
        ids.update(pack.concepts[concept_id]["passages"])
    for misconception_id in misconceptions:
        if misconception_id in pack.misconceptions:
            ids.update(pack.misconceptions[misconception_id]["passages"])
    return frozenset(ids)
