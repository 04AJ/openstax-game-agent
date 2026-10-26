"""What every pack builder returns or raises."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..llm import Attempt


class BuildError(RuntimeError):
    """The request cannot be built into a pack for this engine (raised before any model call)."""


@dataclass
class BuildResult:
    pack: dict[str, Any]
    warnings: list[str]
    attempts: list[Attempt]
    usage: dict[str, int]
