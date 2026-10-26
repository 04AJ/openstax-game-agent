"""Founders game server.

Run:
    .venv/Scripts/python -m uvicorn server.main:app --reload

Games are created from library game data (engine + pack + settings versions; see
core/library). The built-in Founders section 12.2 game data is seeded at startup and is the
default. Each pack is validated when it is first loaded (load_pack raises if it fails).
Games live in memory; every event is also written to SQLite (FOUNDERS_DB, default
data/founders.sqlite). The library sits beside that file (FOUNDERS_LIBRARY overrides it).
If web/dist exists, the built client is served at / with a fallback to index.html, so
client-side routes like /play/<id> load the app.

Opponents: "scripted" always works. "llm" (Claude) is offered when the anthropic package
and credentials are available (see games/founders/llm_opponent.py); it falls back to the
scripted opponent on any failure. A game can switch opponent between rounds.
"""

from __future__ import annotations

import os
import threading
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from core.library import Entry, LibraryError
from games.builtins import DEFAULT_GAME_ID, open_library
from games.founders import DEFAULT_PACK, ActionError, FoundersPack, Game, SettingsError, load_pack
from games.founders.opponent import ScriptedOpponent

ROOT = Path(__file__).resolve().parents[1]

Mode = Literal["scripted", "llm"]


class NewGame(BaseModel):
    seed: int | None = None
    opponent: Mode = "scripted"
    game_data_id: str = DEFAULT_GAME_ID
    game_data_version: int | None = None  # None means the latest version


class SetOpponent(BaseModel):
    mode: Mode


@dataclass(frozen=True)
class GameData:
    """A loaded library game data entry: what a Game is built from."""

    entry: Entry
    engine: dict[str, Any]
    pack: FoundersPack
    pack_key: tuple[str, int]  # library pack id and version
    settings: dict[str, Any]
    refs: dict[str, Any]  # game.json: the pinned engine, pack, and settings versions

    def describe(self) -> dict[str, Any]:
        return {"id": self.entry.id, "version": self.entry.version, "title": self.entry.name, "status": self.entry.status}


def create_app(
    pack_path: str | Path = DEFAULT_PACK,
    db_path: str | Path | None = None,
    llm_opponent: Any = "auto",
    library_root: str | Path | None = None,
    web_dist: str | Path = ROOT / "web/dist",
) -> FastAPI:
    """`llm_opponent` is "auto" (build one per pack from the environment), None (no LLM), or an
    opponent object used for every game. `pack_path` is the pack seeded as the built-in game data."""
    from games.founders.llm_opponent import create_llm_opponent, llm_unavailable_reason

    from .db import EventLog
    from .library import library_router

    db_path = Path(db_path or os.environ.get("FOUNDERS_DB", ROOT / "data/founders.sqlite"))
    library_root = library_root or os.environ.get("FOUNDERS_LIBRARY") or db_path.parent / "library"
    log = EventLog(db_path)
    library = open_library(library_root, db_path, pack_path=pack_path)

    llm_reason: str | None = None
    llm_fixed: Any = None  # an opponent object passed in (tests)
    if llm_opponent == "auto":
        llm_reason = llm_unavailable_reason()
    elif llm_opponent is None:
        llm_reason = "The AI rival is not configured on this server."
    else:
        llm_fixed = llm_opponent
    llm_by_pack: dict[tuple[str, int], Any] = {}  # built lazily: the system prompt holds the pack's passages

    loaded: dict[tuple[str, int], GameData] = {}  # versions are immutable, so this never goes stale
    games: dict[str, Game] = {}
    game_data_of: dict[str, GameData] = {}
    saved: dict[str, int] = {}
    locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)  # per game: LLM turns take seconds
    load_lock = threading.Lock()
    app = FastAPI(title="Founders", description="OpenStax Biology 2e sections as hex-settling games.")

    def load_game_data(game_id: str, version: int | None = None) -> GameData:
        try:
            parts = library.resolve_game(game_id, version)
        except LibraryError as err:
            raise HTTPException(404, str(err)) from None
        key = (parts["game"].id, parts["game"].version)
        with load_lock:
            if key not in loaded:
                engine = library.read(parts["engine"])
                if engine["engine_id"] != "founders":
                    raise HTTPException(400, f"engine {engine['engine_id']!r} cannot be played on this server yet")
                pack_entry = parts["pack"]
                loaded[key] = GameData(
                    entry=parts["game"],
                    engine=engine,
                    pack=load_pack(pack_entry.file, root=pack_entry.path),
                    pack_key=(pack_entry.id, pack_entry.version),
                    settings=library.read(parts["settings"]),
                    refs=library.read(parts["game"]),
                )
            return loaded[key]

    default_data = load_game_data(DEFAULT_GAME_ID)  # validates the built-in pack at startup

    def llm_for(data: GameData) -> Any:
        if llm_fixed is not None:
            return llm_fixed
        if llm_reason is not None:
            return None
        if data.pack_key not in llm_by_pack:
            llm_by_pack[data.pack_key] = create_llm_opponent(data.pack)
        return llm_by_pack[data.pack_key]

    def modes(data: GameData) -> list[dict[str, Any]]:
        available = llm_fixed is not None or llm_reason is None
        llm = {"mode": "llm", "label": "AI rival (Claude)", "available": available, "reason": None if available else llm_reason}
        if available:
            llm["model"] = llm_for(data).model
        return [{"mode": "scripted", "label": "Scripted rival", "available": True, "reason": None}, llm]

    def opponent_for(mode: str, data: GameData) -> Any:
        if mode == "scripted":
            return ScriptedOpponent()
        opponent = llm_for(data)
        if opponent is None:
            raise HTTPException(400, llm_reason)
        return opponent

    def respond(game: Game) -> dict[str, Any]:
        data = game_data_of[game.id]
        return {**game.view(), "game_data": data.describe(), "opponent_modes": modes(data)}

    def flush(game: Game) -> None:
        new = game.events[saved.get(game.id, 0):]
        if new:
            log.add_events(game.id, new)
            saved[game.id] = len(game.events)

    def find(game_id: str) -> Game:
        if game_id not in games:
            raise HTTPException(404, f"no game {game_id}")
        return games[game_id]

    def passage_from(pack: FoundersPack, passage_id: str) -> dict[str, Any]:
        found = pack.passages.get(passage_id)
        if found is None:
            raise HTTPException(404, f"no passage {passage_id}")
        return {**found, "attribution": pack.data["license"]["attribution"], "section": pack.section}

    @app.get("/api/opponents")
    def opponents() -> list[dict[str, Any]]:
        return modes(default_data)

    @app.post("/api/games")
    def new_game(body: NewGame | None = None) -> dict[str, Any]:
        body = body or NewGame()
        data = load_game_data(body.game_data_id, body.game_data_version)
        try:
            game = Game(data.pack, seed=body.seed, opponent=opponent_for(body.opponent, data), settings=data.settings)
        except SettingsError as err:
            raise HTTPException(400, str(err)) from None
        with locks[game.id]:
            games[game.id] = game
            game_data_of[game.id] = data
            log.add_game(game.id, game.seed, data.pack.data["pack_id"])
            game._log("system", "game_data", {**data.describe(), **{k: data.refs[k] for k in ("engine", "pack", "settings")}})
            game._log("system", "opponent_mode", {"mode": body.opponent})
            flush(game)
            return respond(game)

    @app.get("/api/games/{game_id}")
    def get_game(game_id: str) -> dict[str, Any]:
        return respond(find(game_id))

    @app.post("/api/games/{game_id}/actions")
    def act(game_id: str, action: dict[str, Any]) -> dict[str, Any]:
        game = find(game_id)
        with locks[game_id]:
            try:
                game.act(action)
            except ActionError as e:
                raise HTTPException(400, str(e)) from None
            flush(game)
            return respond(game)

    @app.post("/api/games/{game_id}/opponent")
    def set_opponent(game_id: str, body: SetOpponent) -> dict[str, Any]:
        game = find(game_id)
        with locks[game_id]:
            if game.opponent.mode != body.mode:
                game.opponent = opponent_for(body.mode, game_data_of[game_id])
                game._log("system", "opponent_mode", {"mode": body.mode})
                flush(game)
            return respond(game)

    @app.get("/api/games/{game_id}/predictions")
    def predictions(game_id: str) -> list[dict[str, Any]]:
        find(game_id)
        return log.predictions(game_id)

    @app.get("/api/games/{game_id}/passages/{passage_id}")
    def game_passage(game_id: str, passage_id: str) -> dict[str, Any]:
        find(game_id)
        return passage_from(game_data_of[game_id].pack, passage_id)

    @app.get("/api/grounding")
    def grounding(game_id: str | None = None) -> dict[str, Any]:
        """Grounding failure rate for the report: how often LLM explanations passed the check."""
        return log.grounding(game_id)

    @app.get("/api/passages/{passage_id}")
    def passage(passage_id: str) -> dict[str, Any]:
        """A passage of the built-in game's pack. Games use /api/games/{id}/passages/{passage_id}."""
        return passage_from(default_data.pack, passage_id)

    app.include_router(library_router(library))

    dist = Path(web_dist)
    if dist.is_dir():

        @app.get("/{path:path}", include_in_schema=False)
        def client(path: str) -> FileResponse:
            """Built web client: a real file if one exists, else index.html for client-side routes."""
            if path == "api" or path.startswith("api/"):
                raise HTTPException(404, f"no API route /{path}")
            target = (dist / path).resolve()
            if path and target.is_file() and target.is_relative_to(dist.resolve()):
                return FileResponse(target)
            return FileResponse(dist / "index.html")

    return app
