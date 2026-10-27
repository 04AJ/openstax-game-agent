"""What every pack builder returns or raises, and the envelope every pack shares."""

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


def used_concepts(pack: dict[str, Any]) -> set[str]:
    """Every "concept" value anywhere in the pack."""
    used: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                if k == "concept" and isinstance(v, str):
                    used.add(v)
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk(pack)
    return used


def used_facts(pack: dict[str, Any]) -> set[str]:
    """Every "fact" value (and "facts" entry) anywhere in the pack."""
    used: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                if k in ("fact", "facts"):
                    used.update(x for x in (v if isinstance(v, list) else [v]) if isinstance(x, str))
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk(pack)
    return used


def selection_problems(pack: dict[str, Any], selected: list[str], concepts: dict[str, Any] | None = None) -> list[str]:
    """A problem if any "concept" anywhere in the pack is not one of the selected concepts, or (given
    the concept map) any "fact" belongs to a concept that was not selected."""
    extra = sorted(used_concepts(pack) - set(selected))
    problems = [f"the pack uses concepts that were not selected: {extra}; use only {selected}"] if extra else []
    if concepts is not None:
        owner = {f["id"]: f["concept"] for f in concepts.get("facts", [])}
        outside = sorted(f for f in used_facts(pack) if f in owner and owner[f] not in selected)
        if outside:
            problems.append(f"the pack uses facts of concepts that were not selected: {outside}; use only facts of {selected}")
    return problems


def pack_envelope(concepts: dict[str, Any], request: dict[str, Any], engine_id: str) -> dict[str, Any]:
    """The fields every pack has, filled from the concept map and the request (paths relative to the pack dir)."""
    return {
        "schema_version": "0.1",
        "game": engine_id,
        "pack_id": f"{engine_id}/{request['game_id']}",
        "title": request["title"],
        "section": concepts["section"]["number"],
        "concepts": "concepts.json",
        "source": dict(concepts["source"]),
        "license": {**concepts["license"], "attribution": concepts["license"]["attribution"].replace("this concept map", "this pack")},
    }
