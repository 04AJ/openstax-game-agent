"""Shared fixtures.

Every test gets its own empty folder of generated adapters (OPENSTAX_ADAPTERS_DIR), so no test
reads or writes packs/adapters/bio2e/. `adapters` fills it with the adapter-writer's worked
example (§12.3's two_gene_cross), unapproved.
"""

import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "skills/adapter-writer/examples"


@pytest.fixture(autouse=True)
def _no_shipped_games(tmp_path_factory, monkeypatch):
    """Libraries in tests start with the default settings only: shipped games (games/shipped/) are
    seeded from an empty folder, so tests stay fast and see only what they put in
    (`seed_example_game` adds a reference engine's game). tests/library/test_shipped.py seeds the
    real ones."""
    monkeypatch.setenv("GAME_AGENT_SHIPPED", str(tmp_path_factory.mktemp("no-shipped-games")))


@pytest.fixture(autouse=True)
def _own_adapters_dir(tmp_path_factory, monkeypatch):
    folder = tmp_path_factory.mktemp("adapters") / "bio2e"
    folder.mkdir()
    monkeypatch.setenv("OPENSTAX_ADAPTERS_DIR", str(folder))
    return folder


class Adapters:
    """The worked example installed as a book's generated adapters."""

    def __init__(self, folder: Path):
        self.folder = folder
        self.registry = folder / "registry.json"
        self.file = folder / "two_gene_cross.py"
        self.concepts = EXAMPLE / "bio2e-12-3.concepts.json"

    def read(self) -> dict:
        return json.loads(self.registry.read_text(encoding="utf-8"))

    def write(self, data: dict) -> None:
        self.registry.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def approve(self, by: str = "a reviewer") -> None:
        data = self.read()
        for entry in data["adapters"]:
            entry.update(approved=True, approved_by=by)
        self.write(data)


@pytest.fixture
def adapters(_own_adapters_dir) -> Adapters:
    a = Adapters(_own_adapters_dir)
    shutil.copy(EXAMPLE / "two_gene_cross.py", a.file)
    registry = json.loads((EXAMPLE / "registry.json").read_text(encoding="utf-8"))
    for entry in registry["adapters"]:
        entry["used_by"] = [{**u, "concept_map": str(EXAMPLE / "bio2e-12-3.concepts.json")} for u in entry["used_by"]]
    a.write(registry)
    return a


DESIGNS = Path(__file__).resolve().parent / "fixtures/designs"


def design_response(section: str) -> dict:
    """The concept-game-mapper's answer for a new kind of game on §12.2 or §10.2: a selected design."""
    design = json.loads((DESIGNS / f"bio2e-{section.replace('.', '-')}.design.json").read_text(encoding="utf-8"))
    return {"status": "selected", "design": design}


@pytest.fixture
def design_doc():
    return design_response


SCREEN_DESIGN = {  # the screen builder's answer for a game the instructor described (no researched screen)
    "layout": "The board fills the left; a side panel on the right shows the current case and its answer controls.",
    "board": "A row of breeding pens, one per level, with the student's and the rival's tokens beside each.",
    "pieces": "Drawn creatures for the parents and offspring; one still to be predicted is faded, a scored pen is outlined.",
    "interaction": "Click a pen to open its case; the answer choices and Pass are buttons in the side panel.",
    "focus": "Only the open pen's case shows in the side panel; the other pens stay closed until chosen.",
    "encoding": "One color per player for the tokens, each labeled; right answers are green with a check, wrong ones red with a cross.",
}


EXAMPLES = ROOT / "games/examples"
EXAMPLE_SECTIONS = {"punnett_duel": "12-2", "cycle_sprint": "10-2"}


def example_files(name: str) -> tuple[dict, dict[str, bytes]]:
    """A reference engine (games/examples/<name>) as the library stores it: its manifest and its other files."""
    src = EXAMPLES / name
    manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    files = {p.relative_to(src).as_posix(): p.read_bytes() for p in sorted(src.rglob("*")) if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}
    return manifest, files


def seed_example_game(library, name: str = "punnett_duel", game_id: str | None = None, status: str = "approved") -> dict:
    """Put a reference engine, its example pack (with the section's golden concept map and extract), and
    game data pairing them with the default settings into `library`. Returns the entries and the game id.
    Punnett Duel is §12.2 (the genetics calculator); Cycle Sprint is §10.2 (textbook facts)."""
    section = EXAMPLE_SECTIONS[name]
    manifest, files = example_files(name)
    pack = json.loads((EXAMPLES / name / "example-pack.json").read_text(encoding="utf-8"))
    concepts = json.loads((ROOT / f"packs/concepts/bio2e-{section}.concepts.json").read_text(encoding="utf-8"))
    extract = json.loads((ROOT / f"content/extracted/bio2e-{section}.json").read_text(encoding="utf-8"))
    engine = library.put_engine(manifest, "draft", files=files)
    pack_id = pack["pack_id"].replace("/", "-")
    pack_entry = library.put_pack(pack_id, pack, concepts, extract)
    game_id = game_id or f"{manifest['engine_id']}-{section}"
    settings = library.get("settings", "default")
    game = library.pair(game_id, pack["title"], (engine.id, engine.version), (pack_entry.id, pack_entry.version), (settings.id, settings.version))
    if status == "approved":
        engine = library.approve("engines", engine.id, engine.version)
        pack_entry = library.approve("packs", pack_entry.id, pack_entry.version)
        game = library.approve("games", game.id, game.version)
    return {"engine": engine, "pack": pack_entry, "settings": settings, "game": game, "game_id": game_id}
