"""Built-in library entries: the Founders engine, the golden section 12.2 pack, default settings,
and the game data that pairs them. Seeded from the repo so the current game is always playable.

Seeding is idempotent: an entry is only written when the repo content differs from its latest
library version (e.g. after the golden pack is edited), and seeded entries are approved.

Shipped games (games/shipped/<game id>/, written by `python -m games.ship`) are approved generated
games kept in the repo, so every clone starts with them: their engine, pack, and game data are
seeded approved too (seed_shipped). A shipped part is written only when no version of that entry
has the same content, so a library that already has it (or newer versions of its own) is left as
it is. GAME_AGENT_SHIPPED points at another folder (the tests use an empty one).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Callable

from core import config
from core.genetics import ADAPTERS
from core.library import Entry, Library

from .founders import DEFAULT_PACK
from .registry import library_hooks, settings_checks

ROOT = Path(__file__).resolve().parents[1]
SHIPPED_DIR = ROOT / "games" / "shipped"

FOUNDERS_ENGINE = {
    "engine_id": "founders",
    "name": "Founders",
    "description": "Settle a hex island by predicting Punnett-square crosses against a rival.",
    "genre": "hex-map settlement strategy",
    "content": {"fact_kinds": [], "min_facts": 0, "calculators": sorted(ADAPTERS)},  # every habitat is a computed cross
    "builtin": True,
    "module": "games.founders",
    # Founders shows its own illustrated walkthrough and tips (web/src/components/HowToPlay.tsx); these say the same for the library.
    "how_to_play": [
        {"title": "Your goal", "body": "Settle the island with colonies that fit their habitats, and outscore your rival in {rounds} rounds."},
        {"title": "Controls", "body": "Pick two of your colonies with the same trait, fill in the Punnett square, then click Breed and settle."},
    ],
    "tips": {
        "breed": "Breed and settle: a right prediction earns +{prediction_bonus} supplies and a new colony; a wrong one pays your rival.",
        "test_cross": "Test cross breeds with a recessive animal to show hidden alleles. It costs {test_cross_cost} supply.",
        "rival": "The rival breeds and settles too, and explains every cross with the textbook passage.",
        "wrong": "Not quite: your rival can now contest that habitat. Its explanation shows the real cross.",
        "end": "Game over: the higher score wins.",
    },
    "move_names": {"breed": "Breed and settle", "test_cross": "Test cross"},
    "gameplay_loop": "Each round you breed two of your colonies, predicting the offspring with a Punnett square first, or run a test cross to reveal hidden alleles. A right prediction earns +{prediction_bonus} supplies and settles a new colony; a wrong one pays the rival, which can contest the habitat. The rival breeds and settles too, offers trades, and explains every cross, citing the textbook; colonies whose animals fit their habitat produce supplies each round.",
    "win_condition": "After {rounds} rounds, the higher score wins; equal scores are a tie.",
}
DEFAULT_PACK_ID = "founders-bio2e-12-2"
DEFAULT_SETTINGS = {
    "schema_version": "0.1",
    "settings_id": "default",
    "name": "Default",
    "description": "Each engine's own rules, unchanged. Claim, evidence, reasoning is optional and earns a bonus.",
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
        built_in = seed_builtins(library, pack_path=pack_path)
        seed_shipped(library, built_in["settings"])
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


BUILT_IN_IDS = {"engines": "founders", "packs": DEFAULT_PACK_ID, "settings": "default", "games": DEFAULT_GAME_ID}
_seeded: set[tuple[str, str, int]] = set()  # (kind, id, version) of the shipped parts seed_shipped wrote or found


def is_built_in(entry: Entry) -> bool:
    """Whether a library version is one seed_builtins or seed_shipped wrote (its run is a `built-in` run)."""
    if entry.status != "approved":
        return False
    return BUILT_IN_IDS.get(entry.kind) == entry.id or (entry.kind, entry.id, entry.version) in _seeded


def shipped_dir() -> Path:
    return Path(config.env("SHIPPED") or SHIPPED_DIR)


def seed_shipped(library: Library, default_settings: Entry, folder: str | Path | None = None) -> dict[str, dict[str, Entry]]:
    """Make sure every shipped game (games/shipped/<game id>/) is in the library, approved. Returns each game's entries."""
    folder = Path(folder) if folder is not None else shipped_dir()
    seeded: dict[str, dict[str, Entry]] = {}
    if not folder.is_dir():
        return seeded
    for game_dir in sorted(p for p in folder.iterdir() if (p / "game.json").is_file()):
        spec = json.loads((game_dir / "game.json").read_text(encoding="utf-8"))
        engine = _ship_engine(library, spec["engine"], game_dir / "engine")
        pack = _ship_pack(library, spec["pack"], game_dir / "pack")
        settings = default_settings if spec.get("settings", "default") == "default" else _ship_settings(library, game_dir / "settings/settings.json")
        refs = {"title": spec["title"], "engine": engine.ref(), "pack": pack.ref()}

        def same(e: Entry) -> bool:
            data = library.read(e)
            pinned = data.get("settings") or {}
            # "default" is whichever version of the default preset the library has: an older one counts too.
            settings_match = pinned.get("id") == settings.id if settings.id == "default" else pinned == settings.ref()
            return settings_match and all(data.get(k) == v for k, v in refs.items())

        game = _match(
            library,
            "games",
            spec["game_id"],
            same,
            lambda: library.pair(spec["game_id"], spec["title"], (engine.id, engine.version), (pack.id, pack.version), (settings.id, settings.version)),
        )
        seeded[spec["game_id"]] = {"engine": engine, "pack": pack, "settings": library.resolve_game(game.id, game.version)["settings"], "game": game}
        _seeded.update((e.kind, e.id, e.version) for e in (engine, pack, game))
    return seeded


def _ship_engine(library: Library, engine_id: str, src: Path) -> Entry:
    manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("engine_id") != engine_id:
        raise ValueError(f"{src / 'manifest.json'} is engine {manifest.get('engine_id')!r}, not {engine_id!r}")
    files = {p.relative_to(src).as_posix(): p.read_bytes() for p in sorted(src.rglob("*")) if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}

    def same(e: Entry) -> bool:
        return library.read(e) == manifest and all((e.path / rel).is_file() and (e.path / rel).read_bytes() == data for rel, data in files.items())

    # A person approved this version where it was shipped from; its instructions may predate today's limits.
    return _match(library, "engines", engine_id, same, lambda: library.put_engine(manifest, "approved", files=files, check_instructions=False))


def _ship_pack(library: Library, pack_id: str, src: Path) -> Entry:
    contents = {name: json.loads((src / name).read_text(encoding="utf-8")) for name in ("pack.json", "concepts.json", "extract.json")}

    def same(e: Entry) -> bool:
        return all(library.read(e, name) == data for name, data in contents.items())

    return _match(library, "packs", pack_id, same, lambda: library.put_pack(pack_id, contents["pack.json"], contents["concepts.json"], contents["extract.json"]))


def _ship_settings(library: Library, path: Path) -> Entry:
    settings = json.loads(path.read_text(encoding="utf-8"))
    return _match(library, "settings", settings["settings_id"], lambda e: library.read(e) == settings, lambda: library.put_settings(settings))


def _match(library: Library, kind: str, id: str, same: Callable[[Entry], bool], write: Callable[[], Entry]) -> Entry:
    """The newest version of the entry whose content is the shipped one (approved if it was a draft), else a new approved version."""
    found = next((e for e in reversed(library.versions(kind, id)) if same(e)), None)
    entry = found or write()
    return entry if entry.status == "approved" else library.approve(kind, id, entry.version)


def _ensure(library: Library, kind: str, id: str, files: dict[str, Any], write) -> Entry:
    """The latest version if its files equal `files`, else a newly written (approved) one."""
    if library.exists(kind, id):
        latest = library.get(kind, id)
        if all(library.read(latest, name) == content for name, content in files.items()):
            return latest if latest.status == "approved" else library.approve(kind, id, latest.version)
    return write()
