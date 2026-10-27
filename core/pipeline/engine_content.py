"""What content an engine plays, and what content part of the book offers.

An engine's content manifest (the `content` key of its manifest.json) says what a pack for it
is made of:

    {"fact_kinds": ["ordering", "definition"],   # textbook fact kinds its packs can use
     "min_facts": 6,                              # how many such facts one pack needs
     "calculators": ["monohybrid_cross", ...]}    # calculator operations it computes answers with

Hand-written engines declare it; engine generation derives it from the example pack
(`pack_content`). An engine without one is judged by what its packs have used.

A section's content comes from its concept map when the library has one (exact fact counts by
kind, and the calculators its concepts use). Otherwise it is estimated from the book index:
a glossary term is a definition the mapper will find, and a learning objective's wording
("describe the stages", "compare", "explain how") suggests the other kinds. The estimate only
ranks engines; a pack is always built from the section's real concept map.
"""

from __future__ import annotations

import math
import re
from typing import Any

from core import calculators
from core.facts import KINDS

from .builders.base import used_concepts, used_facts

# Wording in a section's title or learning objectives that suggests the textbook states facts of a
# kind, and how many such facts one cue is worth. Definitions are counted from glossary terms.
KIND_CUES: dict[str, tuple[str, int]] = {
    "ordering": (r"\b(stages?|phases?|steps?|sequence|order|cycles?|pathways?|process(es)?)\b", 2),
    "sequence": (r"\b(stages?|phases?|steps?|sequence|order)\b", 3),
    "comparison": (r"\b(compar\w*|contrast\w*|distinguish\w*|differen\w*|versus)\b", 3),
    "classification": (r"\b(classif\w*|categor\w*|types?|kinds?|groups?)\b", 3),
    "function": (r"\b(functions?|roles?|purposes?)\b", 3),
    "location": (r"\b(where|locat\w*|structures?)\b", 2),
    "cause_effect": (r"\b(caus\w*|effects?|results?|leads? to|explain how|explain why|mechanisms?)\b", 3),
    "property": (r"\b(describe|characteristics?|properties|features?)\b", 2),
    "example": (r"\b(examples?|identify)\b", 2),
    "quantity": (r"\b(how many|number of|rates?|percent\w*)\b", 1),
}
assert set(KIND_CUES) | {"definition"} == set(KINDS), "every fact kind needs a cue (definitions come from glossary terms)"


def section_weight(count: int) -> float:
    """How much a section needs a calculator its text names `count` times: one passing mention
    counts a little, and the weight stops growing at about ten mentions."""
    return min(1.0, math.log2(1 + count) / math.log2(11)) if count > 0 else 0.0


def estimate_section(entry: dict[str, Any]) -> dict[str, Any]:
    """A book-index entry's likely content: fact kinds -> estimated count, calculator -> weight."""
    text = " ".join([entry.get("title", ""), *entry.get("learning_objectives", [])])
    kinds = {"definition": len(entry.get("terms", []))}
    for kind, (pattern, worth) in KIND_CUES.items():
        hits = len(re.findall(pattern, text, re.IGNORECASE))
        if hits:
            kinds[kind] = hits * worth
    ops = calculators.operations()
    calcs = {a: section_weight(n) for a, n in entry.get("signals", {}).items() if a in ops}
    return {"kinds": {k: n for k, n in kinds.items() if n}, "calculators": calcs, "source": "text"}


def mapped_section(concepts: dict[str, Any]) -> dict[str, Any]:
    """A section's exact content, from its concept map."""
    kinds: dict[str, int] = {}
    for fact in concepts.get("facts", []):
        kinds[fact["kind"]] = kinds.get(fact["kind"], 0) + 1
    calcs = {c["adapter"]: 1.0 for c in concepts["concepts"] if c.get("adapter")}
    return {"kinds": kinds, "calculators": calcs, "source": "concept map"}


def pack_content(pack: dict[str, Any], concepts: dict[str, Any], uses_calculator: bool = True) -> dict[str, Any]:
    """The content manifest a pack demonstrates: the fact kinds it uses, half its distinct facts
    as the minimum a pack needs, and the calculators of the concepts it uses (if the engine
    computes with one)."""
    kind_of = {f["id"]: f["kind"] for f in concepts.get("facts", [])}
    facts = {f for f in used_facts(pack) if f in kind_of}
    adapters = {c["id"]: c.get("adapter") for c in concepts["concepts"]}
    calcs = sorted({a for c in used_concepts(pack) if (a := adapters.get(c))}) if uses_calculator else []
    return {
        "fact_kinds": sorted({kind_of[f] for f in facts}),
        "min_facts": math.ceil(len(facts) / 2),
        "calculators": calcs,
    }


def merge(*contents: dict[str, Any]) -> dict[str, Any]:
    """One content manifest covering everything the given ones play."""
    with_facts = [c for c in contents if c.get("fact_kinds")]
    return {
        "fact_kinds": sorted({k for c in contents for k in c.get("fact_kinds", [])}),
        "min_facts": min((c.get("min_facts", 1) for c in with_facts), default=0),
        "calculators": sorted({a for c in contents for a in c.get("calculators", [])}),
    }


def playable(engine: dict[str, Any], section: dict[str, Any]) -> float:
    """How much of a pack for this engine the section can supply, 0 to 1: the share of the
    section's calculator needs the engine computes, or the engine's fact kinds the section
    states against the facts one pack needs, whichever is higher."""
    calc = 0.0
    needs = section["calculators"]
    if engine.get("calculators") and needs:
        calc = sum(w for a, w in needs.items() if a in engine["calculators"]) / sum(needs.values())
    fact = 0.0
    if engine.get("fact_kinds"):
        available = sum(n for k, n in section["kinds"].items() if k in engine["fact_kinds"])
        fact = min(1.0, available / max(1, engine.get("min_facts", 1)))
    return max(calc, fact)
