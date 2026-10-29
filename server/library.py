"""Library API: browse engines, packs, settings, and game data; add settings; pair game data; approve.

    GET  /api/library/{kind}                     latest version of each entry (?status=approved), each with a summary
    GET  /api/library/{kind}/{id}                every version of one entry
    GET  /api/library/{kind}/{id}/v/{version}    one version and its content
    POST /api/library/settings                   a settings preset -> new version (draft)
    POST /api/library/games                      pair engine + pack + settings -> new game data (draft)
    POST /api/library/{kind}/{id}/v/{version}/approve

Packs and engines are added by the pipeline (later steps), not by hand through this API.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.instructions import shape_problems
from core.library import KINDS, Library, LibraryError

Kind = Literal["engines", "packs", "settings", "games"]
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


def library_router(library: Library) -> APIRouter:
    router = APIRouter(prefix="/api/library", tags=["library"])

    def fail(err: LibraryError, status: int = 400) -> HTTPException:
        return HTTPException(status, {"message": str(err).split("\n")[0], "issues": err.issues})

    def entry(kind: str, id: str, version: int | None = None):
        try:
            return library.get(kind, id, version)
        except LibraryError as err:
            raise fail(err, 404) from None

    def summarized(found) -> dict[str, Any]:
        return {**found.to_dict(), "summary": summary(found)}

    def summary(found) -> dict[str, Any]:
        """What the instructor pages show in lists, without fetching every version's content."""
        content = library.read(found)
        if found.kind == "engines":
            builtin = bool(content.get("builtin"))
            return {
                "builtin": builtin,
                "description": content.get("description", ""),
                "instructions": builtin or not shape_problems(content),  # approval needs them (core.instructions)
                "how_to_play": content.get("how_to_play") or [],
            }
        if found.kind == "packs":
            return {"game": content.get("game"), "section": content.get("section"), "species": (content.get("species") or {}).get("name")}
        if found.kind == "settings":
            return {"description": content.get("description", ""), "rules": content.get("rules", {}), "cer": content.get("cer", {}), "misconception_focus": content.get("misconception_focus", [])}
        return {k: content[k] for k in ("engine", "pack", "settings")}

    @router.get("/{kind}")
    def list_entries(kind: Kind, status: Status | None = None) -> list[dict[str, Any]]:
        return [summarized(e) for e in library.list(kind, status)]

    @router.get("/{kind}/{id}")
    def versions(kind: Kind, id: str) -> dict[str, Any]:
        found = library.versions(kind, id)
        if not found:
            raise HTTPException(404, {"message": f"no {kind} entry {id!r}", "issues": []})
        return {"id": id, "kind": kind, "latest": summarized(found[-1]), "versions": [summarized(e) for e in found]}

    @router.get("/{kind}/{id}/v/{version}")
    def version(kind: Kind, id: str, version: int) -> dict[str, Any]:
        found = entry(kind, id, version)
        body: dict[str, Any] = {"entry": found.to_dict(), "content": library.read(found)}
        if kind == "packs":
            body["concepts"] = library.read(found, "concepts.json")
        if kind == "games":
            body["parts"] = {k: e.to_dict() for k, e in library.resolve_game(id, version).items() if k != "game"}
        return body

    @router.post("/settings")
    def add_settings(settings: dict[str, Any], status: Status = "draft") -> dict[str, Any]:
        try:
            return library.put_settings(settings, status).to_dict()
        except LibraryError as err:
            raise fail(err) from None

    @router.post("/games")
    def add_game_data(body: NewGameData) -> dict[str, Any]:
        try:
            return library.pair(
                body.game_id,
                body.title,
                (body.engine.id, body.engine.version),
                (body.pack.id, body.pack.version),
                (body.settings.id, body.settings.version),
                body.status,
            ).to_dict()
        except LibraryError as err:
            raise fail(err) from None

    @router.post("/{kind}/{id}/v/{version}/approve")
    def approve(kind: Kind, id: str, version: int) -> dict[str, Any]:
        entry(kind, id, version)
        try:
            return library.approve(kind, id, version).to_dict()
        except LibraryError as err:
            raise fail(err) from None

    assert set(KINDS) == set(Kind.__args__)  # keep the route enum in step with the store
    return router
