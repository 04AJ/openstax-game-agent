"""Founders game server.

Run:
    .venv/Scripts/python -m uvicorn server.main:app --reload

The pack is validated at startup (load_pack raises if it fails). Games live in memory;
every event is also written to SQLite (FOUNDERS_DB, default data/founders.sqlite).
If web/dist exists, the built client is served at /.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from games.founders import DEFAULT_PACK, ActionError, Game, load_pack

ROOT = Path(__file__).resolve().parents[1]


class NewGame(BaseModel):
    seed: int | None = None


def create_app(pack_path: str | Path = DEFAULT_PACK, db_path: str | Path | None = None) -> FastAPI:
    from .db import EventLog

    pack = load_pack(pack_path)
    log = EventLog(db_path or os.environ.get("FOUNDERS_DB", ROOT / "data/founders.sqlite"))
    games: dict[str, Game] = {}
    saved: dict[str, int] = {}
    lock = threading.Lock()
    app = FastAPI(title="Founders", description="Biology 2e section 12.2 as a hex-settling game.")

    def flush(game: Game) -> None:
        new = game.events[saved.get(game.id, 0):]
        if new:
            log.add_events(game.id, new)
            saved[game.id] = len(game.events)

    def find(game_id: str) -> Game:
        if game_id not in games:
            raise HTTPException(404, f"no game {game_id}")
        return games[game_id]

    @app.post("/api/games")
    def new_game(body: NewGame | None = None) -> dict[str, Any]:
        with lock:
            game = Game(pack, seed=body.seed if body else None)
            games[game.id] = game
            log.add_game(game.id, game.seed, pack.data["pack_id"])
            flush(game)
            return game.view()

    @app.get("/api/games/{game_id}")
    def get_game(game_id: str) -> dict[str, Any]:
        return find(game_id).view()

    @app.post("/api/games/{game_id}/actions")
    def act(game_id: str, action: dict[str, Any]) -> dict[str, Any]:
        with lock:
            game = find(game_id)
            try:
                game.act(action)
            except ActionError as e:
                raise HTTPException(400, str(e)) from None
            flush(game)
            return game.view()

    @app.get("/api/games/{game_id}/predictions")
    def predictions(game_id: str) -> list[dict[str, Any]]:
        find(game_id)
        return log.predictions(game_id)

    @app.get("/api/passages/{passage_id}")
    def passage(passage_id: str) -> dict[str, Any]:
        found = pack.passages.get(passage_id)
        if found is None:
            raise HTTPException(404, f"no passage {passage_id}")
        return {**found, "attribution": pack.data["license"]["attribution"]}

    dist = ROOT / "web/dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")
    return app

