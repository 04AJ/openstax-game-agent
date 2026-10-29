"""Validate an adapter registry: the gate a generated adapter must pass before any game uses it.

For each adapter in packs/adapters/<book>/registry.json:
    code         its file passes core.runtime.scan_source
    use          every concept it lists names it as `adapter` or `needs_adapter`
    answers      it reproduces every textbook check of those concepts (within a check's
                 tolerance, if the book's result is approximate)
    determinism  running it twice on the same inputs gives the same result, so a simulating
                 adapter must seed its randomness
    evidence     at least one textbook check exists; otherwise nothing the book states verifies it
    approval     unapproved adapters are reported, since they are never served to students
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.adapters import AdapterError
from core.runtime import RuntimeProvider

from .validate import CHECK_FIELDS, Issue, adapter_inputs, check_expected, schema_issues


def validate_registry(data: dict[str, Any], root: Path, path: Path) -> list[Issue]:
    issues = schema_issues(data, "adapters")
    if issues:
        return issues
    err = lambda where, msg: issues.append(Issue("error", where, msg))  # noqa: E731
    warn = lambda where, msg: issues.append(Issue("warning", where, msg))  # noqa: E731

    names = [a["name"] for a in data["adapters"]]
    for name in {n for n in names if names.count(n) > 1}:
        err("adapters", f"duplicate adapter {name!r}")
    provider = RuntimeProvider(path.parent, include_unapproved=True)

    for i, entry in enumerate(data["adapters"]):
        name = entry["name"]
        where = f"adapters[{i}]({name})"
        problems = provider.problems(name)
        for problem in problems:
            err(f"{where}.file", problem)
        if problems:
            continue

        checks = 0
        for j, use in enumerate(entry["used_by"]):
            uwhere = f"{where}.used_by[{j}]"
            concept_map = _load(root / use["concept_map"])
            if concept_map is None:
                err(uwhere, f"concept map not found: {use['concept_map']}")
                continue
            concept = next((c for c in concept_map.get("concepts", []) if c["id"] == use["concept"]), None)
            if concept is None:
                err(uwhere, f"no concept {use['concept']!r} in {use['concept_map']}")
                continue
            if name not in (concept.get("adapter"), concept.get("needs_adapter")):
                err(uwhere, f"concept {concept['id']!r} neither uses nor needs adapter {name!r}")
                continue
            for k, check in enumerate(concept.get("textbook_checks", [])):
                checks += 1
                cwhere = f"{uwhere}({concept['id']}).textbook_checks[{k}]"
                check_expected(provider, name, check, cwhere, err)
                if not _deterministic(provider, name, adapter_inputs(check, CHECK_FIELDS)):
                    err(cwhere, "two runs on the same inputs gave different results; seed the adapter's randomness")

        if checks == 0:
            err(where, "no textbook checks: nothing the book states verifies this adapter")
        if not entry["approved"]:
            warn(where, "not yet approved, so it is never served to students")
    return issues


def _deterministic(provider: RuntimeProvider, name: str, inputs: dict[str, Any]) -> bool:
    """Whether two runs agree. Failures are reported by check_expected, so they count as agreeing here."""
    try:
        return provider.run(name, inputs) == provider.run(name, inputs)
    except AdapterError:
        return True


def _load(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
