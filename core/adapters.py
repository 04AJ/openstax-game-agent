"""The adapter interface for generated adapters: Python files the adapter-writer agent writes.

A generated adapter computes a concept's answers when no hand-written calculator does
(core/calculators). Its provider is core.runtime.RuntimeProvider, over one book's
packs/adapters/<book>/registry.json; core/calculators/generated.py turns those adapters into
calculator operations, so validation, engines and the pipeline use them like any other.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Protocol


class AdapterError(ValueError):
    """An adapter could not run on these inputs."""


@dataclass(frozen=True)
class AdapterInfo:
    name: str
    description: str
    asks: tuple[str, ...]  # problem-template `ask` values this adapter can answer
    inputs: tuple[str, ...] = ()  # input names it reads, for documentation and the game SDK


class AdapterProvider(Protocol):
    def list(self) -> Mapping[str, AdapterInfo]:
        """Every adapter this provider can run, by name."""
        ...

    def run(self, name: str, inputs: Mapping[str, Any]) -> dict[str, Any]:
        """Run one adapter and return a JSON-ready result. Raises AdapterError on bad inputs."""
        ...
