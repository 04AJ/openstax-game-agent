"""The gate a generated adapter must pass before any game uses it, and validation of a registry.

For each adapter in packs/adapters/<book>/registry.json (core/runtime):
    code         its file passes core.runtime.scan_source
    name         no hand-written calculator already has an operation by that name
    use          every concept it lists names it as `adapter` or `needs_adapter`
    answers      it reproduces every textbook check of those concepts (within a check's
                 tolerance, if the book's result is approximate)
    determinism  two runs on the same inputs give the same result, so a simulating adapter
                 must seed its randomness
    computed     the code doesn't contain the book's answers as literals (a lookup table keyed
                 by the checks' inputs is not a calculation)
    evidence     at least one textbook check exists; otherwise nothing the book states verifies it
    approval     unapproved adapters are reported, since they are never served to students

`gate_problems` runs the per-adapter part on its own, for the pipeline's adapter-writer
(core/pipeline/adapter_writer.py), before anything is written to the registry.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any, Iterable

from core import calculators
from core.adapters import AdapterError
from core.calculators import CalculatorError
from core.runtime import run_file, scan_source

from .validate import Issue, _schema_issues, check_inputs, compare_expected


def gate_problems(code_path: Path, name: str, uses: Iterable[tuple[str, dict[str, Any]]]) -> list[str]:
    """Every reason the adapter in `code_path` may not serve these concepts; [] = it passes the gate.

    `uses` is (where, concept) for each concept the adapter serves; `where` prefixes its problems."""
    if not code_path.is_file():
        return [f"{code_path.name} is missing"]
    source = code_path.read_text(encoding="utf-8")
    problems = scan_source(source)
    if problems:
        return problems
    try:
        calculator, _ = calculators.operation(name)
        if calculator.name != "generated":
            problems.append(f"{name!r} is already an operation of the {calculator.name} calculator: choose another name")
    except CalculatorError:
        pass

    checks = 0
    expected_values: list[Any] = []
    for where, concept in uses:
        if name not in (concept.get("adapter"), concept.get("needs_adapter")):
            problems.append(f"{where}: concept {concept['id']!r} neither uses nor needs adapter {name!r}")
            continue
        for k, check in enumerate(concept.get("textbook_checks", [])):
            checks += 1
            cwhere = f"{where}({concept['id']}).textbook_checks[{k}]"
            expected_values += list(check["expect"].values())
            inputs = check_inputs(check)
            try:
                first = run_file(code_path, inputs)
                second = run_file(code_path, inputs)
            except AdapterError as e:
                problems.append(f"{cwhere}: adapter {name!r} failed: {e}")
                continue
            compare_expected(first, check, cwhere, lambda w, m: problems.append(f"{w}: {m}"))
            if first != second:
                problems.append(f"{cwhere}: two runs on the same inputs gave different results; seed the adapter's randomness")
    if checks == 0:
        problems.append(f"adapter {name!r}: no textbook checks, so nothing the book states verifies it")
    problems += lookup_problems(source, expected_values)
    return problems


def lookup_problems(source: str, expected: list[Any]) -> list[str]:
    """The book's answers written into the code as literals: a lookup table, not a calculation.

    Flags a list, tuple or dict literal equal to a stated result, and a string literal equal to
    a stated number-like result ("9/16", "9:3:3:1", "75%"). Labels and small integers are fine."""
    wanted = [v for v in expected if _telling(v)]
    if not wanted:
        return []
    problems = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.List, ast.Tuple, ast.Dict, ast.Constant)):
            continue
        try:
            value = ast.literal_eval(node)
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            continue
        if isinstance(value, tuple):
            value = list(value)
        for stated in wanted:
            if _same_literal(value, stated):
                problems.append(
                    f"line {node.lineno}: the code contains the textbook's answer {stated!r} as a literal; "
                    "compute it from the inputs instead of looking it up"
                )
                break
    return problems


def _telling(value: Any) -> bool:
    """A stated result specific enough that finding it as a literal means it was copied in."""
    if isinstance(value, str):
        return len(value) >= 3 and any(c.isdigit() for c in value) and any(c in value for c in "/:%.")
    if isinstance(value, (list, dict)):
        return len(value) > 0
    return False


def _same_literal(value: Any, stated: Any) -> bool:
    if isinstance(stated, str):
        return value == stated
    def norm(v: Any) -> Any:
        return json.loads(json.dumps(v, sort_keys=True, default=str))
    try:
        if norm(value) == norm(stated):
            return True
    except (TypeError, ValueError):
        return False
    pairs = lambda v: isinstance(v, list) and all(isinstance(p, list) and len(p) == 2 for p in v)  # noqa: E731
    if pairs(norm(value)) and pairs(norm(stated)):  # a ratio, in any order
        return sorted(map(json.dumps, norm(value))) == sorted(map(json.dumps, norm(stated)))
    return False


# --------------------------------------------------------------------------- a whole registry


def validate_registry(data: dict[str, Any], root: Path, path: Path) -> list[Issue]:
    issues = _schema_issues(data, "adapters")
    if issues:
        return issues
    err = lambda where, msg: issues.append(Issue("error", where, msg))  # noqa: E731
    warn = lambda where, msg: issues.append(Issue("warning", where, msg))  # noqa: E731

    names = [a["name"] for a in data["adapters"]]
    for name in sorted({n for n in names if names.count(n) > 1}):
        err("adapters", f"duplicate adapter {name!r}")
    maps: dict[str, dict[str, Any] | None] = {}

    for i, entry in enumerate(data["adapters"]):
        name = entry["name"]
        where = f"adapters[{i}]({name})"
        if entry["file"] != f"{name}.py":
            warn(f"{where}.file", f"expected {name}.py")
        uses = []
        for j, use in enumerate(entry["used_by"]):
            uwhere = f"{where}.used_by[{j}]"
            if use["concept_map"] not in maps:
                file = root / use["concept_map"]
                maps[use["concept_map"]] = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else None
            concept_map = maps[use["concept_map"]]
            if concept_map is None:
                err(uwhere, f"concept map not found: {use['concept_map']}")
                continue
            concept = next((c for c in concept_map.get("concepts", []) if c["id"] == use["concept"]), None)
            if concept is None:
                err(uwhere, f"no concept {use['concept']!r} in {use['concept_map']}")
                continue
            uses.append((uwhere, concept))
        if not uses:
            continue
        for problem in gate_problems(path.parent / entry["file"], name, uses):
            where_, sep, message = problem.partition(": ")
            if sep and where_.startswith(where):
                err(where_, message)
            else:
                err(where, problem)
        if not entry["approved"]:
            warn(where, "not yet approved, so it is never served to students")
        elif not entry.get("approved_by"):
            warn(where, "approved, but approved_by doesn't say who reviewed it")
    return issues
