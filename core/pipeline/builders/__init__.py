"""Pack builders, one per engine: (llm, concepts, extract, request, engine_dir=None) -> BuildResult.

Built-in engines register a builder here. Every generated engine shares one builder that
reads the engine's own files (engine_dir), so it needs no registration.
"""

from __future__ import annotations

from typing import Callable

from .base import BuildError, BuildResult, pack_envelope
from .founders import build_founders_pack
from .generated import build_generated_pack

Builder = Callable[..., BuildResult]

BUILDERS: dict[str, Builder] = {"founders": build_founders_pack}


def get_builder(engine_id: str, generated: bool = False) -> Builder:
    """The builder for a built-in engine, or the generated-engine builder when `generated`."""
    if generated:
        return build_generated_pack
    try:
        return BUILDERS[engine_id]
    except KeyError:
        raise BuildError(f"no pack builder for engine {engine_id!r}") from None


__all__ = ["BUILDERS", "BuildError", "BuildResult", "build_generated_pack", "get_builder", "pack_envelope"]
