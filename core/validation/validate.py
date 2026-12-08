"""Validate concept maps.

Checks, in order:
    schema       the file matches core/schema
    provenance   every cited passage ID exists in the extract the file names
    facts        (concept map v0.2) every fact's quote is word for word in its passage and every
                 field value is in the quote (core/facts.py)
    answers      every textbook claim is rerun through the concept's calculator (core/calculators;
                 genetics is one plugin, generated adapters another), as is a v0.1/v0.2
                 map's misconception signature. A `needs_adapter` concept is facts-only until the
                 pipeline's adapter-writer writes its adapter: its checks are recorded, not run.
    coverage     every learning objective has a concept with a fact or a calculator
    structure    ids and references are consistent
    scope        no out-of-section terms appear in the text (the concept map's out_of_scope)

Errors make a file invalid; warnings flag things a reviewer should look at.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable, Iterator

from jsonschema import Draft202012Validator

from core import calculators
from core.calculators import CalculatorError, allow_unapproved
from core.facts import FactBook, fact_issues
from core.schema import load_schema

CHECK_FIELDS = frozenset({"passage", "expect", "tolerance"})  # textbook-check keys that are not calculator inputs
NO_SCOPE = re.compile(r"(?!x)x")  # matches nothing: a concept map without out_of_scope has no scope terms
NON_HABITAT_TERRAIN = {"harbor", "landing"}


@dataclass(frozen=True)
class Issue:
    level: str  # "error" or "warning"
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper():7} {self.where}: {self.message}"


def errors(issues: Iterable[Issue]) -> list[Issue]:
    return [i for i in issues if i.level == "error"]


# --------------------------------------------------------------------------- entry points


def validate_file(path: str | Path, root: str | Path | None = None) -> list[Issue]:
    """Validate a concept map, an adapter registry, or a game design, detected from its contents."""
    path = Path(path)
    root = Path(root) if root else _find_root(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [Issue("error", str(path), f"not valid JSON: {e}")]
    if not isinstance(data, dict):
        return [Issue("error", str(path), "not a JSON object")]
    if data.get("kind") == "adapter-registry":
        from .registry import validate_registry

        return validate_registry(data, root, path)
    if data.get("kind") == "game-design":
        from .design import validate_design_file

        return validate_design_file(data, root)
    if "concepts" in data and isinstance(data["concepts"], list):
        return validate_concepts(data, root)
    return [Issue("error", str(path), "not a concept map, an adapter registry, or a game design")]


def validate_concepts(data: dict[str, Any], root: Path) -> list[Issue]:
    issues = _schema_issues(data, "concepts")
    if issues:
        return issues
    with allow_unapproved():  # checking a generated adapter is not serving it to a student
        issues += _check_concepts(data, root)
    return issues


# --------------------------------------------------------------------------- concept map


def _check_concepts(data: dict[str, Any], root: Path) -> list[Issue]:
    issues: list[Issue] = []
    err = lambda where, msg: issues.append(Issue("error", where, msg))  # noqa: E731
    warn = lambda where, msg: issues.append(Issue("warning", where, msg))  # noqa: E731

    extract = _load_extract(root, data["source"]["extract"])
    if extract is None:
        return [Issue("error", "source.extract", f"extract not found: {data['source']['extract']}")]
    passages = {p["id"]: p for p in extract["passages"]}

    # Source and section agree with the extract.
    if data["section"]["number"] != extract["section"]["number"]:
        err("section.number", f"{data['section']['number']} but the extract is section {extract['section']['number']}")
    if data["section"]["title"] != extract["section"]["title"]:
        err("section.title", f"does not match the extract title {extract['section']['title']!r}")
    if data["source"]["commit"] != extract["source"]["commit"]:
        err("source.commit", "does not match the commit the extract was built from")
    if data["learning_objectives"] != extract["learning_objectives"]:
        err("learning_objectives", "must be copied from the extract, in order")

    concepts = data["concepts"]
    concept_ids = [c["id"] for c in concepts]
    _duplicates(concept_ids, "concepts", err)
    facts = FactBook(data)
    by_id = {c["id"]: c for c in concepts}
    covered_objectives: set[int] = set()
    cited: set[str] = set()

    for i, concept in enumerate(concepts):
        where = f"concepts[{i}]({concept['id']})"
        cited.update(concept["passages"])
        for pid in concept["passages"]:
            if pid not in passages:
                err(f"{where}.passages", f"unknown passage {pid!r}")
        if concept["primary_passage"] not in concept["passages"]:
            err(f"{where}.primary_passage", "must be one of the concept's passages")

        for n in concept["objectives"]:
            if n >= len(data["learning_objectives"]):
                err(f"{where}.objectives", f"no learning objective {n}")
        for pre in concept.get("prerequisites", []):
            if pre not in by_id:
                err(f"{where}.prerequisites", f"unknown concept {pre!r}")
            elif pre == concept["id"]:
                err(f"{where}.prerequisites", "a concept cannot be its own prerequisite")

        if not concept.get("adapter"):
            if concept.get("needs_adapter"):
                _check_needs_adapter(concept, where, err, warn)
            if data["schema_version"] == "0.1" and "unsupported_reason" not in concept:
                err(where, "a concept with adapter null needs unsupported_reason")
            if not facts.for_concept(concept["id"]):
                reason = concept.get("unsupported_reason") or "it has no facts and no calculator"
                warn(where, f"nothing a game can ask about: {reason}")
            continue
        try:
            calculator, op = calculators.operation(concept["adapter"])
        except CalculatorError:
            err(f"{where}.adapter", f"unknown adapter {concept['adapter']!r}; adapters are {sorted(calculators.operations())}")
            continue
        covered_objectives.update(concept["objectives"])
        if getattr(calculator, "approved", None) and not calculator.approved(op.name):
            warn(f"{where}.adapter", f"generated adapter {op.name!r} is not approved yet, so no game using it can be approved for students")
        for field, message in calculator.concept_issues(op.name, concept):
            err(f"{where}.{field}", message)
        _duplicates([t["id"] for t in concept.get("problem_templates", [])], f"{where}.problem_templates", err)

        for j, check in enumerate(concept["textbook_checks"]):
            cwhere = f"{where}.textbook_checks[{j}]"
            if check["passage"] not in concept["passages"]:
                err(f"{cwhere}.passage", f"{check['passage']!r} is not one of the concept's passages")
            output = _run_check(op.name, check, cwhere, err)
            if output is not None:
                compare_expected(output, check, cwhere, err)

    for where, message in fact_issues(data.get("facts", []), passages, {c["id"]: c["passages"] for c in concepts}):
        err(where, message)
    for fact in facts.facts:
        concept = by_id.get(fact["concept"])
        if concept is not None:
            covered_objectives.update(concept["objectives"])
    for n, objective in enumerate(data["learning_objectives"]):
        if n not in covered_objectives:
            err("learning_objectives", f"objective {n} has no concept with a fact or a calculator: {objective!r}")

    for cycle_start in _prerequisite_cycles(by_id):
        err(f"concepts({cycle_start})", "prerequisites form a cycle")

    # Misconceptions: only v0.1 and v0.2 maps have them (the schema forbids them from v0.3). They are
    # still checked so library versions made from those maps keep loading.
    misconception_ids = [m["id"] for m in data.get("misconceptions", [])]
    _duplicates(misconception_ids, "misconceptions", err)
    for i, misconception in enumerate(data.get("misconceptions", [])):
        where = f"misconceptions[{i}]({misconception['id']})"
        cited.update(misconception["passages"])
        for pid in misconception["passages"]:
            if pid not in passages:
                err(f"{where}.passages", f"unknown passage {pid!r}")
        concept = by_id.get(misconception["concept"])
        if concept is None:
            err(f"{where}.concept", f"unknown concept {misconception['concept']!r}")
            continue
        for fact_id in misconception.get("corrected_by", []):
            fact = facts.by_id.get(fact_id)
            if fact is None:
                err(f"{where}.corrected_by", f"unknown fact {fact_id!r}")
            elif fact["concept"] != concept["id"]:
                err(f"{where}.corrected_by", f"fact {fact_id!r} belongs to {fact['concept']!r}, not {concept['id']!r}")
        signature = misconception.get("signature")
        if data["schema_version"] != "0.1" and signature is None and not misconception.get("corrected_by"):
            err(where, "needs corrected_by (facts that show the idea is wrong) or a calculator signature")
        if signature is None:
            continue
        if not concept.get("adapter"):
            err(f"{where}.signature", "the concept has no adapter to check the signature against")
            continue
        output = _run_check(concept["adapter"], signature, f"{where}.signature", err)
        if output is None:
            continue
        found, actual = get_path(output, signature["field"])
        if not found:
            err(f"{where}.signature.field", f"{signature['field']!r} is not in the adapter output")
        elif same_value(actual, signature["wrong_answer"]):
            err(f"{where}.signature", "the 'wrong' answer is actually correct")

    uncited = [
        pid
        for pid, p in passages.items()
        if p["role"] == "body" and p["kind"] == "paragraph" and len(p["text"]) > 80 and pid not in cited
    ]
    for pid in uncited:
        warn("concepts", f"body paragraph {pid} is not cited by any concept")
    if data["schema_version"] != "0.1":  # every fact: a cited paragraph with no fact quoting it may hold facts the map missed
        quoted = {f["passage"] for f in facts.facts}
        unquoted = [
            pid for pid, p in passages.items()
            if p["role"] == "body" and p["kind"] == "paragraph" and len(p["text"]) > 80 and pid in cited and pid not in quoted
        ]
        if unquoted:
            warn("facts", f"{len(unquoted)} cited body paragraph(s) have no fact quoting them, so their facts may be missing: {', '.join(unquoted)}")

    if not data.get("out_of_scope"):
        warn("out_of_scope", "no out-of-scope topics, so nothing checks that games stay inside this section")
    issues += _scope_issues({k: v for k, v in data.items() if k != "out_of_scope"}, scope_pattern(data))
    return issues


def _check_needs_adapter(concept: dict[str, Any], where: str, err, warn) -> None:
    """A facts concept waiting for a generated adapter: it stays facts-only until the adapter exists."""
    name = concept["needs_adapter"]
    checks = concept.get("textbook_checks", [])
    for j, check in enumerate(checks):
        if check["passage"] not in concept["passages"]:
            err(f"{where}.textbook_checks[{j}].passage", f"{check['passage']!r} is not one of the concept's passages")
    try:
        calculator, _ = calculators.operation(name)
    except CalculatorError:
        calculator = None
    if calculator is not None and calculator.name != "generated":
        err(f"{where}.needs_adapter", f"{name!r} is already a {calculator.name} calculator operation: name it as the concept's `adapter`")
    elif not checks:
        warn(where, f"needs adapter {name!r} but states no textbook checks, so no adapter can be verified: it stays facts-only")
    elif calculator is not None:
        warn(where, f"facts only for now: adapter {name!r} is registered, and the pipeline's adapters stage checks it against these {len(checks)} textbook checks")
    else:
        warn(where, f"facts only until adapter {name!r} exists: {len(checks)} textbook checks recorded for the adapter-writer, not run")


def _run_check(operation: str, inputs: dict[str, Any], where: str, err) -> dict[str, Any] | None:
    """The calculator's result for a textbook check or a misconception signature (None, with an error, if it fails)."""
    try:
        return calculators.run(operation, check_inputs(inputs))
    except CalculatorError as e:
        err(where, str(e))
        return None


def check_inputs(check: dict[str, Any]) -> dict[str, Any]:
    """A textbook check's (or signature's) calculator inputs: every key but the check's own."""
    return {k: v for k, v in check.items() if k not in CHECK_FIELDS | {"field", "wrong_answer"}}


def compare_expected(output: dict[str, Any], check: dict[str, Any], where: str, err) -> None:
    """Every result the book states (`expect`, a dotted path -> value) must be in the output, within any tolerance."""
    tolerance = check.get("tolerance", 0)
    for field, expected in check["expect"].items():
        found, actual = get_path(output, field)
        if not found:
            err(f"{where}.expect.{field}", "not in the adapter output")
        elif not same_value(actual, expected, tolerance):
            within = f" (tolerance {tolerance:g})" if tolerance else ""
            err(f"{where}.expect.{field}", f"textbook says {expected!r}, adapter computes {actual!r}{within}")


# --------------------------------------------------------------------------- helpers


def _schema_issues(data: Any, schema: str) -> list[Issue]:
    validator = Draft202012Validator(load_schema(schema))
    return [
        Issue("error", "/".join(str(p) for p in e.absolute_path) or "(root)", f"schema: {e.message}")
        for e in sorted(validator.iter_errors(data), key=lambda e: list(map(str, e.absolute_path)))
    ]


def scope_pattern(concepts: dict[str, Any]) -> re.Pattern[str]:
    """The out-of-scope matcher for a concept map: its `out_of_scope.terms` (nothing matches without them).

    A term matches as a whole phrase, case-insensitively, and not as the tail of a hyphenated
    word (so "linked genes" does not match "X-linked genes"). A trailing * matches any word
    ending ("epista*" matches epistasis and epistatic).
    """
    terms = (concepts.get("out_of_scope") or {}).get("terms")
    if not terms:
        return NO_SCOPE
    alternatives = "|".join(re.escape(t[:-1]) + r"\w*" if t.endswith("*") else re.escape(t) for t in terms)
    return re.compile(rf"(?<![\w-])(?:{alternatives})\b", re.IGNORECASE)


def scope_topics(concepts: dict[str, Any]) -> tuple[str, ...]:
    """Readable out-of-scope topics for prompts: `out_of_scope.topics` (empty without them)."""
    return tuple((concepts.get("out_of_scope") or {}).get("topics") or ())


def _scope_issues(data: Any, pattern: re.Pattern[str]) -> list[Issue]:
    return [
        Issue("error", where, f"out of scope for this section: {match.group(0)!r}")
        for where, text in _strings(data, "")
        for match in [pattern.search(text)]
        if match
    ]


def _strings(value: Any, where: str) -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, f"{where}.{k}" if where else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _strings(v, f"{where}[{i}]")


def _load_extract(root: Path, relative: str) -> dict[str, Any] | None:
    path = root / relative
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def get_path(output: Any, dotted: str) -> tuple[bool, Any]:
    """Follow a dotted path such as "by_sex.male.phenotypes" into adapter output."""
    current = output
    for part in dotted.split("."):
        if not isinstance(current, dict) or part not in current:
            return False, None
        current = current[part]
    return True, current


def same_value(actual: Any, expected: Any, tolerance: float = 0) -> bool:
    """Equality, treating ratio lists [[label, n], ...] as unordered.

    With a tolerance, numbers (including fraction strings such as "1/4") within it of each
    other count as equal, anywhere inside dicts and lists.
    """
    if _is_ratio(actual) and _is_ratio(expected):
        actual, expected = dict(map(tuple, actual)), dict(map(tuple, expected))
    if tolerance:
        a, e = _number(actual), _number(expected)
        if a is not None and e is not None:
            return abs(a - e) <= tolerance
        if isinstance(actual, dict) and isinstance(expected, dict):
            return actual.keys() == expected.keys() and all(same_value(actual[k], expected[k], tolerance) for k in expected)
        if isinstance(actual, list) and isinstance(expected, list):
            return len(actual) == len(expected) and all(same_value(a, e, tolerance) for a, e in zip(actual, expected))
    return actual == expected


def _number(value: Any) -> Fraction | float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        try:
            return Fraction(value)
        except (ValueError, ZeroDivisionError):
            return None
    return None


def _is_ratio(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(p, list) and len(p) == 2 for p in value)


def _duplicates(ids: list[str], where: str, err) -> None:
    for item, n in Counter(ids).items():
        if n > 1:
            err(where, f"duplicate id {item!r}")


def _prerequisite_cycles(by_id: dict[str, dict[str, Any]]) -> list[str]:
    state: dict[str, int] = {}  # 1 = visiting, 2 = done
    cycles: list[str] = []

    def visit(cid: str) -> None:
        state[cid] = 1
        for pre in by_id[cid].get("prerequisites", []):
            if pre not in by_id:
                continue
            if state.get(pre) == 1:
                cycles.append(cid)
            elif pre not in state:
                visit(pre)
        state[cid] = 2

    for cid in by_id:
        if cid not in state:
            visit(cid)
    return cycles


def _find_root(path: Path) -> Path:
    for parent in [path.resolve().parent, *path.resolve().parents]:
        if (parent / "pyproject.toml").is_file():
            return parent
    return Path.cwd()
