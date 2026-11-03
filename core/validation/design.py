"""Validate a game design (core/schema/game-design.schema.json) against its section's concept map.

Checks, in order:
    schema       the design matches the schema (no misconceptions: the format has no field for them)
    selection    the concept-game-mapper's rule: structural fit and reasoning necessity both 2,
                 no dimension 0, and a total of at least 8 out of 10
    levels       unique ids; prerequisites are earlier levels; each level's concept exists
    answers      a level answered by an adapter names its concept's own calculator (and asks only
                 what that concept's templates or the generated adapter answer); a level answered by
                 facts names facts of its concept. A `needs_adapter` concept is facts-only.
    scope        none of the section's out-of-scope terms appear
    time         the levels' minutes add up to about the design's (a warning)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core import calculators
from core.calculators import CalculatorError
from core.facts import FactBook

from .validate import Issue, _schema_issues, _scope_issues, scope_pattern

SELECT_TOTAL = 8


def validate_design(design: dict[str, Any], concepts: dict[str, Any]) -> list[Issue]:
    issues = _schema_issues(design, "game-design")
    if issues:
        return issues
    err = lambda where, msg: issues.append(Issue("error", where, msg))  # noqa: E731
    warn = lambda where, msg: issues.append(Issue("warning", where, msg))  # noqa: E731

    scores = design["scores"]
    if scores["structural_fit"] < 2 or scores["reasoning_necessity"] < 2:
        err("scores", "a mechanic is selected only when structural_fit and reasoning_necessity are both 2")
    if 0 in scores.values():
        err("scores", "no dimension may score 0")
    if sum(scores.values()) < SELECT_TOTAL:
        err("scores", f"total {sum(scores.values())}/10 is below the selection threshold of {SELECT_TOTAL}")

    by_id = {c["id"]: c for c in concepts["concepts"]}
    facts = FactBook(concepts)
    seen: list[str] = []
    for i, level in enumerate(design["levels"]):
        where = f"levels[{i}]({level['id']})"
        if level["id"] in seen:
            err(where, f"duplicate level id {level['id']!r}")
        for pre in level.get("prerequisites", []):
            if pre not in seen:
                err(f"{where}.prerequisites", f"{pre!r} is not an earlier level")
        seen.append(level["id"])

        concept = by_id.get(level["concept"])
        if concept is None:
            err(f"{where}.concept", f"no concept {level['concept']!r} in the concept map")
            continue
        answer = level["answer"]
        if "adapter" in answer:
            if concept.get("adapter") != answer["adapter"]:
                waiting = f" (it is facts-only until adapter {concept['needs_adapter']!r} is accepted)" if concept.get("needs_adapter") else ""
                err(f"{where}.answer.adapter", f"concept {concept['id']!r} is not computed by {answer['adapter']!r}{waiting}")
                continue
            allowed = _asks(concept)
            for ask in answer.get("asks", []):
                if allowed is not None and ask not in allowed:
                    err(f"{where}.answer.asks", f"{answer['adapter']!r} doesn't answer {ask!r} for {concept['id']!r}; it answers {sorted(allowed)}")
        else:
            for fact_id in answer["facts"]:
                fact = facts.by_id.get(fact_id)
                if fact is None:
                    err(f"{where}.answer.facts", f"unknown fact {fact_id!r}")
                elif fact["concept"] != concept["id"]:
                    err(f"{where}.answer.facts", f"{fact_id!r} is a fact of {fact['concept']!r}, not of {concept['id']!r}")

    total = sum(level["minutes"] for level in design["levels"])
    if abs(total - design["minutes"]) > 0.25 * design["minutes"]:
        warn("minutes", f"the levels add up to {total:g} minutes, but the design says {design['minutes']:g}")
    issues += _scope_issues(design, scope_pattern(concepts))
    return issues


def _asks(concept: dict[str, Any]) -> set[str] | None:
    """What a calculator concept's levels may ask: its problem templates' asks, and a generated
    adapter's own asks. None when nothing says (no templates and no list)."""
    asks = {t["ask"] for t in concept.get("problem_templates", [])}
    try:
        calculator, op = calculators.operation(concept["adapter"])
    except CalculatorError:
        return asks or None
    described = next((d for d in calculator.describe() if d.get("name") == op.name), {})
    asks |= set(described.get("asks", []))
    return asks or None


def validate_design_file(data: dict[str, Any], root: Path) -> list[Issue]:
    """A design saved as a file: its `concept_map` path names the map to check it against."""
    if not data.get("concept_map"):
        return [Issue("error", "concept_map", "a design file needs concept_map, the path of its section's concept map")]
    path = root / data["concept_map"]
    if not path.is_file():
        return [Issue("error", "concept_map", f"concept map not found: {data['concept_map']}")]
    return validate_design(data, json.loads(path.read_text(encoding="utf-8")))
