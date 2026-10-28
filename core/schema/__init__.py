"""JSON Schemas for the pipeline's files: concept maps, adapter registries, game designs, games, and explanations."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

SCHEMA_DIR = Path(__file__).parent
SCHEMAS = ("concepts", "adapters", "game-design", "game", "explanation")


@cache
def load_schema(name: str) -> dict[str, Any]:
    if name not in SCHEMAS:
        raise ValueError(f"unknown schema {name!r}; schemas are {list(SCHEMAS)}")
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
