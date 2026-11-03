"""Grounding post-check for explanations shown to students (see CLAUDE.md, Grounding).

Deterministic, no LLM. Every explanation runs through `check` before the student sees
it, whether the LLM opponent wrote it or it came from the scripted templates. It confirms:

    schema       the explanation matches core/schema/explanation.schema.json
    citations    every cited id exists in the extract and is one this turn may cite
    claims       a textbook-fact claim names one of this turn's facts, its field value (if
                 given) equals the fact's, and the fact's passage is cited; a calculator
                 claim equals the calculator result for this turn
    text         every ratio, fraction, and percentage in the prose is in the calculator
                 result or in a cited passage
    scope        no out-of-section terms (the pack's concept map out_of_scope terms)

The LLM opponent gets one retry; if the second attempt also fails, the game shows the
request's template instead.

Engine-independent: any engine's pack works if it has `passages`, `misconceptions` (empty for
v0.3 concept maps), `scope`, `section`, and `facts` (a core.facts.FactBook; Founders packs and generated engines'
packs both do). An explanation is about one game element, `request.habitat` (anything with an
`id`); the explanation's "habitat" field must name it. games/founders/grounding.py re-exports this.

`fact_request` builds the request for a turn whose answer is a textbook fact: its template
quotes the textbook word for word, so the scripted explanation is grounded by construction.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from math import gcd
from typing import Any, Iterable, Iterator

from jsonschema import Draft202012Validator

from core.facts import FactBook, normalize
from core.schema import load_schema
from core.validation import get_path, same_value


SCHEMA = Draft202012Validator(load_schema("explanation"))

# "3:1", "1 black : 2 gray : 1 white", "1 L/L : 2 L/l : 1 l/l"
RATIO = re.compile(r"(?<![\w/])\d+(?:[^\d:;.,\n()]{0,40}?:\s*\d+)+")
FRACTION = re.compile(r"(?<![\w/])(\d+)/(\d+)(?![\w/])")
PERCENT = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s?%")


@dataclass(frozen=True)
class ExplanationRequest:
    """One explanation the opponent owes the student, plus everything needed to check it."""

    kind: str  # what happened, e.g. "breed", "test_cross", "onset", "answer"
    habitat: Any  # the game element the explanation is about; must have an `id`
    facts: dict[str, Any]  # calculator output for this turn ({} if none); claim fields are dotted paths into it
    allowed: frozenset[str]  # passage ids this explanation may cite
    template: dict[str, Any]  # the scripted explanation, shown if the LLM's fails twice
    brief: dict[str, Any] = field(default_factory=dict)  # what the LLM opponent is told
    required_claims: tuple[str, ...] = ()  # calculator claim fields the explanation must include
    textbook_facts: frozenset[str] = frozenset()  # fact ids this explanation may claim
    required_facts: tuple[str, ...] = ()  # fact ids it must claim


def check(pack: Any, request: ExplanationRequest, explanation: Any) -> list[str]:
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

    book: FactBook = getattr(pack, "facts", None) or FactBook({})
    claimed, claimed_facts = set(), set()
    for claim in explanation["claims"]:
        if "fact" in claim:
            problems += _fact_claim_problems(book, request, explanation, claim)
            claimed_facts.add(claim["fact"])
            continue
        claimed.add(claim["field"])
        found, actual = get_path(request.facts, claim["field"])
        if not found:
            problems.append(f"claim field {claim['field']!r} is not in the calculator result")
        elif not same_value(actual, claim["value"]):
            problems.append(f"claim {claim['field']} = {claim['value']!r}, but the calculator gives {actual!r}")
    for required in request.required_claims:
        if required not in claimed:
            problems.append(f"missing a claim for {required!r}")
    for required in request.required_facts:
        if required not in claimed_facts:
            problems.append(f"missing a claim for fact {required!r}")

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
            problems.append(f"the text states the ratio {match.group(0)!r}, which is not in the calculator result or a cited passage")
    fractions = set(_fact_fractions(request.facts)) | set(_text_fractions(cited))
    for match, value in _text_fraction_matches(explanation["text"]):
        if value not in fractions:
            problems.append(f"the text states {match!r}, which is not in the calculator result or a cited passage")
    return problems


def _fact_claim_problems(book: FactBook, request: ExplanationRequest, explanation: dict[str, Any], claim: dict[str, Any]) -> list[str]:
    fact_id = claim["fact"]
    if fact_id not in book:
        return [f"claim names fact {fact_id!r}, which is not in the concept map"]
    if fact_id not in request.textbook_facts:
        return [f"fact {fact_id!r} is not one of this turn's facts: {sorted(request.textbook_facts)}"]
    fact = book.get(fact_id)
    problems = []
    if fact["passage"] not in explanation["citations"]:
        problems.append(f"a claim of fact {fact_id!r} must cite its passage {fact['passage']!r}")
    if "field" in claim:
        if "value" not in claim:
            problems.append(f"the claim of fact {fact_id!r} names field {claim['field']!r} but no value")
        elif claim["field"] not in fact["fields"]:
            problems.append(f"fact {fact_id!r} has no field {claim['field']!r}; it has {sorted(fact['fields'])}")
        elif not _same_fact_value(fact["fields"][claim["field"]], claim["value"]):
            problems.append(f"claim {fact_id}.{claim['field']} = {claim['value']!r}, but the textbook says {fact['fields'][claim['field']]!r}")
    return problems


def _same_fact_value(expected: Any, given: Any) -> bool:
    if isinstance(expected, list):
        return isinstance(given, list) and [normalize(str(v)) for v in given] == [normalize(str(v)) for v in expected]
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        return isinstance(given, (int, float)) and not isinstance(given, bool) and float(given) == float(expected)
    return isinstance(given, str) and normalize(given) == normalize(str(expected))


@dataclass(frozen=True)
class Element:
    """A game element named only by its id (for fact_request callers without one of their own)."""

    id: str


def fact_request(
    pack: Any,
    element: Any,
    fact_ids: Iterable[str],
    *,
    kind: str = "answer",
    lead: str = "",
    misconception: str | None = None,
    brief: dict[str, Any] | None = None,
) -> ExplanationRequest:
    """The explanation owed for a turn whose answer is these textbook facts.

    `element` is the game element it is about (anything with an `id`, or the id itself). The
    template opens with `lead` (the engine's own words about what happened; keep numbers out of
    it unless the quotes contain them) and then quotes each fact word for word, claims each one,
    and cites each fact's passage. The explanation may cite the facts' concepts' passages.
    `misconception` is only for engines whose packs come from v0.1/v0.2 concept maps: the
    template then also quotes the facts that correct it and may cite its passages.
    """
    if isinstance(element, str):
        element = Element(element)
    book: FactBook = pack.facts
    ids = list(dict.fromkeys(fact_ids))
    if misconception is not None:
        ids += [f for f in pack.misconceptions[misconception].get("corrected_by", []) if f not in ids]
    if not ids:
        raise ValueError("fact_request needs at least one fact")
    facts = [book.get(f) for f in ids]
    allowed = {f["passage"] for f in facts}
    for f in facts:
        allowed.update(pack.concepts[f["concept"]]["passages"])
    if misconception is not None:
        allowed.update(pack.misconceptions[misconception]["passages"])
    quotes = " ".join(f"The textbook says: \u201c{f['quote'].rstrip('.')}.\u201d" for f in facts)
    template: dict[str, Any] = {
        "habitat": element.id,
        "text": f"{lead.strip()} {quotes}".strip(),
        "citations": list(dict.fromkeys(f["passage"] for f in facts)),
        "claims": [{"fact": f["id"]} for f in facts],
    }
    if misconception is not None:
        template["misconception"] = misconception
    return ExplanationRequest(
        kind=kind,
        habitat=element,
        facts={},
        allowed=frozenset(allowed),
        template=template,
        brief=brief or {"facts": [{"id": f["id"], "statement": f["statement"], "quote": f["quote"], "passage": f["passage"]} for f in facts]},
        textbook_facts=frozenset(ids),
        required_facts=tuple(ids[: len(list(dict.fromkeys(fact_ids)))]),
    )


# --------------------------------------------------------------------------- number extraction


def _texts(explanation: dict[str, Any]) -> Iterator[tuple[str, str]]:
    yield "text", explanation["text"]
    for i, claim in enumerate(explanation["claims"]):
        if isinstance(claim.get("value"), str):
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
