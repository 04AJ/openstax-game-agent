"""Copy approved games from a library into the repo (games/shipped/), so every clone starts with them.

    python -m games.ship heart-courier hex-settlers-island-crosses      # from data/library
    python -m games.ship --all                                          # every approved game but Founders (check what it adds:
                                                                        # Mendel Circuit is left out on purpose)
    python -m games.ship --library path/to/library helixle

For each game, the latest approved version of its game data and exactly the engine and pack
versions it pins are written to games/shipped/<game id>/:

    game.json      {game_id, title, engine, pack, settings}: the ids it pairs (settings "default" is
                   the built-in default; any other preset is copied to settings/settings.json)
    engine/        the engine version's files (manifest.json, engine.py, ui/, ...), without entry.json
    pack/          pack.json, concepts.json, extract.json

games/builtins.py seeds them, approved, into every library at startup (seed_shipped). Drafts never
ship: a game with no approved version is refused. Founders is built in already and is skipped.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from core.library import Entry, Library

from .builtins import DEFAULT_GAME_ID, ROOT, SHIPPED_DIR

SKIP = {"entry.json"}


def latest_approved(library: Library, game_id: str) -> Entry:
    approved = [v for v in library.versions("games", game_id) if v.status == "approved"]
    if not approved:
        raise ValueError(f"game {game_id!r} has no approved version")
    return approved[-1]


def ship(library: Library, game_id: str, dest: Path) -> Path:
    """Write one game's approved parts to dest/<game id>/ (replacing what was there). Returns that folder."""
    if game_id == DEFAULT_GAME_ID:
        raise ValueError(f"{game_id!r} is built in already")
    game = latest_approved(library, game_id)
    parts = library.resolve_game(game_id, game.version)
    drafts = [f"{k} {p.id} v{p.version}" for k, p in parts.items() if p.status != "approved"]
    if drafts:
        raise ValueError(f"game {game_id!r} v{game.version} pins drafts: {drafts}")
    folder = dest / game_id
    if folder.exists():
        shutil.rmtree(folder)
    for kind, sub in (("engine", "engine"), ("pack", "pack")):
        src = parts[kind].path
        for path in sorted(src.rglob("*")):
            if path.is_file() and path.name not in SKIP and "__pycache__" not in path.parts:
                target = folder / sub / path.relative_to(src)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(path.read_bytes())
    settings = parts["settings"]
    if settings.id != "default":
        (folder / "settings").mkdir(parents=True)
        (folder / "settings/settings.json").write_bytes((settings.path / "settings.json").read_bytes())
    data = {"game_id": game_id, "title": game.name, "engine": parts["engine"].id, "pack": parts["pack"].id, "settings": settings.id}
    (folder / "game.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return folder


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("games", nargs="*", help="game data ids")
    ap.add_argument("--all", action="store_true", help="every game with an approved version, except Founders")
    ap.add_argument("--library", type=Path, default=ROOT / "data" / "library")
    ap.add_argument("--dest", type=Path, default=SHIPPED_DIR)
    args = ap.parse_args(argv)
    library = Library(args.library, ":memory:")
    ids = args.games
    if args.all:
        ids = [e.id for e in library.list("games", status="approved") if e.id != DEFAULT_GAME_ID]
    if not ids:
        ap.error("name the games to ship, or pass --all")
    for game_id in ids:
        try:
            folder = ship(library, game_id, args.dest)
        except ValueError as err:
            sys.exit(f"ship: {err}")
        size = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
        print(f"{game_id}: {folder.relative_to(ROOT) if folder.is_relative_to(ROOT) else folder} ({size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
