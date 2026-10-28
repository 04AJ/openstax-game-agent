"""Shared fixtures. `world` is a small copy of the repo built from the skills' own examples."""

import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONCEPTS = "packs/concepts/bio2e-12-2.concepts.json"
EXTRACT = "content/extracted/bio2e-12-2.json"
ADAPTER_EXAMPLES = ROOT / "skills/adapter-writer/examples"
GAME_EXAMPLES = ROOT / "skills/game-builder/examples"
KEEP = ("incomplete-dominance", "haploid-inheritance")  # the concepts the example adapter and game use


def cut_concept_map(data: dict, keep=KEEP) -> dict:
    """The concept map reduced to `keep`, still valid: prerequisites cleared, every objective covered."""
    data["concepts"] = [c for c in data["concepts"] if c["id"] in keep]
    data["misconceptions"] = [m for m in data["misconceptions"] if m["concept"] in keep]
    for concept in data["concepts"]:
        concept["prerequisites"] = []
    data["concepts"][0]["objectives"] = list(range(len(data["learning_objectives"])))
    return data


class World:
    def __init__(self, root: Path):
        self.root = root
        self.concepts = root / CONCEPTS
        self.registry = root / "packs/adapters/bio2e/registry.json"
        self.adapter = root / "packs/adapters/bio2e/incomplete_dominance.py"
        self.design = root / "packs/designs/snapdragon-litters.design.json"
        self.game = root / "games/snapdragon-litters/game.json"

    def read(self, path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))

    def write(self, path: Path, data: dict) -> None:
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")


@pytest.fixture
def world(tmp_path) -> World:
    w = World(tmp_path)
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / EXTRACT).parent.mkdir(parents=True)
    shutil.copy(ROOT / EXTRACT, tmp_path / EXTRACT)
    w.concepts.parent.mkdir(parents=True)
    w.write(w.concepts, cut_concept_map(json.loads((ROOT / CONCEPTS).read_text(encoding="utf-8"))))
    w.registry.parent.mkdir(parents=True)
    shutil.copy(ADAPTER_EXAMPLES / "registry.json", w.registry)
    shutil.copy(ADAPTER_EXAMPLES / "incomplete_dominance.py", w.adapter)
    w.design.parent.mkdir(parents=True)
    shutil.copy(GAME_EXAMPLES / "snapdragon-litters.design.json", w.design)
    shutil.copytree(GAME_EXAMPLES / "snapdragon-litters", w.game.parent)
    return w
