"""Load a validated Founders pack, plus the concept map and passages it cites."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.facts import FactBook
from core.genetics import Gene, load_gene
from core.validation import errors, scope_pattern, scope_topics, validate_file

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PACK = ROOT / "packs/founders/bio2e-12-2.json"


class PackError(ValueError):
    """The pack failed validation; the server refuses to load it."""


@dataclass(frozen=True)
class Habitat:
    id: str
    name: str
    description: str
    tier: int
    concept: str
    gene: str
    required_phenotype: str
    resource: str
    passages: tuple[str, ...]
    opponent_targets: tuple[str, ...]
    onset_turns: int | None


@dataclass(frozen=True)
class FoundersPack:
    data: dict[str, Any]
    genes: dict[str, Gene]
    habitats: dict[str, Habitat]
    hexes: dict[str, dict[str, Any]]
    concepts: dict[str, dict[str, Any]]
    misconceptions: dict[str, dict[str, Any]]
    passages: dict[str, dict[str, Any]]
    section: dict[str, str]  # {"number", "title"} from the concept map
    scope: re.Pattern[str]  # out-of-scope terms (core.validation.scope_pattern)
    out_of_scope_topics: tuple[str, ...]
    facts: FactBook = field(default_factory=lambda: FactBook({}))  # the concept map's textbook facts

    @property
    def harbors(self) -> dict[str, str]:
        return self.data["map"]["harbors"]

    @property
    def tiers(self) -> list[dict[str, int]]:
        return sorted(self.data["tiers"], key=lambda t: t["tier"])

    def habitat_at(self, hex_id: str) -> Habitat | None:
        hex_ = self.hexes.get(hex_id)
        return self.habitats.get(hex_["terrain"]) if hex_ else None

    def habitat_for_gene(self, gene_id: str) -> Habitat | None:
        return next((h for h in self.habitats.values() if h.gene == gene_id), None)

    def unlocked_tier(self, settlements: int) -> int:
        return max(t["tier"] for t in self.tiers if t["unlock_after_settlements"] <= settlements)

    def onset(self, gene_id: str) -> int | None:
        habitat = self.habitat_for_gene(gene_id)
        return habitat.onset_turns if habitat else None


def load_pack(path: str | Path = DEFAULT_PACK, root: str | Path = ROOT) -> FoundersPack:
    """Validate and load a pack. Raises PackError listing every validation error."""
    path, root = Path(path), Path(root)
    problems = errors(validate_file(path, root))
    if problems:
        raise PackError("pack failed validation:\n" + "\n".join(f"  {p}" for p in problems))

    data = json.loads(path.read_text(encoding="utf-8"))
    concepts = json.loads((root / data["concepts"]).read_text(encoding="utf-8"))
    extract = json.loads((root / data["source"]["extract"]).read_text(encoding="utf-8"))
    habitats = {
        h["id"]: Habitat(
            id=h["id"],
            name=h["name"],
            description=h.get("description", ""),
            tier=h["tier"],
            concept=h["concept"],
            gene=h["gene"],
            required_phenotype=h["required_phenotype"],
            resource=h["resource"],
            passages=tuple(h["passages"]),
            opponent_targets=tuple(h["opponent_targets"]),
            onset_turns=h.get("onset_turns"),
        )
        for h in data["habitats"]
    }
    return FoundersPack(
        data=data,
        genes={gid: load_gene(spec) for gid, spec in data["genes"].items()},
        habitats=habitats,
        hexes={h["id"]: h for h in data["map"]["hexes"]},
        concepts={c["id"]: c for c in concepts["concepts"]},
        misconceptions={m["id"]: m for m in concepts["misconceptions"]},
        passages={p["id"]: p for p in extract["passages"]},
        section=dict(concepts["section"]),
        scope=scope_pattern(concepts),
        out_of_scope_topics=scope_topics(concepts),
        facts=FactBook(concepts),
    )
