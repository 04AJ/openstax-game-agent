"""JSON Schemas for concept maps, adapter registries, game designs, Founders packs, opponent explanations, game settings, game data, and generation requests."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

SCHEMA_DIR = Path(__file__).parent
SCHEMAS = ("concepts", "adapters", "game-design", "founders-pack", "explanation", "game-settings", "game-data", "generation-request")


@cache
def load_schema(name: str) -> dict[str, Any]:
    if name not in SCHEMAS:
        raise ValueError(f"unknown schema {name!r}; schemas are {list(SCHEMAS)}")
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
