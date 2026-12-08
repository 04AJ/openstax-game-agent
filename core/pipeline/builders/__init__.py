"""The pack builder: (llm, concepts, extract, request, engine_dir) -> BuildResult.

Every engine is generated, and one builder serves them all: it reads the engine's own files
(engine_dir), so an engine needs no registration.
"""

from __future__ import annotations

from .base import BuildError, BuildResult, pack_envelope
from .generated import build_generated_pack

__all__ = ["BuildError", "BuildResult", "build_generated_pack", "pack_envelope"]
