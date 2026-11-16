"""Textbook facts: the ground truth every game's answers come from.

A concept map (schema v0.2) lists the facts its section teaches. Each fact quotes its passage
word for word, and its fields (what games ask about) must each appear in that quote:

    {"id": "g1-first", "concept": "interphase", "kind": "sequence",
     "statement": "G1 is the first stage of interphase.",
     "passage": "fs-id2343", "quote": "The first stage of interphase is called the G1 phase",
     "fields": {"sequence": "interphase", "item": "G1 phase", "position": 1}}

`fact_issues` is the deterministic check: the passage exists and belongs to the fact's concept,
the quote is in the passage, the fields fit the fact's kind, and every field value is in the
quote (a string as a phrase, a number as digits or a word such as "four" or "first"). An
`ordering` fact lists a sequence's items, and the quote must name them in that order. Nothing
here trusts the model: a game that asks "which stage comes first?" answers with a field that
the textbook's own sentence contains.

`FactBook` looks facts up for engines, packs, and grounding.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping
from typing import Any

# kind -> {field: type}; a field marked optional may be left out.
KINDS: dict[str, dict[str, type]] = {
    "definition": {"term": str, "meaning": str},
    "sequence": {"sequence": str, "item": str, "position": int},
    "ordering": {"sequence": str, "items": list},  # the quote names the items in this order
    "classification": {"item": str, "category": str},
    "property": {"subject": str, "property": str},
    "function": {"structure": str, "function": str},
    "location": {"item": str, "place": str},
    "cause_effect": {"cause": str, "effect": str},
    "comparison": {"subject": str, "other": str, "difference": str},
    "quantity": {"subject": str, "value": float, "unit": str},
    "example": {"example": str, "of": str},
}
OPTIONAL: dict[str, set[str]] = {"quantity": {"unit"}}

NUMBER_WORDS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty"
).split()
ORDINALS = (
    "zeroth first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
    "fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth"
).split()

_TRANSLATE = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " ", "​": ""})


def normalize(text: str) -> str:
    """Lowercase, straight quotes and dashes, one space between words."""
    return re.sub(r"\s+", " ", text.translate(_TRANSLATE)).strip().lower()


def quote_supports(quote: str, value: Any) -> bool:
    """Whether `value` appears in `quote`: a string as a whole phrase (a trailing s/es may differ),
    a number as digits, a number word, or an ordinal."""
    return quote_position(quote, value) is not None


def quote_position(quote: str, value: Any) -> int | None:
    """Where `value` first appears in `quote` (see quote_supports), or None."""
    text = normalize(quote)
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        forms = {_number(value)}
        if float(value).is_integer() and 0 <= int(value) < len(NUMBER_WORDS):
            forms |= {NUMBER_WORDS[int(value)], ORDINALS[int(value)]}
            forms |= {f"{int(value)}{suffix}" for suffix in ("st", "nd", "rd", "th")}
        patterns = [rf"(?<![\w.]){re.escape(f)}(?![\w])" for f in forms]
    else:
        phrase = normalize(str(value))
        stems = {phrase, re.sub(r"(es|s)$", "", phrase)} - {""}
        patterns = [rf"(?<![\w]){re.escape(s)}(?:s|es)?(?![\w])" for s in stems]
    found = [m.start() for p in patterns if (m := re.search(p, text))]
    return min(found) if found else None


def fact_issues(
    facts: list[dict[str, Any]],
    passages: Mapping[str, Mapping[str, Any]],
    concept_passages: Mapping[str, Iterable[str]],
) -> Iterator[tuple[str, str]]:
    """(where, problem) for every fact that the textbook does not back up."""
    seen: set[str] = set()
    for i, fact in enumerate(facts):
        where = f"facts[{i}]({fact.get('id')})"
        if fact["id"] in seen:
            yield where, f"duplicate fact id {fact['id']!r}"
        seen.add(fact["id"])
        if fact["concept"] not in concept_passages:
            yield f"{where}.concept", f"unknown concept {fact['concept']!r}"
        elif fact["passage"] not in set(concept_passages[fact["concept"]]):
            yield f"{where}.passage", f"{fact['passage']!r} is not one of {fact['concept']!r}'s passages"
        passage = passages.get(fact["passage"])
        if passage is None:
            yield f"{where}.passage", f"unknown passage {fact['passage']!r}"
            continue
        if normalize(fact["quote"]) not in normalize(passage["text"]):
            yield f"{where}.quote", f"is not word for word in passage {fact['passage']!r}"
            continue
        spec = KINDS.get(fact["kind"])
        if spec is None:
            yield f"{where}.kind", f"unknown kind {fact['kind']!r}; kinds are {sorted(KINDS)}"
            continue
        fields = fact["fields"]
        for name in sorted(set(spec) - set(fields) - OPTIONAL.get(fact["kind"], set())):
            yield f"{where}.fields", f"a {fact['kind']} fact needs {name!r}"
        for name in sorted(set(fields) - set(spec)):
            yield f"{where}.fields.{name}", f"not a field of a {fact['kind']} fact; fields are {sorted(spec)}"
        for name, value in fields.items():
            expected = spec.get(name)
            if expected is None:
                continue
            numeric = expected in (int, float)
            if expected is list:
                if not (isinstance(value, list) and len(value) >= 2 and all(isinstance(v, str) and v.strip() for v in value)):
                    yield f"{where}.fields.{name}", "must list at least two items"
                    continue
                missing = [v for v in value if not quote_supports(fact["quote"], v)]
                if missing:
                    yield f"{where}.fields.{name}", f"{missing} not in the quote; every item must come from the textbook's own words"
                    continue
                positions = [quote_position(fact["quote"], v) for v in value]
                if positions != sorted(positions) or len(set(positions)) < len(positions):
                    yield f"{where}.fields.{name}", "the quote does not name these items in this order"
                continue
            if numeric and (isinstance(value, bool) or not isinstance(value, (int, float)) or (expected is int and value != int(value))):
                yield f"{where}.fields.{name}", f"must be {'a whole number' if expected is int else 'a number'}"
            elif not numeric and not (isinstance(value, str) and value.strip()):
                yield f"{where}.fields.{name}", "must be non-empty text"
            elif not quote_supports(fact["quote"], value):
                yield f"{where}.fields.{name}", f"{value!r} is not in the quote; every field value must come from the textbook's own words"


class FactBook:
    """The facts of one concept map, for lookups by id, concept, and kind."""

    def __init__(self, concepts: Mapping[str, Any]):
        self.facts: list[dict[str, Any]] = list(concepts.get("facts", []))
        self.by_id: dict[str, dict[str, Any]] = {f["id"]: f for f in self.facts}

    def __contains__(self, fact_id: object) -> bool:
        return fact_id in self.by_id

    def __len__(self) -> int:
        return len(self.facts)

    def get(self, fact_id: str) -> dict[str, Any]:
        try:
            return self.by_id[fact_id]
        except KeyError:
            raise KeyError(f"no fact {fact_id!r}") from None

    def value(self, fact_id: str, field: str) -> Any:
        fields = self.get(fact_id)["fields"]
        if field not in fields:
            raise KeyError(f"fact {fact_id!r} has no field {field!r}")
        return fields[field]

    def for_concept(self, concept_id: str) -> list[dict[str, Any]]:
        return [f for f in self.facts if f["concept"] == concept_id]

    def of_kind(self, kind: str) -> list[dict[str, Any]]:
        return [f for f in self.facts if f["kind"] == kind]

    def sequence(self, name: str) -> list[dict[str, Any]]:
        """The sequence facts named `name`, in order."""
        steps = [f for f in self.of_kind("sequence") if normalize(f["fields"]["sequence"]) == normalize(name)]
        return sorted(steps, key=lambda f: f["fields"]["position"])

    def order(self, name: str) -> list[str]:
        """The items of sequence `name` in order: from its ordering fact, else its sequence facts."""
        for f in self.of_kind("ordering"):
            if normalize(f["fields"]["sequence"]) == normalize(name):
                return list(f["fields"]["items"])
        return [f["fields"]["item"] for f in self.sequence(name)]


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


__all__ = ["KINDS", "FactBook", "fact_issues", "normalize", "quote_supports"]
