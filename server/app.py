"""The game server: games, the library API, and the instructor API.

Run:
    .venv/Scripts/python -m uvicorn server.main:app --reload

Games are created from library game data (engine + pack + settings versions; see
core/library); every request names its game data, and there is no default game. The built-in
entries (the Founders prototype on section 12.2) are seeded at startup. Each pack is validated when it is first loaded (load_pack raises if it fails).
Games live in memory; every event is also written to SQLite (GAME_AGENT_DB, default
data/game-agent.sqlite; see core/config.py). The library sits beside that file (GAME_AGENT_LIBRARY overrides it).
An instructor's preview can start a game at any level of a pack that has `levels` (a list of
objects with ids, as generated engines' packs do): `start_level` plays a copy of the pack that
starts at that level (cached under <library>/.previews), checked like any pack first.
If web/dist exists, the built client is served at / with a fallback to index.html, so
client-side routes like /play/<id> load the app. A generated engine's built UI is served at
/engines/<id>/v/<version>/ for the play page's sandboxed iframe; its games run in a sandboxed
process (core.sandbox) and play the scripted rival.

Opponents: "scripted" always works. "llm" (Claude) is offered when the game's engine has an AI
rival (today only Founders: games/founders/llm_opponent.py) and the anthropic package and
credentials are available; it falls back to the scripted opponent on any failure. A game can switch opponent between rounds.
"""

from __future__ import annotations

import json
import threading
from collections import defaultdict
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from core import config
from core.analytics.asked import asked_event, before_answer

from core.calculators import allow_unapproved
from core.game_interface import EngineSpec, GameProtocol, PackProtocol
from core.instructions import fill as fill_instructions
from core.instructions import fill_tips
from core.library import Entry, LibraryError
from core.runs import RunStore
from games.builtins import BUILT_IN_IDS, is_built_in, open_library
from games.founders import DEFAULT_PACK
from games.registry import BUILTIN_ENGINES, EngineUnavailable, engine_for

ROOT = Path(__file__).resolve().parents[1]

Mode = Literal["scripted", "llm"]


class NewGame(BaseModel):
    seed: int | None = None
    opponent: Mode = "scripted"
    game_data_id: str  # which game to play; there is no default game
    game_data_version: int | None = None  # None: the latest approved version (in a preview, the latest version)
    start_level: str | None = None  # the instructor preview's level jump: start at this level of the pack's `levels`
    preview: bool = False  # an instructor's preview, which may play a draft; a student's game plays approved versions only


def pack_levels(pack: PackProtocol) -> list[dict[str, str]]:
    """The pack's levels ({id, title}, in order), when it has a `levels` list of objects with ids; else []."""
    levels = pack.data.get("levels") if isinstance(pack.data, dict) else None
    if not isinstance(levels, list):
        return []
    return [{"id": lv["id"], "title": str(lv.get("title") or lv["id"])} for lv in levels if isinstance(lv, dict) and isinstance(lv.get("id"), str)]


def start_orders(levels: list[Any], k: int) -> list[list[Any]]:
    """The orders of `levels` to try, in turn, for a game that starts at levels[k] (k > 0): the levels from k on;
    then all of them from k round to the start; then levels[k] followed by the j earlier levels right before it
    (j = 1, 2, ..., k), then the rest in order. The last kind keeps a level next to the earlier ones it shares
    something with (a region of levels that must come one after another), whatever the engine calls it."""
    orders = [levels[k:], levels[k:] + levels[:k]]
    for j in range(k - 1, -1, -1):
        orders.append([levels[k], *levels[j:k], *levels[k + 1 :], *levels[:j]])
    return orders


class SetOpponent(BaseModel):
    mode: Mode


@dataclass(frozen=True)
class GameData:
    """A loaded library game data entry: what a Game is built from."""

    entry: Entry
    engine: EngineSpec
    engine_entry: Entry
    pack: PackProtocol
    pack_key: tuple[str, int]  # library pack id and version
    settings: dict[str, Any]
    refs: dict[str, Any]  # game.json: the pinned engine, pack, and settings versions

    def describe(self) -> dict[str, Any]:
        return {"id": self.entry.id, "version": self.entry.version, "title": self.entry.name, "status": self.entry.status}

    def engine_info(self) -> dict[str, Any]:
        """Which engine the game runs on, and the URL of its built UI (None: Founders' own UI, or none built)."""
        e = self.engine_entry
        built = (e.path / "ui/dist/index.html").is_file()
        return {"id": e.id, "version": e.version, "name": e.name, "ui": f"/engines/{e.id}/v/{e.version}/index.html" if built else None}

    def manifest(self) -> dict[str, Any]:
        path = self.engine_entry.path / "manifest.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

    def how_to_play(self, view: dict[str, Any]) -> list[dict[str, str]]:
        """The engine's startup steps for this game: its rules filled in, plus a claim-evidence-reasoning step when the settings ask for one."""
        return fill_instructions(self.manifest().get("how_to_play"), view.get("rules") or {}, view.get("cer"))

    def tips(self, view: dict[str, Any]) -> dict[str, str]:
        """The engine's tips for this game (one per move type, and game moments), its rules filled in."""
        return fill_tips(self.manifest().get("tips"), view.get("rules") or {})


def create_app(
    pack_path: str | Path = DEFAULT_PACK,
    db_path: str | Path | None = None,
    llm_opponent: Any = "auto",
    library_root: str | Path | None = None,
    web_dist: str | Path = ROOT / "web/dist",
    pipeline_llm: Any = "auto",
) -> FastAPI:
    """`llm_opponent` is "auto" (build one per pack from the environment), None (no LLM), or an
    opponent object used for every game. `pack_path` is the pack seeded as the built-in game data.
    `pipeline_llm` is "auto" (Claude from the environment, if credentials exist), None (no
    pipeline), or a core.pipeline.StructuredLLM (tests pass one with a fake client)."""
    from core.pipeline import Runner, create_pipeline_llm, pipeline_unavailable_reason

    from .dashboard import dashboard_router
    from .db import EventLog
    from .instructor import instructor_router
    from .library import library_router

    db_path = Path(db_path) if db_path else config.db_path()
    library_root = library_root or config.library_root(db_path)
    log = EventLog(db_path)
    library = open_library(library_root, db_path, pack_path=pack_path)
    runs = RunStore(db_path)  # every library version's run, with or without Claude
    runs.adopt(library, is_built_in)

    pipeline_reason: str | None = None
    if pipeline_llm == "auto":
        pipeline_reason = pipeline_unavailable_reason()
        pipeline_llm = None if pipeline_reason else create_pipeline_llm()
    elif pipeline_llm is None:
        pipeline_reason = "The pipeline is not configured on this server."
    runner = (
        Runner(library, pipeline_llm, db_path.parent / "runs", db_path, runs=runs, reserved_engine_ids=BUILTIN_ENGINES)
        if pipeline_llm is not None
        else None
    )

    llm_disabled = llm_opponent is None
    llm_fixed: Any = None if llm_opponent is None or llm_opponent == "auto" else llm_opponent  # passed in (tests)
    llm_by_pack: dict[tuple[str, int], Any] = {}  # built lazily: the system prompt holds the pack's passages

    loaded: dict[tuple[str, int], GameData] = {}  # versions are immutable, so this never goes stale
    level_packs: dict[tuple[str, int, str], PackProtocol] = {}  # (pack id, version, level id) -> the pack starting there
    start_level_of: dict[str, str] = {}  # game id -> the level a preview started it at
    games: dict[str, GameProtocol] = {}
    game_data_of: dict[str, GameData] = {}
    saved: dict[str, int] = {}
    locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)  # per game: LLM turns take seconds
    load_lock = threading.Lock()
    app = FastAPI(title="OpenStax game agent", description="OpenStax Biology 2e sections as games against a rival.")
    app.state.games = games  # the live games, for the demo class seeder (server/demo_class.py), which plays through this API

    def load_game_data(game_id: str, version: int | None = None) -> GameData:
        try:
            parts = library.resolve_game(game_id, version)
        except LibraryError as err:
            raise HTTPException(404, str(err)) from None
        key = (parts["game"].id, parts["game"].version)
        with load_lock:
            if key not in loaded:
                try:
                    engine = engine_for(parts["engine"], library)
                except EngineUnavailable as err:
                    raise HTTPException(400, str(err)) from None
                pack_entry = parts["pack"]
                loaded[key] = GameData(
                    entry=parts["game"],
                    engine=engine,
                    engine_entry=parts["engine"],
                    pack=engine.load_pack(pack_entry.file, root=pack_entry.path),
                    pack_key=(pack_entry.id, pack_entry.version),
                    settings=library.read(parts["settings"]),
                    refs=library.read(parts["game"]),
                )
            return loaded[key]

    load_game_data(BUILT_IN_IDS["games"])  # validates the built-in game's pack at startup

    def pack_from_level(data: GameData, level_id: str) -> PackProtocol:
        """The game data's pack, starting at this level: the first order of its levels (`start_orders`) that the
        engine's checks accept. 400 if the pack has no such level or no order passes."""
        ids = [lv["id"] for lv in pack_levels(data.pack)]
        if level_id not in ids:
            raise HTTPException(400, {"message": f"this game's pack has no level {level_id!r}", "issues": ids})
        k = ids.index(level_id)
        if k == 0:
            return data.pack
        key = (*data.pack_key, level_id)
        with load_lock:
            if key in level_packs:
                return level_packs[key]
            source = Path(data.pack.root)
            names = {"concepts": data.pack.data["concepts"], "extract": data.pack.data["source"]["extract"]}
            concepts = json.loads((source / names["concepts"]).read_text(encoding="utf-8"))
            extract = json.loads((source / names["extract"]).read_text(encoding="utf-8"))
            levels = data.pack.data["levels"]
            problems: list[str] = []
            for order in start_orders(levels, k):
                candidate = {**data.pack.data, "levels": order}
                problems = library.check_pack(candidate, concepts, extract)
                if not problems:
                    break
            if problems:
                raise HTTPException(400, {"message": f"the game can't start at level {level_id!r}", "issues": problems})
            folder = Path(library.root) / ".previews" / f"{data.pack_key[0]}-v{data.pack_key[1]}-{level_id}"
            folder.mkdir(parents=True, exist_ok=True)
            for name, content in ((names["concepts"], concepts), (names["extract"], extract), ("pack.json", candidate)):
                (folder / name).write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
            level_packs[key] = data.engine.load_pack(folder / "pack.json", root=folder)
            return level_packs[key]

    def llm_reason(data: GameData) -> str | None:
        """Why this game data cannot offer the AI rival, or None if it can."""
        if data.engine.create_llm_opponent is None:
            return data.engine.llm_unavailable_reason()  # e.g. generated engines play the scripted rival
        if llm_fixed is not None:
            return None
        if llm_disabled:
            return "The AI rival is not configured on this server."
        return data.engine.llm_unavailable_reason()

    def llm_for(data: GameData) -> Any:
        if llm_fixed is not None:
            return llm_fixed
        if llm_reason(data) is not None or data.engine.create_llm_opponent is None:
            return None
        if data.pack_key not in llm_by_pack:
            llm_by_pack[data.pack_key] = data.engine.create_llm_opponent(data.pack)
        return llm_by_pack[data.pack_key]

    def modes(data: GameData) -> list[dict[str, Any]]:
        reason = llm_reason(data)
        llm = {"mode": "llm", "label": "AI rival (Claude)", "available": reason is None, "reason": reason}
        if reason is None:
            llm["model"] = getattr(llm_for(data), "model", None)
        return [{"mode": "scripted", "label": "Scripted rival", "available": True, "reason": None}, llm]

    def opponent_for(mode: str, data: GameData) -> Any:
        if mode == "scripted":
            return data.engine.scripted_opponent()
        opponent = llm_for(data)
        if opponent is None:
            raise HTTPException(400, llm_reason(data))
        return opponent

    def respond(game: GameProtocol) -> dict[str, Any]:
        data = game_data_of[game.id]
        view = game.view()
        return {
            **view,
            "game_data": data.describe(),
            "engine_info": data.engine_info(),
            "how_to_play": data.how_to_play(view),
            "tips": data.tips(view),
            "opponent_modes": modes(data),
            "pack_levels": pack_levels(data.pack),
            "start_level": start_level_of.get(game.id),
        }

    def flush(game: GameProtocol) -> None:
        new = game.events[saved.get(game.id, 0):]
        if new:
            log.add_events(game.id, new)
            saved[game.id] = len(game.events)

    def find(game_id: str) -> GameProtocol:
        if game_id not in games:
            raise HTTPException(404, f"no game {game_id}")
        return games[game_id]

    def passage_from(pack: PackProtocol, passage_id: str) -> dict[str, Any]:
        found = pack.passages.get(passage_id)
        if found is None:
            raise HTTPException(404, f"no passage {passage_id}")
        return {**found, "attribution": pack.data["license"]["attribution"], "section": pack.section}

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True}

    @app.get("/api/opponents")
    def opponents(game_data_id: str, game_data_version: int | None = None, preview: bool = False) -> list[dict[str, Any]]:
        """The rivals a game offers (each engine decides whether it has an AI rival), for the version a new game would play."""
        return modes(load_game_data(game_data_id, playable_version(game_data_id, game_data_version, preview)))

    def playable_version(game_id: str, version: int | None, preview: bool) -> int | None:
        """The version a new game plays: the one asked for, else the latest (a preview) or the latest approved
        (a student's game; 404 if there is none). A student's game never plays a draft (403)."""
        if preview:
            return version
        try:
            versions = library.versions("games", game_id)
        except LibraryError as err:
            raise HTTPException(404, str(err)) from None
        if version is None:
            approved = [v.version for v in versions if v.status == "approved"]
            if not approved and versions:
                raise HTTPException(404, f"game data {game_id!r} has no approved version yet")
            return approved[-1] if approved else None
        if any(v.version == version and v.status != "approved" for v in versions):
            raise HTTPException(403, f"game data {game_id!r} version {version} is a draft: only an instructor's preview can play it")
        return version

    @app.post("/api/games")
    def new_game(body: NewGame) -> dict[str, Any]:
        preview_game = body.preview or body.start_level is not None  # a level jump is a preview's
        data = load_game_data(body.game_data_id, playable_version(body.game_data_id, body.game_data_version, preview_game))
        opponent = opponent_for(body.opponent, data)
        pack = pack_from_level(data, body.start_level) if body.start_level else data.pack
        # A draft is an instructor's preview, which may compute with generated adapters no one has
        # approved yet; an approved game never does (the library refuses to approve one that needs them).
        preview = allow_unapproved() if data.entry.status != "approved" else nullcontext()
        try:
            with preview:
                game = data.engine.create_game(pack, seed=body.seed, opponent=opponent, settings=data.settings)
        except ValueError as err:
            raise HTTPException(400, str(err)) from None
        with locks[game.id]:
            games[game.id] = game
            game_data_of[game.id] = data
            log.add_game(game.id, game.seed, data.pack.data["pack_id"])
            game.log_event("system", "game_data", {**data.describe(), **{k: data.refs[k] for k in ("engine", "pack", "settings")}})
            game.log_event("system", "opponent_mode", {"mode": body.opponent})
            if body.start_level:
                start_level_of[game.id] = body.start_level
                game.log_event("system", "start_level", {"level": body.start_level})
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
                asked = before_answer(game, game.view(), action)  # the question and right answer, for the dashboard
            except Exception:  # noqa: BLE001 - the dashboard's record must never stop a student's move
                asked = None
            start = len(game.events)
            try:
                game.act(action)
            except ValueError as e:  # engines raise ValueError (Founders: ActionError) for illegal actions
                raise HTTPException(400, str(e)) from None
            note = asked_event(game.events[start:], asked)
            if note:
                game.log_event("system", "asked", note)
            flush(game)
            return respond(game)

    @app.post("/api/games/{game_id}/opponent")
    def set_opponent(game_id: str, body: SetOpponent) -> dict[str, Any]:
        game = find(game_id)
        with locks[game_id]:
            if game.opponent.mode != body.mode:
                game.opponent = opponent_for(body.mode, game_data_of[game_id])
                game.log_event("system", "opponent_mode", {"mode": body.mode})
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

    app.include_router(library_router(library, runs, is_built_in))
    app.include_router(dashboard_router(log, library))
    app.include_router(instructor_router(runner, runs, library, pipeline_reason, getattr(pipeline_llm, "model", None)))

    @app.get("/engines/{engine_id}/v/{version}/{path:path}", include_in_schema=False)
    def engine_ui(engine_id: str, version: int, path: str) -> FileResponse:
        """A generated engine's built UI. Loaded by the play page into an iframe sandboxed without
        same-origin access (so the module scripts need CORS), and forbidden from making requests."""
        try:
            entry = library.get("engines", engine_id, version)
        except LibraryError:
            raise HTTPException(404, f"no engine {engine_id} v{version}") from None
        dist_dir = (entry.path / "ui/dist").resolve()
        target = (dist_dir / (path or "index.html")).resolve()
        if not target.is_file() or not target.is_relative_to(dist_dir):
            raise HTTPException(404, f"no file {path!r} in engine {engine_id} v{version}")
        headers = {
            "Access-Control-Allow-Origin": "*",
            "Content-Security-Policy": "connect-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'self'",
            "X-Content-Type-Options": "nosniff",
        }
        return FileResponse(target, headers=headers)

    dist = Path(web_dist)
    if dist.is_dir():

        @app.get("/{path:path}", include_in_schema=False)
        def client(path: str) -> FileResponse:
            """Built web client: a real file if one exists, else index.html for client-side routes."""
            if path == "api" or path.startswith("api/"):
                raise HTTPException(404, f"no API route /{path}")
            target = (dist / path).resolve()
            if path and target.is_file() and target.is_relative_to(dist.resolve()) and target.name != "index.html":
                return FileResponse(target)
            # Asset names carry a content hash, but index.html doesn't: browsers must recheck it, or
            # after an update they keep running the old client against the new API.
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})

    return app
