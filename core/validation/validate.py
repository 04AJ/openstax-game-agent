"""Validate concept maps.

Checks, in order:
    schema       the file matches core/schema
    provenance   every cited passage ID exists in the extract the file names
    structure    ids, objectives, and prerequisites are consistent
    facts        every fact's quote appears word for word in its passage; body paragraphs
                 no fact quotes from are listed in a warning
    answers      every textbook claim is rerun through an adapter (within its tolerance, if any)
    scope        none of the section's excluded topics appear outside exact quotes

The answers check needs an AdapterProvider (core/adapters.py). If the concept map names
an adapters directory that exists, its generated adapters are used (core/runtime).
Otherwise those checks are reported as a warning that they were not run.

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

from core.adapters import AdapterError, AdapterProvider
from core.runtime import REGISTRY, RuntimeProvider
from core.schema import load_schema

CHECK_FIELDS = {"passage", "expect", "tolerance"}  # textbook-check keys that are not adapter inputs
UNSCANNED_KEYS = {"scope", "quote"}  # the scope terms themselves, and the book's own words


@dataclass(frozen=True)
class Issue:
    level: str  # "error" or "warning"
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper():7} {self.where}: {self.message}"


def errors(issues: Iterable[Issue]) -> list[Issue]:
    return [i for i in issues if i.level == "error"]


# --------------------------------------------------------------------------- entry point


def validate_concepts(data: dict[str, Any], root: Path, adapters: AdapterProvider | None = None) -> list[Issue]:
    """Validate a concept map. With no `adapters`, use the map's own adapters directory if it has one."""
    issues = schema_issues(data, "concepts")
    if issues:
        return issues
    reason = "no adapter provider"
    if adapters is None:
        adapters, reason = concept_map_adapters(data, root)
    issues += _check_concepts(data, root, adapters, reason)
    return issues


def concept_map_adapters(data: dict[str, Any], root: Path) -> tuple[AdapterProvider | None, str]:
    """The generated adapters a concept map names, or None and the reason there are none."""
    relative = data.get("adapters")
    if not relative:
        return None, "the concept map names no adapters directory"
    directory = root / relative
    if not (directory / REGISTRY).is_file():
        return None, f"{relative}/{REGISTRY} does not exist yet"
    return RuntimeProvider(directory, include_unapproved=True), ""


# --------------------------------------------------------------------------- concept map


def _check_concepts(data: dict[str, Any], root: Path, adapters: AdapterProvider | None, reason: str) -> list[Issue]:
    issues: list[Issue] = []
    err = lambda where, msg: issues.append(Issue("error", where, msg))  # noqa: E731
    warn = lambda where, msg: issues.append(Issue("warning", where, msg))  # noqa: E731

    extract = load_extract(root, data["source"]["extract"])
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
    _duplicates([c["id"] for c in concepts], "concepts", err)
    _duplicates([f["id"] for c in concepts for f in c.get("facts", [])], "facts", err)
    by_id = {c["id"]: c for c in concepts}
    covered_objectives: set[int] = set()
    cited: set[str] = set()
    quoted: set[str] = set()  # passages some fact quotes from
    available = adapters.list() if adapters is not None else None
    not_run = {"checks": 0, "adapters": set()}  # adapter runs skipped without a provider

    for i, concept in enumerate(concepts):
        where = f"concepts[{i}]({concept['id']})"
        cited.update(concept["passages"])
        covered_objectives.update(concept["objectives"])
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

        for j, fact in enumerate(concept.get("facts", [])):
            quoted.add(fact["passage"])
            _check_fact(fact, concept, passages, f"{where}.facts[{j}]", err)

        checks = concept.get("textbook_checks", [])
        for j, check in enumerate(checks):
            if check["passage"] not in concept["passages"]:
                err(f"{where}.textbook_checks[{j}].passage", f"{check['passage']!r} is not one of the concept's passages")
        templates = concept.get("problem_templates", [])
        _duplicates([t["id"] for t in templates], f"{where}.problem_templates", err)

        if concept["answer_source"] == "facts":
            if concept.get("needs_adapter"):
                warn(
                    where,
                    f"facts only until adapter {concept['needs_adapter']!r} exists "
                    f"({len(checks)} textbook checks recorded for the adapter-writer)",
                )
            continue

        name = concept["adapter"]
        if available is None:
            not_run["checks"] += len(checks)
            not_run["adapters"].add(name)
            continue
        info = available.get(name)
        if info is None:
            err(f"{where}.adapter", f"unknown adapter {name!r}; adapters are {sorted(available)}")
            continue

        for j, template in enumerate(templates):
            if template["ask"] not in info.asks:
                err(f"{where}.problem_templates[{j}].ask", f"{template['ask']!r} cannot be answered by adapter {name!r}")
        for j, check in enumerate(checks):
            check_expected(adapters, name, check, f"{where}.textbook_checks[{j}]", err)

    for n, objective in enumerate(data["learning_objectives"]):
        if n not in covered_objectives:
            err("learning_objectives", f"objective {n} has no concept: {objective!r}")

    for cycle_start in _prerequisite_cycles(by_id):
        err(f"concepts({cycle_start})", "prerequisites form a cycle")

    body = [pid for pid, p in passages.items() if p["role"] == "body" and p["kind"] == "paragraph" and len(p["text"]) > 80]
    for pid in body:
        if pid not in cited:
            warn("concepts", f"body paragraph {pid} is not cited by any concept")
    unquoted = [pid for pid in body if pid in cited and pid not in quoted]
    if unquoted:
        warn("facts", f"{len(unquoted)} cited body paragraphs have no fact quoting them: {', '.join(unquoted)}")

    if not_run["checks"]:
        warn("concepts", f"{not_run['checks']} textbook checks were not run ({reason}): adapters {sorted(not_run['adapters'])}")

    issues += scope_issues(data, data.get("scope", {}).get("exclude", []))
    return issues


def _check_fact(fact: dict[str, Any], concept: dict[str, Any], passages: dict[str, Any], where: str, err) -> None:
    if fact["passage"] not in concept["passages"]:
        err(f"{where}.passage", f"{fact['passage']!r} is not one of the concept's passages")
    passage = passages.get(fact["passage"])
    if passage is None:
        err(f"{where}.passage", f"unknown passage {fact['passage']!r}")
    elif normalize(fact["quote"]) not in normalize(passage["text"]):
        err(f"{where}.quote", f"not found word for word in passage {fact['passage']}")


def check_expected(adapters: AdapterProvider, name: str, check: dict[str, Any], where: str, err) -> None:
    """A textbook check: the adapter must reproduce every result the book states."""
    output = run_adapter(adapters, name, adapter_inputs(check, CHECK_FIELDS), where, err)
    if output is None:
        return
    tolerance = check.get("tolerance", 0)
    for field, expected in check["expect"].items():
        found, actual = get_path(output, field)
        if not found:
            err(f"{where}.expect.{field}", "not in the adapter output")
        elif not same_value(actual, expected, tolerance):
            within = f" (tolerance {tolerance:g})" if tolerance else ""
            err(f"{where}.expect.{field}", f"textbook says {expected!r}, adapter computes {actual!r}{within}")


def adapter_inputs(entry: dict[str, Any], skip: set[str]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if k not in skip}


def run_adapter(adapters: AdapterProvider, name: str, inputs: dict[str, Any], where: str, err) -> dict[str, Any] | None:
    try:
        return adapters.run(name, inputs)
    except AdapterError as e:
        err(where, f"adapter {name!r} failed: {e}")
        return None


# --------------------------------------------------------------------------- helpers


def schema_issues(data: Any, schema: str) -> list[Issue]:
    validator = Draft202012Validator(load_schema(schema))
    return [
        Issue("error", "/".join(str(p) for p in e.absolute_path) or "(root)", f"schema: {e.message}")
        for e in sorted(validator.iter_errors(data), key=lambda e: list(map(str, e.absolute_path)))
    ]


def scope_issues(data: Any, exclude: list[str]) -> list[Issue]:
    """Errors for excluded topics anywhere in `data`, except the scope list itself and exact quotes."""
    if not exclude:
        return []
    try:
        pattern = re.compile(r"\b(?:" + "|".join(f"(?:{term})" for term in exclude) + r")\b", re.IGNORECASE)
    except re.error as e:
        return [Issue("error", "scope.exclude", f"not a valid regular expression: {e}")]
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
            if k not in UNSCANNED_KEYS:
                yield from _strings(v, f"{where}.{k}" if where else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _strings(v, f"{where}[{i}]")


def normalize(text: str) -> str:
    """Collapse runs of whitespace, so a quote can wrap differently from the passage."""
    return " ".join(text.split())


def load_extract(root: Path, relative: str) -> dict[str, Any] | None:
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


def find_root(path: Path) -> Path:
    for parent in [path.resolve().parent, *path.resolve().parents]:
        if (parent / "pyproject.toml").is_file():
            return parent
    return Path.cwd()
