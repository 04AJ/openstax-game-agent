"""Founders game server.

Run:
    .venv/Scripts/python -m uvicorn server.main:app --reload

The pack is validated at startup (load_pack raises if it fails). Games live in memory;
every event is also written to SQLite (FOUNDERS_DB, default data/founders.sqlite).
If web/dist exists, the built client is served at /.

Opponents: "scripted" always works. "llm" (Claude) is offered when the anthropic package
and credentials are available (see games/founders/llm_opponent.py); it falls back to the
scripted opponent on any failure. A game can switch opponent between rounds.
"""

from __future__ import annotations

import os
import threading
from collections import defaultdict
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from games.founders import DEFAULT_PACK, ActionError, Game, load_pack
from games.founders.opponent import ScriptedOpponent

ROOT = Path(__file__).resolve().parents[1]

Mode = Literal["scripted", "llm"]


class NewGame(BaseModel):
    seed: int | None = None
    opponent: Mode = "scripted"


class SetOpponent(BaseModel):
    mode: Mode


def create_app(
    pack_path: str | Path = DEFAULT_PACK,
    db_path: str | Path | None = None,
    llm_opponent: Any = "auto",
) -> FastAPI:
    """`llm_opponent` is "auto" (build one from the environment), None (no LLM), or an opponent object."""
    from games.founders.llm_opponent import create_llm_opponent, llm_unavailable_reason

    from .db import EventLog

    pack = load_pack(pack_path)
    log = EventLog(db_path or os.environ.get("FOUNDERS_DB", ROOT / "data/founders.sqlite"))
    llm_reason: str | None = None
    if llm_opponent == "auto":
        llm_reason = llm_unavailable_reason()
        llm_opponent = None if llm_reason else create_llm_opponent(pack)
    elif llm_opponent is None:
        llm_reason = "The AI rival is not configured on this server."
    games: dict[str, Game] = {}
    saved: dict[str, int] = {}
    locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)  # per game: LLM turns take seconds
    app = FastAPI(title="Founders", description="Biology 2e section 12.2 as a hex-settling game.")

    def modes() -> list[dict[str, Any]]:
        llm = {"mode": "llm", "label": "AI rival (Claude)", "available": llm_opponent is not None, "reason": llm_reason}
        if llm_opponent is not None:
            llm["model"] = llm_opponent.model
        return [{"mode": "scripted", "label": "Scripted rival", "available": True, "reason": None}, llm]

    def opponent_for(mode: str) -> Any:
        if mode == "scripted":
            return ScriptedOpponent()
        if llm_opponent is None:
            raise HTTPException(400, llm_reason)
        return llm_opponent

    def respond(game: Game) -> dict[str, Any]:
        return {**game.view(), "opponent_modes": modes()}

    def flush(game: Game) -> None:
        new = game.events[saved.get(game.id, 0):]
        if new:
            log.add_events(game.id, new)
            saved[game.id] = len(game.events)

    def find(game_id: str) -> Game:
        if game_id not in games:
            raise HTTPException(404, f"no game {game_id}")
        return games[game_id]

    @app.get("/api/opponents")
    def opponents() -> list[dict[str, Any]]:
        return modes()

    @app.post("/api/games")
    def new_game(body: NewGame | None = None) -> dict[str, Any]:
        body = body or NewGame()
        game = Game(pack, seed=body.seed, opponent=opponent_for(body.opponent))
        with locks[game.id]:
            games[game.id] = game
            log.add_game(game.id, game.seed, pack.data["pack_id"])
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
                game.opponent = opponent_for(body.mode)
                game._log("system", "opponent_mode", {"mode": body.mode})
                flush(game)
            return respond(game)

    @app.get("/api/games/{game_id}/predictions")
    def predictions(game_id: str) -> list[dict[str, Any]]:
        find(game_id)
        return log.predictions(game_id)

    @app.get("/api/grounding")
    def grounding(game_id: str | None = None) -> dict[str, Any]:
        """Grounding failure rate for the report: how often LLM explanations passed the check."""
        return log.grounding(game_id)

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
