"""validate_file: validate any pipeline file, recognised from its contents."""

from __future__ import annotations

import json
from pathlib import Path

from core.adapters import AdapterProvider

from .games import validate_design, validate_game
from .registry import validate_registry
from .validate import Issue, find_root, validate_concepts


def validate_file(path: str | Path, root: str | Path | None = None, adapters: AdapterProvider | None = None) -> list[Issue]:
    """Validate a concept map, adapter registry, game design, or game manifest.

    `root` is the repo root that relative paths in the file resolve against (default:
    the nearest folder above the file with a pyproject.toml). `adapters` overrides a
    concept map's own adapters directory.
    """
    path = Path(path)
    root = Path(root) if root else find_root(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return [Issue("error", str(path), f"not valid JSON: {e}")]
    kind = data.get("kind") if isinstance(data, dict) else None
    if kind == "adapter-registry":
        return validate_registry(data, root, path)
    if kind == "game-design":
        return validate_design(data, root, path)
    if kind == "game":
        return validate_game(data, root, path)
    if isinstance(data, dict) and isinstance(data.get("concepts"), list):
        return validate_concepts(data, root, adapters)
    return [Issue("error", str(path), "not a concept map, adapter registry, game design, or game")]
