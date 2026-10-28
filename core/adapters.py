"""The adapter interface: how validation runs a concept's calculations without knowing the subject.

A concept map names an adapter for each calculation concept, and gives textbook checks
(results the book states) and misconception signatures (wrong answers) as adapter
inputs. Validation reruns those through an AdapterProvider, so `core/` never imports
subject code. The planned provider is core/runtime, backed by the adapters the
adapter-writer skill generates into packs/adapters/<book>/.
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
