"""Calculators: optional plugins that compute answers a section's facts can't state directly.

The textbook is the ground truth (core/facts.py). Some content is better computed than quoted,
like every outcome of a Punnett cross, so a concept may name a calculator operation as its
`adapter`. A calculator is trusted only because validation reruns it against results the
textbook itself states (`textbook_checks`).

Each plugin declares its operations. An operation has an instructor-facing `label` and a
`signal`, a regular expression for the phrases that show a section teaches it (the book index
counts them). Operation names are unique across plugins, so concept maps name them bare
("monohybrid_cross"); "genetics.monohybrid_cross" works too.

    operation("monohybrid_cross")            -> (plugin, Operation)
    run("monohybrid_cross", {...})           -> the plugin's JSON-ready result
    operations(), labels(), signals(), describe()

genetics (core/calculators/genetics.py, wrapping core/genetics) is the first plugin; Punnett Duel
and the genetics games use it. Nothing outside a plugin and the engines built on it should import its package.

generated (core/calculators/generated.py) holds the adapters Claude wrote for concepts no plugin
computes (packs/adapters/<book>/), each kept only if it reproduces every textbook check. Running
one a person hasn't approved needs `allow_unapproved()`, which validation and the pipeline use.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator, Protocol


class CalculatorError(ValueError):
    """An unknown operation, or inputs the operation can't compute."""


@dataclass(frozen=True)
class Operation:
    name: str
    calculator: str
    label: str  # how an instructor would name what it computes
    description: str  # what it computes, for prompts
    signal: str  # regex for phrases that show a section teaches it


class Calculator(Protocol):
    name: str
    description: str
    operations: dict[str, Operation]

    def run(self, operation: str, inputs: dict[str, Any]) -> dict[str, Any]:
        """The operation's result for `inputs`. Raises CalculatorError."""

    def concept_issues(self, operation: str, concept: dict[str, Any]) -> Iterator[tuple[str, str]]:
        """(field, problem) for a concept map concept that names this operation (e.g. its
        example and problem templates must fit the operation)."""

    def describe(self) -> list[dict[str, Any]]:
        """Every operation and its inputs and outputs, JSON-ready, for prompts."""


REGISTRY: dict[str, Calculator] = {}


def register(calculator: Calculator) -> Calculator:
    clashes = sorted(set(calculator.operations) & {name for c in REGISTRY.values() for name in c.operations})
    if clashes and calculator.name not in REGISTRY:
        raise CalculatorError(f"operations {clashes} already belong to another calculator")
    REGISTRY[calculator.name] = calculator
    return calculator


def operation(name: str) -> tuple[Calculator, Operation]:
    """The plugin and operation for a bare ("monohybrid_cross") or qualified ("genetics.monohybrid_cross") name."""
    plugin_name, _, bare = name.rpartition(".")
    for calculator in REGISTRY.values():
        if (not plugin_name or plugin_name == calculator.name) and bare in calculator.operations:
            return calculator, calculator.operations[bare]
    raise CalculatorError(f"unknown calculator operation {name!r}; operations are {sorted(operations())}")


def run(name: str, inputs: dict[str, Any]) -> dict[str, Any]:
    calculator, op = operation(name)
    return calculator.run(op.name, inputs)


def operations() -> dict[str, Operation]:
    return {name: op for c in REGISTRY.values() for name, op in c.operations.items()}


def labels() -> dict[str, str]:
    return {name: op.label for name, op in operations().items()}


def signals() -> dict[str, str]:
    return {name: op.signal for name, op in operations().items()}


def describe() -> list[dict[str, Any]]:
    """Every plugin and its operations, for prompts."""
    return [{"calculator": c.name, "description": c.description, "operations": c.describe()} for c in REGISTRY.values()]


from . import genetics as _genetics  # noqa: E402  (registers the built-in plugin)
from . import generated as _generated  # noqa: E402  (registers generated adapters, after the hand-written plugins)
from .generated import allow_unapproved  # noqa: E402

__all__ = ["REGISTRY", "allow_unapproved", "Calculator", "CalculatorError", "Operation", "describe", "labels", "operation", "operations", "register", "run", "signals"]
