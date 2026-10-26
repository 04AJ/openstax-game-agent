"""Grounding post-check for opponent explanations (see CLAUDE.md, Grounding).

Deterministic, no LLM. Every explanation runs through `check` before the student sees
it, whether the LLM opponent wrote it or it came from the scripted templates. It confirms:

    schema       the explanation matches core/schema/explanation.schema.json
    citations    every cited id exists in the extract and is one this turn may cite
    claims       every claim equals the adapter result for this turn
    text         every ratio, fraction, and percentage in the prose is in the adapter
                 result or in a cited passage
    scope        no out-of-section terms (the pack's concept map out_of_scope terms)

The LLM opponent gets one retry; if the second attempt also fails, the game shows the
request's template instead.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from math import gcd
from typing import Any, Iterable, Iterator

from jsonschema import Draft202012Validator

from core.schema import load_schema
from core.validation import get_path, same_value

from .pack import FoundersPack, Habitat

SCHEMA = Draft202012Validator(load_schema("explanation"))

# "3:1", "1 black : 2 gray : 1 white", "1 L/L : 2 L/l : 1 l/l"
RATIO = re.compile(r"(?<![\w/])\d+(?:[^\d:;.,\n()]{0,40}?:\s*\d+)+")
FRACTION = re.compile(r"(?<![\w/])(\d+)/(\d+)(?![\w/])")
PERCENT = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s?%")


@dataclass(frozen=True)
class ExplanationRequest:
    """One explanation the opponent owes the student, plus everything needed to check it."""

    kind: str  # "breed", "test_cross", or "onset"
    habitat: Habitat
    facts: dict[str, Any]  # adapter output for this turn; claim fields are dotted paths into it
    allowed: frozenset[str]  # passage ids this explanation may cite
    template: dict[str, Any]  # the scripted explanation, shown if the LLM's fails twice
    brief: dict[str, Any] = field(default_factory=dict)  # what the LLM opponent is told
    required_claims: tuple[str, ...] = ()  # claim fields the explanation must include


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


def check(pack: FoundersPack, request: ExplanationRequest, explanation: Any) -> list[str]:
    """Every problem with the explanation; an empty list means the student may see it."""
    problems = [f"schema: {e.message}" for e in SCHEMA.iter_errors(explanation)]
    if problems:
        return problems

    if explanation["habitat"] != request.habitat.id:
        problems.append(f"habitat is {explanation['habitat']!r}, but this turn's habitat is {request.habitat.id!r}")

    for passage_id in explanation["citations"]:
        if passage_id not in pack.passages:
            problems.append(f"citation {passage_id!r} is not a passage id in the extract")
        elif passage_id not in request.allowed:
            problems.append(f"citation {passage_id!r} is not one of this habitat's passages: {sorted(request.allowed)}")

    claimed = set()
    for claim in explanation["claims"]:
        claimed.add(claim["field"])
        found, actual = get_path(request.facts, claim["field"])
        if not found:
            problems.append(f"claim field {claim['field']!r} is not in the adapter result")
        elif not same_value(actual, claim["value"]):
            problems.append(f"claim {claim['field']} = {claim['value']!r}, but the adapter gives {actual!r}")
    for required in request.required_claims:
        if required not in claimed:
            problems.append(f"missing a claim for {required!r}")

    misconception = explanation.get("misconception")
    if misconception is not None and misconception not in pack.misconceptions:
        problems.append(f"misconception {misconception!r} is not in the concept map")

    for where, text in _texts(explanation):
        match = pack.scope.search(text)
        if match:
            problems.append(f"{where} uses {match.group(0)!r}, which is out of scope for section {pack.section['number']}")

    cited = " ".join(pack.passages[p]["text"] for p in explanation["citations"] if p in pack.passages)
    ratios = {_ratio_key(counts) for counts in _fact_ratios(request.facts)} | set(_text_ratios(cited))
    for match in RATIO.finditer(explanation["text"]):
        if _ratio_key(_numbers(match.group(0))) not in ratios:
            problems.append(f"the text states the ratio {match.group(0)!r}, which is not in the adapter result")
    fractions = set(_fact_fractions(request.facts)) | set(_text_fractions(cited))
    for match, value in _text_fraction_matches(explanation["text"]):
        if value not in fractions:
            problems.append(f"the text states {match!r}, which is not a probability in the adapter result")
    return problems


# --------------------------------------------------------------------------- number extraction


def _texts(explanation: dict[str, Any]) -> Iterator[tuple[str, str]]:
    yield "text", explanation["text"]
    for i, claim in enumerate(explanation["claims"]):
        if isinstance(claim["value"], str):
            yield f"claims[{i}]", claim["value"]


def _numbers(text: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", text)]


def _ratio_key(counts: Iterable[int]) -> tuple[int, ...]:
    """Order-free and scale-free: 2:6 and 1:3 and 3:1 all become (1, 3)."""
    counts = [c for c in counts]
    divisor = 0
    for c in counts:
        divisor = gcd(divisor, c)
    return tuple(sorted(c // divisor for c in counts)) if divisor else tuple(counts)


def _fact_ratios(value: Any) -> Iterator[list[int]]:
    """Every [[label, n], ...] ratio anywhere in the adapter output."""
    if isinstance(value, list) and value and all(isinstance(p, list) and len(p) == 2 and isinstance(p[1], int) for p in value):
        yield [p[1] for p in value]
    elif isinstance(value, dict):
        for v in value.values():
            yield from _fact_ratios(v)
    elif isinstance(value, list):
        for v in value:
            yield from _fact_ratios(v)


def _text_ratios(text: str) -> Iterator[tuple[int, ...]]:
    for match in RATIO.finditer(text):
        yield _ratio_key(_numbers(match.group(0)))


def _fact_fractions(value: Any) -> Iterator[Fraction]:
    """Every probability string ("1/4", "0", "1") anywhere in the adapter output."""
    if isinstance(value, str):
        if re.fullmatch(r"\d+(?:/\d+)?", value) and not value.endswith("/0"):
            yield Fraction(value)
    elif isinstance(value, dict):
        for v in value.values():
            yield from _fact_fractions(v)
    elif isinstance(value, list):
        for v in value:
            yield from _fact_fractions(v)


def _text_fraction_matches(text: str) -> Iterator[tuple[str, Fraction]]:
    for match in FRACTION.finditer(text):
        numerator, denominator = int(match.group(1)), int(match.group(2))
        if denominator:
            yield match.group(0), Fraction(numerator, denominator)
    for match in PERCENT.finditer(text):
        yield match.group(0), Fraction(match.group(1)) / 100


def _text_fractions(text: str) -> Iterator[Fraction]:
    return (value for _, value in _text_fraction_matches(text))
