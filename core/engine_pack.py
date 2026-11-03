"""Packs for generated engines: loading, and the checks every engine's pack must pass.

A generated engine's pack is a directory like a library pack version: pack.json (following
the engine's own pack.schema.json plus the common envelope below), concepts.json (the
section's concept map), and extract.json. `load_engine_pack` reads it into an EnginePack,
which is what the engine's Game and validate_pack receive, so engines never parse files.

Checks every pack gets, whatever the engine (`generic_pack_issues`):

    envelope     schema_version, game, pack_id, title, section, concepts, source, license
    schema       the engine's pack.schema.json
    provenance   every "passage", "passages", and "citations" value is a passage id in the
                 extract; every "concept" names a concept (and, in a pack made from a v0.1/v0.2
                 concept map, every "misconception" names one);
                 every "fact" (or "facts" entry) names a textbook fact in the concept map
    scope        no out-of-section terms anywhere (the concept map's out_of_scope terms)

The engine's own validate_pack adds what only it knows (references between its parts,
whether the game can be won). Both run before a pack is stored in the library.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator

from jsonschema import Draft202012Validator

from core.facts import FactBook
from core.validation import scope_pattern, scope_topics

ENVELOPE = {
    "type": "object",
    "required": ["schema_version", "game", "pack_id", "title", "section", "concepts", "source", "license"],
    "properties": {
        "schema_version": {"const": "0.1"},
        "game": {"type": "string", "pattern": "^[a-z0-9]+(-[a-z0-9]+)*$"},
        "pack_id": {"type": "string"},
        "title": {"type": "string", "minLength": 1},
        "section": {"type": "string", "pattern": "^[0-9]+\\.[0-9]+$"},
        "concepts": {"type": "string"},
        "source": {"type": "object", "required": ["extract", "commit"]},
        "license": {"type": "object", "required": ["name", "url", "attribution"]},
    },
}


@dataclass(frozen=True)
class EnginePack:
    """A loaded pack: what a generated engine's Game and validate_pack work with."""

    data: dict[str, Any]  # pack.json
    concepts: dict[str, dict[str, Any]]  # concept id -> concept
    misconceptions: dict[str, dict[str, Any]]  # a v0.1/v0.2 concept map's misconceptions, by id (v0.3 has none)
    passages: dict[str, dict[str, Any]]  # passage id -> extract passage
    section: dict[str, str]  # {"number", "title"}
    scope: re.Pattern[str]  # out-of-scope terms
    out_of_scope_topics: tuple[str, ...]
    root: Path | None = None  # the pack directory it was loaded from
    facts: FactBook = field(default_factory=lambda: FactBook({}))  # the concept map's textbook facts

    def allowed_passages(self, concepts: Iterable[str] = (), misconceptions: Iterable[str] = (), passages: Iterable[str] = ()) -> frozenset[str]:
        """Passage ids an explanation may cite: these concepts' passages, plus any given (and, for engines
        made before v0.3 concept maps, these misconceptions' passages)."""
        ids = set(passages)
        for concept_id in concepts:
            ids.update(self.concepts[concept_id]["passages"])
        for misconception_id in misconceptions:
            if misconception_id in self.misconceptions:
                ids.update(self.misconceptions[misconception_id]["passages"])
        return frozenset(ids)


def load_engine_pack(pack_dir: str | Path) -> EnginePack:
    folder = Path(pack_dir)
    data = _read(folder / "pack.json")
    concepts = _read(folder / data["concepts"])
    extract = _read(folder / data["source"]["extract"])
    return EnginePack(
        data=data,
        concepts={c["id"]: c for c in concepts["concepts"]},
        misconceptions={m["id"]: m for m in concepts.get("misconceptions", [])},
        passages={p["id"]: p for p in extract["passages"]},
        section=dict(concepts["section"]),
        scope=scope_pattern(concepts),
        out_of_scope_topics=scope_topics(concepts),
        root=folder.resolve(),
        facts=FactBook(concepts),
    )


def generic_pack_issues(pack: dict[str, Any], concepts: dict[str, Any], extract: dict[str, Any], schema: dict[str, Any], engine_id: str) -> list[str]:
    """Every problem with a generated engine's pack that does not need the engine to find. [] = fine."""
    problems = [f"envelope: {_where(e)}{e.message}" for e in Draft202012Validator(ENVELOPE).iter_errors(pack)]
    problems += [f"schema: {_where(e)}{e.message}" for e in Draft202012Validator(schema).iter_errors(pack)]
    if pack.get("game") != engine_id:
        problems.append(f"game is {pack.get('game')!r}, but this engine is {engine_id!r}")
    if pack.get("section") != concepts["section"]["number"]:
        problems.append(f"section is {pack.get('section')!r}, but the concept map is section {concepts['section']['number']}")
    passage_ids = {p["id"] for p in extract["passages"]}
    concept_ids = {c["id"] for c in concepts["concepts"]}
    misconception_ids = {m["id"] for m in concepts.get("misconceptions", [])}
    fact_ids = {f["id"] for f in concepts.get("facts", [])}
    for where, key, value in _keyed(pack):
        if key in ("passage", "passages", "citations"):
            for pid in value if isinstance(value, list) else [value]:
                if pid not in passage_ids:
                    problems.append(f"{where}: {pid!r} is not a passage id in the extract")
        elif key == "concept" and isinstance(value, str) and value not in concept_ids:
            problems.append(f"{where}: unknown concept {value!r}")
        elif key == "misconception" and isinstance(value, str) and value not in misconception_ids:
            problems.append(f"{where}: unknown misconception {value!r}")
        elif key in ("fact", "facts"):
            for fid in value if isinstance(value, list) else [value]:
                if isinstance(fid, str) and fid not in fact_ids:
                    problems.append(f"{where}: unknown fact {fid!r}")
    scope = scope_pattern(concepts)
    for where, text in _strings({k: v for k, v in pack.items() if k != "license"}):
        match = scope.search(text)
        if match:
            problems.append(f"{where}: out of scope for this section: {match.group(0)!r}")
    return problems


def _keyed(value: Any, where: str = "") -> Iterator[tuple[str, str, Any]]:
    if isinstance(value, dict):
        for k, v in value.items():
            path = f"{where}.{k}" if where else k
            yield path, k, v
            yield from _keyed(v, path)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _keyed(v, f"{where}[{i}]")


def _strings(value: Any, where: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, f"{where}.{k}" if where else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _strings(v, f"{where}[{i}]")


def _where(error: Any) -> str:
    path = "/".join(str(p) for p in error.absolute_path)
    return f"{path}: " if path else ""


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
