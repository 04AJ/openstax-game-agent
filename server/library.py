"""Library API: browse engines, packs, settings, and game data; add settings; pair game data; approve.

    GET  /api/library/{kind}                     latest version of each entry (?status=approved), each with a summary
    GET  /api/library/{kind}/{id}                every version of one entry
    GET  /api/library/{kind}/{id}/v/{version}    one version and its content
    POST /api/library/settings                   a settings preset -> new version (draft)
    POST /api/library/games                      pair engine + pack + settings -> new game data (draft)
    POST /api/library/{kind}/{id}/v/{version}/approve
    GET  /api/library/engines/{id}/v/{version}/overview   gameplay loop, win condition, origin, how to play (?settings=&settings_version=)
    GET  /api/library/packs/{id}/v/{version}/overview     concepts applied and the passages the pack cites (core/overview.py)
    GET  /api/library/packs/{id}/v/{version}/editor       the pack editor's data: the pack, its engine's pack schema, the concept map's
                                                          concepts (with topic colors) and facts, and the passages they cite
    POST /api/library/packs/{id}/v/{version}/check        {pack} -> the problems saving it would be refused for (nothing saved)
    POST /api/library/packs/{id}/v/{version}/edit         {pack, game?} -> a new draft pack version (and the game re-pinned to it), as an edit run

Packs are added by the pipeline; the pack editor saves edited versions of them, never new packs.
An edited pack keeps its version's concept map and extract, and its envelope (game, section,
source, license, ...) is taken from that version: only the game content and the title change.

Engines are added by the pipeline (later steps), not by hand through this API.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.instructions import outdated, shape_problems
from core.library import KINDS, Entry, Library, LibraryError
from core.overview import engine_origin, engine_overview, engine_rules, pack_overview
from core.runs import RunStore
from core.schema import load_schema
from core.topic_colors import topic_colors

Kind = Literal["engines", "packs", "settings", "games"]
# Pack fields the editor never changes: an edited pack keeps its version's (the title is editable).
PACK_ENVELOPE = ("schema_version", "game", "pack_id", "section", "concepts", "source", "license")
Status = Literal["draft", "approved"]


class Ref(BaseModel):
    id: str
    version: int | None = None  # None means the latest version


class NewGameData(BaseModel):
    game_id: str
    title: str
    engine: Ref
    pack: Ref
    settings: Ref
    status: Status = "draft"


class PackEdit(BaseModel):
    pack: dict[str, Any]
    game: Ref | None = None  # game data playing this pack, to re-pin to the edited version


def library_router(library: Library, runs: RunStore, built_in: Callable[[Entry], bool]) -> APIRouter:
    """Every entry the router returns carries `run`: the id of the run that made that version.
    Versions saved with no run (by a script, say) get an `import` run the next time they're listed."""
    router = APIRouter(prefix="/api/library", tags=["library"])

    def fail(err: LibraryError, status: int = 400) -> HTTPException:
        return HTTPException(status, {"message": str(err).split("\n")[0], "issues": err.issues})

    def entry(kind: str, id: str, version: int | None = None):
        try:
            return library.get(kind, id, version)
        except LibraryError as err:
            raise fail(err, 404) from None

    def described(found: Entry) -> dict[str, Any]:
        return {**found.to_dict(), "run": runs.run_for(found.kind, found.id, found.version)}

    def summarized(found) -> dict[str, Any]:
        return {**described(found), "summary": summary(found)}

    def summary(found) -> dict[str, Any]:
        """What the instructor pages show in lists, without fetching every version's content."""
        content = library.read(found)
        if found.kind == "engines":
            builtin = bool(content.get("builtin"))
            return {
                "builtin": builtin,
                "description": content.get("description", ""),
                "instructions": builtin or not shape_problems(content),  # approval needs them (core.instructions)
                "outdated_instructions": not builtin and outdated(content),  # the older long format: Add instructions rewrites it
                "how_to_play": content.get("how_to_play") or [],
            }
        if found.kind == "packs":
            return {"game": content.get("game"), "section": content.get("section"), "species": (content.get("species") or {}).get("name")}
        if found.kind == "settings":
            return {"description": content.get("description", ""), "rules": content.get("rules", {}), "cer": content.get("cer", {}), "concept_focus": content.get("concept_focus", [])}
        return {k: content[k] for k in ("engine", "pack", "settings")}

    @router.get("/engine-rules")
    def all_engine_rules() -> list[dict[str, Any]]:
        """Each engine's rule names and default values (its latest version), for the Settings page."""
        out = []
        for found in library.list("engines"):
            manifest = library.read(found)
            out.append({"id": found.id, "version": found.version, "name": found.name, "rules": engine_rules(manifest, found.path)})
        return out

    @router.get("/{kind}")
    def list_entries(kind: Kind, status: Status | None = None) -> list[dict[str, Any]]:
        runs.adopt(library, built_in)
        return [summarized(e) for e in library.list(kind, status)]

    @router.get("/{kind}/{id}")
    def versions(kind: Kind, id: str) -> dict[str, Any]:
        runs.adopt(library, built_in)
        found = library.versions(kind, id)
        if not found:
            raise HTTPException(404, {"message": f"no {kind} entry {id!r}", "issues": []})
        return {"id": id, "kind": kind, "latest": summarized(found[-1]), "versions": [summarized(e) for e in found]}

    @router.get("/{kind}/{id}/v/{version}")
    def version(kind: Kind, id: str, version: int) -> dict[str, Any]:
        found = entry(kind, id, version)
        runs.adopt(library, built_in)
        body: dict[str, Any] = {"entry": described(found), "content": library.read(found)}
        if kind == "packs":
            body["concepts"] = library.read(found, "concepts.json")
        if kind == "games":
            body["parts"] = {k: described(e) for k, e in library.resolve_game(id, version).items() if k != "game"}
        return body

    @router.get("/engines/{id}/v/{version}/overview")
    def engine_panel(id: str, version: int, settings: str | None = None, settings_version: int | None = None) -> dict[str, Any]:
        found = entry("engines", id, version)
        manifest = library.read(found)
        rules = engine_rules(manifest, found.path)
        cer = None
        if settings:
            preset = library.read(entry("settings", settings, settings_version))
            rules, cer = {**rules, **preset.get("rules", {})}, preset.get("cer")

        def run_of(v: int) -> dict[str, Any] | None:
            made = runs.run_for("engines", id, v)
            return runs.get(made) if made else None

        def parent_of(v: int) -> int | None:
            try:
                return library.get("engines", id, v).parent_version
            except LibraryError:
                return None

        return engine_overview(manifest, rules, engine_origin(manifest, version, run_of, parent_of), cer)

    @router.get("/packs/{id}/v/{version}/overview")
    def pack_panel(id: str, version: int) -> dict[str, Any]:
        found = entry("packs", id, version)
        pack = library.read(found)
        made = runs.run_for("packs", id, version)
        run = runs.get(made) if made else None
        selected = (run or {}).get("request", {}).get("concepts") if run and run.get("kind") == "generate" else None
        body = pack_overview(pack, library.read(found, "concepts.json"), library.read(found, "extract.json"), selected or None)
        try:  # what the engine's packs are made of, to match fact kinds against
            body["engine_content"] = library.read(library.get("engines", pack.get("game", ""))).get("content")
        except LibraryError:
            body["engine_content"] = None
        return body

    def edited(found: Entry, pack: dict[str, Any]) -> dict[str, Any]:
        """An edited pack: the instructor's content and title, this version's envelope."""
        base = library.read(found)
        return {**{k: v for k, v in pack.items() if k not in PACK_ENVELOPE}, **{k: base[k] for k in PACK_ENVELOPE if k in base}}

    def pack_schema(game: str | None) -> dict[str, Any] | None:
        """The JSON Schema of this engine's packs: a generated engine's pack.schema.json (its latest version, which
        checks the packs), or Founders' own."""
        if game == "founders":
            return load_schema("founders-pack")
        try:
            path = library.get("engines", game or "").path / "pack.schema.json"
        except LibraryError:
            return None
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    @router.get("/packs/{id}/v/{version}/editor")
    def pack_editor(id: str, version: int) -> dict[str, Any]:
        found = entry("packs", id, version)
        pack, concepts, extract = library.read(found), library.read(found, "concepts.json"), library.read(found, "extract.json")
        colors = topic_colors(concepts.get("concepts", []))
        facts = concepts.get("facts", [])
        cited = {f.get("passage") for f in facts} | {p for c in concepts.get("concepts", []) for p in c.get("passages", [])}
        return {
            "entry": described(found),
            "pack": pack,
            "envelope": [k for k in PACK_ENVELOPE if k in pack],
            "schema": pack_schema(pack.get("game")),
            "concepts": [
                {k: c.get(k) for k in ("id", "name", "summary", "passages", "primary_passage", "adapter")} | {"color": colors[c["id"]]["color"]}
                for c in concepts.get("concepts", [])
            ],
            "facts": facts,
            "passages": {
                p["id"]: {"text": p.get("text", ""), "heading_path": p.get("heading_path", []), "kind": p.get("kind")}
                for p in extract.get("passages", [])
                if p.get("id") in cited
            },
        }

    @router.post("/packs/{id}/v/{version}/check")
    def check_pack(id: str, version: int, body: PackEdit) -> dict[str, Any]:
        found = entry("packs", id, version)
        try:
            problems = library.check_pack(edited(found, body.pack), library.read(found, "concepts.json"), library.read(found, "extract.json"))
        except LibraryError as err:
            problems = err.issues or [str(err)]
        return {"problems": problems}

    @router.post("/packs/{id}/v/{version}/edit")
    def edit_pack(id: str, version: int, body: PackEdit) -> dict[str, Any]:
        found = entry("packs", id, version)
        pack = edited(found, body.pack)
        if pack == library.read(found):
            raise HTTPException(400, {"message": "nothing changed", "issues": []})
        game = None
        if body.game:
            game = entry("games", body.game.id, body.game.version)
            pinned = library.read(game)
            if pinned["pack"]["id"] != id:
                raise HTTPException(400, {"message": f"game {game.id!r} does not play pack {id!r}", "issues": []})
        try:
            saved = library.put_pack(id, pack, library.read(found, "concepts.json"), library.read(found, "extract.json"))
        except LibraryError as err:
            raise fail(err) from None
        outputs: dict[str, Any] = {"pack": saved.ref()}
        warnings: list[str] = []
        repinned = None
        if game:
            try:
                repinned = library.pair(
                    game.id,
                    game.name,
                    (pinned["engine"]["id"], pinned["engine"]["version"]),
                    (id, saved.version),
                    (pinned["settings"]["id"], pinned["settings"]["version"]),
                )
                outputs["game"] = repinned.ref()
            except LibraryError as err:
                warnings.append(f"the pack was saved, but game {game.id!r} could not be re-pinned to it: {err}")
        request = {
            "title": f"Edited {found.name}",
            "note": f"Edited in the pack editor from pack {id} v{version}" + (f"; game {game.id} re-pinned to v{saved.version}" if repinned else ""),
            "pack": found.ref(),
            **({"game_id": game.id} if game else {}),
        }
        run = runs.record("edit", request, outputs)
        return {
            "run": run["id"],
            "pack": described(saved),
            "game": described(repinned) if repinned else None,
            "warnings": warnings,
        }

    @router.post("/settings")
    def add_settings(settings: dict[str, Any], status: Status = "draft") -> dict[str, Any]:
        try:
            saved = library.put_settings(settings, status)
        except LibraryError as err:
            raise fail(err) from None
        runs.record("settings", {"title": saved.name, **settings}, {"settings": saved.ref()})
        return described(saved)

    @router.post("/games")
    def add_game_data(body: NewGameData) -> dict[str, Any]:
        try:
            saved = library.pair(
                body.game_id,
                body.title,
                (body.engine.id, body.engine.version),
                (body.pack.id, body.pack.version),
                (body.settings.id, body.settings.version),
                body.status,
            )
        except LibraryError as err:
            raise fail(err) from None
        pinned = library.read(saved)
        runs.record("pair", {"title": body.title, "game_id": body.game_id, **{k: pinned[k] for k in ("engine", "pack", "settings")}}, {"game": saved.ref()})
        return described(saved)

    @router.post("/{kind}/{id}/v/{version}/approve")
    def approve(kind: Kind, id: str, version: int) -> dict[str, Any]:
        entry(kind, id, version)
        try:
            return described(library.approve(kind, id, version))
        except LibraryError as err:
            raise fail(err) from None

    assert set(KINDS) == set(Kind.__args__)  # keep the route enum in step with the store
    return router
