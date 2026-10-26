"""Pack builders, one per engine: (llm, concepts, extract, request) -> BuildResult.

New engines register a builder here (generated engines bring their own in step 9).
"""

from __future__ import annotations

from typing import Callable

from .base import BuildError, BuildResult
from .founders import build_founders_pack

Builder = Callable[..., BuildResult]

BUILDERS: dict[str, Builder] = {"founders": build_founders_pack}


def get_builder(engine_id: str) -> Builder:
    try:
        return BUILDERS[engine_id]
    except KeyError:
        raise BuildError(f"no pack builder for engine {engine_id!r}") from None


__all__ = ["BUILDERS", "BuildError", "BuildResult", "get_builder"]
