"""Validate concept maps.

Checks, in order:
    schema       the file matches core/schema
    provenance   every cited passage ID exists in the extract the file names
    structure    ids, objectives, prerequisites, and misconception references are consistent
    answers      every textbook claim and misconception signature is rerun through an adapter
    scope        no out-of-section topics (dihybrid, epistasis, ...) appear in the text

The answers check needs an AdapterProvider (core/adapters.py). Without one, those checks
are reported as a warning that they were not run; everything else still runs.

Errors make a file invalid; warnings flag things a reviewer should look at.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator

from jsonschema import Draft202012Validator

from core.adapters import AdapterError, AdapterProvider
from core.schema import load_schema

OUT_OF_SCOPE = re.compile(
    r"\b(dihybrid|epista\w*|independent assortment|recombina\w*|crossing over|(?<!-)linked genes|gene linkage|pedigree chart)\b",
    re.IGNORECASE,
)
PLACEHOLDERS = {"gene", "parent1", "parent2", "phenotype", "sex"}
CHECK_FIELDS = {"passage", "expect"}  # textbook-check keys that are not adapter inputs
SIGNATURE_FIELDS = {"field", "wrong_answer"}  # signature keys that are not adapter inputs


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


def validate_file(
    path: str | Path, root: str | Path | None = None, adapters: AdapterProvider | None = None
) -> list[Issue]:
    """Validate a concept map file."""
    path = Path(path)
    root = Path(root) if root else _find_root(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if "concepts" in data and isinstance(data["concepts"], list):
        return validate_concepts(data, root, adapters)
    return [Issue("error", str(path), "not a concept map")]


def validate_concepts(data: dict[str, Any], root: Path, adapters: AdapterProvider | None = None) -> list[Issue]:
    issues = _schema_issues(data, "concepts")
    if issues:
        return issues
    issues += _check_concepts(data, root, adapters)
    return issues


# --------------------------------------------------------------------------- concept map


def _check_concepts(data: dict[str, Any], root: Path, adapters: AdapterProvider | None) -> list[Issue]:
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
    by_id = {c["id"]: c for c in concepts}
    covered_objectives: set[int] = set()
    cited: set[str] = set()
    available = adapters.list() if adapters is not None else None
    not_run = {"checks": 0, "signatures": 0, "adapters": set()}  # adapter runs skipped without a provider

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

        name = concept["adapter"]
        if name is None:
            warn(where, f"no adapter, so no game can use it: {concept['unsupported_reason']}")
            continue

        _duplicates([t["id"] for t in concept["problem_templates"]], f"{where}.problem_templates", err)
        for j, template in enumerate(concept["problem_templates"]):
            unknown = set(re.findall(r"\{(\w+)\}", template["prompt"])) - PLACEHOLDERS
            if unknown:
                err(f"{where}.problem_templates[{j}].prompt", f"unknown placeholders {sorted(unknown)}")
        for j, check in enumerate(concept["textbook_checks"]):
            if check["passage"] not in concept["passages"]:
                err(f"{where}.textbook_checks[{j}].passage", f"{check['passage']!r} is not one of the concept's passages")

        if available is None:
            covered_objectives.update(concept["objectives"])
            not_run["checks"] += len(concept["textbook_checks"])
            not_run["adapters"].add(name)
            continue
        info = available.get(name)
        if info is None:
            err(f"{where}.adapter", f"unknown adapter {name!r}; adapters are {sorted(available)}")
            continue
        covered_objectives.update(concept["objectives"])

        for j, template in enumerate(concept["problem_templates"]):
            if template["ask"] not in info.asks:
                err(f"{where}.problem_templates[{j}].ask", f"{template['ask']!r} cannot be answered by adapter {name!r}")

        for j, check in enumerate(concept["textbook_checks"]):
            cwhere = f"{where}.textbook_checks[{j}]"
            output = _run_check(adapters, name, _inputs(check, CHECK_FIELDS), cwhere, err)
            if output is None:
                continue
            for field, expected in check["expect"].items():
                found, actual = get_path(output, field)
                if not found:
                    err(f"{cwhere}.expect.{field}", "not in the adapter output")
                elif not same_value(actual, expected):
                    err(f"{cwhere}.expect.{field}", f"textbook says {expected!r}, adapter computes {actual!r}")

    for n, objective in enumerate(data["learning_objectives"]):
        if n not in covered_objectives:
            err("learning_objectives", f"objective {n} has no concept with an adapter: {objective!r}")

    for cycle_start in _prerequisite_cycles(by_id):
        err(f"concepts({cycle_start})", "prerequisites form a cycle")

    misconception_ids = [m["id"] for m in data["misconceptions"]]
    _duplicates(misconception_ids, "misconceptions", err)
    for i, misconception in enumerate(data["misconceptions"]):
        where = f"misconceptions[{i}]({misconception['id']})"
        cited.update(misconception["passages"])
        for pid in misconception["passages"]:
            if pid not in passages:
                err(f"{where}.passages", f"unknown passage {pid!r}")
        concept = by_id.get(misconception["concept"])
        if concept is None:
            err(f"{where}.concept", f"unknown concept {misconception['concept']!r}")
            continue
        signature = misconception.get("signature")
        if signature is None:
            continue
        if concept["adapter"] is None:
            err(f"{where}.signature", "the concept has no adapter to check the signature against")
            continue
        if available is None:
            not_run["signatures"] += 1
            continue
        if concept["adapter"] not in available:
            continue  # already reported on the concept
        output = _run_check(adapters, concept["adapter"], _inputs(signature, SIGNATURE_FIELDS), f"{where}.signature", err)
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
        warn("concepts", f"body paragraph {pid} is not cited by any concept or misconception")

    if not_run["checks"] or not_run["signatures"]:
        warn(
            "concepts",
            f"{not_run['checks']} textbook checks and {not_run['signatures']} misconception signatures were not run: "
            f"no adapter provider for {sorted(not_run['adapters'])}",
        )

    issues += _scope_issues(data)
    return issues


def _inputs(entry: dict[str, Any], skip: set[str]) -> dict[str, Any]:
    return {k: v for k, v in entry.items() if k not in skip}


def _run_check(adapters: AdapterProvider, name: str, inputs: dict[str, Any], where: str, err) -> dict[str, Any] | None:
    try:
        return adapters.run(name, inputs)
    except AdapterError as e:
        err(where, f"adapter {name!r} failed: {e}")
        return None


# --------------------------------------------------------------------------- helpers


def _schema_issues(data: Any, schema: str) -> list[Issue]:
    validator = Draft202012Validator(load_schema(schema))
    return [
        Issue("error", "/".join(str(p) for p in e.absolute_path) or "(root)", f"schema: {e.message}")
        for e in sorted(validator.iter_errors(data), key=lambda e: list(map(str, e.absolute_path)))
    ]


def _scope_issues(data: Any) -> list[Issue]:
    return [
        Issue("error", where, f"out of scope for this section: {match.group(0)!r}")
        for where, text in _strings(data, "")
        for match in [OUT_OF_SCOPE.search(text)]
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


def same_value(actual: Any, expected: Any) -> bool:
    """Equality, treating ratio lists [[label, n], ...] as unordered."""
    if _is_ratio(actual) and _is_ratio(expected):
        return dict(map(tuple, actual)) == dict(map(tuple, expected))
    return actual == expected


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
