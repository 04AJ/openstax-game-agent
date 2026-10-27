"""Built-in library entries: the Founders engine, the golden section 12.2 pack, default settings,
and the game data that pairs them. Seeded from the repo so the current game is always playable.

Seeding is idempotent: an entry is only written when the repo content differs from its latest
library version (e.g. after the golden pack is edited), and seeded entries are approved.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from core.genetics import ADAPTERS
from core.library import Entry, Library

from .founders import DEFAULT_PACK
from .registry import library_hooks, settings_checks

ROOT = Path(__file__).resolve().parents[1]

FOUNDERS_ENGINE = {
    "engine_id": "founders",
    "name": "Founders",
    "description": "Settle a hex island by predicting Punnett-square crosses against a rival.",
    "genre": "hex-map settlement strategy",
    "content": {"fact_kinds": [], "min_facts": 0, "calculators": sorted(ADAPTERS)},  # every habitat is a computed cross
    "builtin": True,
    "module": "games.founders",
}
DEFAULT_PACK_ID = "founders-bio2e-12-2"
DEFAULT_SETTINGS = {
    "schema_version": "0.1",
    "settings_id": "default",
    "name": "Default",
    "description": "Founders' standard rules. Claim, evidence, reasoning is optional and earns a bonus.",
}
DEFAULT_GAME_ID = "founders-bio2e-12-2"


def open_library(
    root: str | Path, db_path: str | Path = ":memory:", seed: bool = True, pack_path: str | Path = DEFAULT_PACK
) -> Library:
    """A Library that knows how to check every engine's packs and settings (built-in engines
    directly, generated engines in the sandbox), with the built-ins seeded."""
    library = Library(root, db_path, settings_checks=settings_checks())
    library.pack_checker, library.settings_checker = library_hooks(library)
    if seed:
        seed_builtins(library, pack_path=pack_path)
    return library


def seed_builtins(library: Library, pack_path: str | Path = DEFAULT_PACK, root: str | Path = ROOT) -> dict[str, Entry]:
    """Make sure the built-in entries exist and match the repo. Returns the entries in use."""
    root = Path(root)
    engine = _ensure(library, "engines", "founders", {"manifest.json": FOUNDERS_ENGINE}, lambda: library.put_engine(FOUNDERS_ENGINE, "approved"))

    pack = json.loads(Path(pack_path).read_text(encoding="utf-8"))
    concepts = json.loads((root / pack["concepts"]).read_text(encoding="utf-8"))
    extract = json.loads((root / pack["source"]["extract"]).read_text(encoding="utf-8"))
    stored_pack, stored_concepts = copy.deepcopy(pack), copy.deepcopy(concepts)
    stored_pack["concepts"] = "concepts.json"
    stored_pack["source"]["extract"] = stored_concepts["source"]["extract"] = "extract.json"
    pack_entry = _ensure(
        library,
        "packs",
        DEFAULT_PACK_ID,
        {"pack.json": stored_pack, "concepts.json": stored_concepts, "extract.json": extract},
        lambda: library.put_pack(DEFAULT_PACK_ID, pack, concepts, extract, "approved"),
    )

    settings = _ensure(library, "settings", "default", {"settings.json": DEFAULT_SETTINGS}, lambda: library.put_settings(DEFAULT_SETTINGS, "approved"))

    title = pack["title"]
    game_data = {
        "schema_version": "0.1",
        "game_id": DEFAULT_GAME_ID,
        "title": title,
        "engine": engine.ref(),
        "pack": pack_entry.ref(),
        "settings": settings.ref(),
    }
    game = _ensure(
        library,
        "games",
        DEFAULT_GAME_ID,
        {"game.json": game_data},
        lambda: library.pair(DEFAULT_GAME_ID, title, ("founders", engine.version), (DEFAULT_PACK_ID, pack_entry.version), ("default", settings.version), "approved"),
    )
    return {"engine": engine, "pack": pack_entry, "settings": settings, "game": game}


def _ensure(library: Library, kind: str, id: str, files: dict[str, Any], write) -> Entry:
    """The latest version if its files equal `files`, else a newly written (approved) one."""
    if library.exists(kind, id):
        latest = library.get(kind, id)
        if all(library.read(latest, name) == content for name, content in files.items()):
            return latest if latest.status == "approved" else library.approve(kind, id, latest.version)
    return write()
