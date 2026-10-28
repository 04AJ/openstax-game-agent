"""Instructor API: preview a section's concepts, start pipeline runs, follow them, duplicate them.

    GET  /api/instructor/status                 is the pipeline available (Claude credentials)?
    POST /api/instructor/preview-concepts       {section, ref?} -> the section's concept map, summarized
    POST /api/instructor/runs                   a generation request -> a queued run (runs in the background)
    GET  /api/instructor/runs                   every run, newest first
    GET  /api/instructor/runs/{id}              one run: status, stage, report, outputs
    POST /api/instructor/runs/{id}/duplicate    a copy of the run's request to edit and resubmit
    POST /api/instructor/suggest-engines        {query, claude?} -> engines ranked by fit for a section, chapter, unit, or topic
    POST /api/instructor/research-game          {query} -> engine briefs for a new kind of game, researched on the web (when no engine fits)

A run that succeeds leaves its pack and game data as library drafts; approve them through
the library API. Previews and runs share the runner's concept map cache, so previewing a
section first makes its run faster.
"""

from __future__ import annotations

import copy
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.library import Library
from core.pipeline import ExtractStageError, GenerationError, RequestError, Runner
from core.pipeline.book_index import load_index
from core.pipeline.engine_fit import PATTERN_LABELS, ScopeError, claude_ranking, rank_engines, resolve_scope
from core.pipeline.game_research import research_new_game


class Preview(BaseModel):
    section: str
    ref: str | None = None


class Suggest(BaseModel):
    query: str
    claude: bool | None = None  # None: ask Claude whenever the server has credentials


class Research(BaseModel):
    query: str


def instructor_router(runner: Runner | None, library: Library, unavailable_reason: str | None, model: str | None) -> APIRouter:
    router = APIRouter(prefix="/api/instructor", tags=["instructor"])

    def need_runner() -> Runner:
        if runner is None:
            raise HTTPException(503, {"message": unavailable_reason or "The pipeline is not configured.", "issues": []})
        return runner

    def find(run_id: str) -> dict[str, Any]:
        run = need_runner().get(run_id)
        if run is None:
            raise HTTPException(404, {"message": f"no run {run_id!r}", "issues": []})
        return run

    @router.get("/status")
    def status() -> dict[str, Any]:
        return {"pipeline": runner is not None, "reason": None if runner else unavailable_reason, "model": model}

    @router.post("/preview-concepts")
    def preview(body: Preview) -> dict[str, Any]:
        """Extract the section and map its concepts (slow the first time; cached after)."""
        try:
            extract, mapped = need_runner().concept_map(body.section, body.ref)
        except ExtractStageError as err:
            raise HTTPException(400, {"message": str(err), "issues": []}) from None
        except GenerationError as err:
            issues = err.attempts[-1].issues if err.attempts else []
            raise HTTPException(502, {"message": str(err).split("\n")[0], "issues": issues}) from None
        concepts = mapped.concepts
        fact_counts: dict[str, int] = {}
        for fact in concepts.get("facts", []):
            fact_counts[fact["concept"]] = fact_counts.get(fact["concept"], 0) + 1
        listed = [
            {
                "id": c["id"],
                "name": c["name"],
                "adapter": c.get("adapter"),
                "computed": bool(c.get("adapter")),
                "calculator": PATTERN_LABELS.get(c["adapter"], c["adapter"]) if c.get("adapter") else None,
                "facts": fact_counts.get(c["id"], 0),
                "objectives": c.get("objectives", []),
                "summary": c.get("summary", ""),
            }
            for c in concepts["concepts"]
        ]
        return {
            "section": concepts["section"],
            "commit": extract["source"].get("commit"),
            "learning_objectives": concepts["learning_objectives"],
            "concepts": listed,
            "misconceptions": [{"id": m["id"], "concept": m["concept"], "wrong_idea": m.get("wrong_idea", "")} for m in concepts["misconceptions"]],
            "counts": {
                "concepts": len(listed),
                "computed": sum(c["computed"] for c in listed),
                "facts": sum(fact_counts.values()),
                "teachable": sum(1 for c in listed if c["computed"] or c["facts"]),
            },
            "warnings": mapped.warnings,
        }

    @router.post("/suggest-engines")
    def suggest(body: Suggest) -> dict[str, Any]:
        """Engines ranked by how well they fit a section ("12.2"), chapter ("12"), unit ("unit 3"),
        or topic. The pre-score is instant and free; Claude then judges which fit and orders them
        with reasons, by default whenever the server has credentials (`claude: false` skips it,
        `claude: true` requires it)."""
        try:
            scope = resolve_scope(body.query, load_index())
        except ScopeError as err:
            raise HTTPException(400, {"message": str(err), "issues": []}) from None
        result = rank_engines(scope, library)
        ask = body.claude if body.claude is not None else runner is not None
        if ask and result["engines"] and result["note"] is None:
            try:
                result = claude_ranking(need_runner().llm, scope, result)
            except GenerationError as err:
                issues = err.attempts[-1].issues if err.attempts else []
                raise HTTPException(502, {"message": str(err).split("\n")[0], "issues": issues}) from None
        return result

    @router.post("/research-game")
    def research(body: Research) -> dict[str, Any]:
        """Two or three engine briefs for a new kind of game for this part of the book, researched
        by Claude with web search (a minute or two). Approving one starts a new-engine run that
        carries the brief."""
        runner_ = need_runner()
        try:
            scope = resolve_scope(body.query, load_index())
        except ScopeError as err:
            raise HTTPException(400, {"message": str(err), "issues": []}) from None
        ranking = rank_engines(scope, library)
        if ranking["note"]:
            raise HTTPException(400, {"message": ranking["note"], "issues": []})
        try:
            found = research_new_game(runner_.llm, scope, ranking)
        except GenerationError as err:
            issues = err.attempts[-1].issues if err.attempts else []
            raise HTTPException(502, {"message": str(err).split("\n")[0], "issues": issues}) from None
        return {"scope": ranking["scope"], **found.to_dict()}

    @router.post("/runs")
    def start(request: dict[str, Any]) -> dict[str, Any]:
        try:
            return need_runner().start(request)
        except RequestError as err:
            raise HTTPException(422, {"message": "invalid generation request", "issues": err.problems}) from None

    @router.get("/runs")
    def runs() -> list[dict[str, Any]]:
        return need_runner().list()

    @router.get("/runs/{run_id}")
    def run(run_id: str) -> dict[str, Any]:
        return find(run_id)

    @router.post("/runs/{run_id}/duplicate")
    def duplicate(run_id: str) -> dict[str, Any]:
        """The run's request with a game id and title not yet in the library, ready to edit and submit."""
        request = copy.deepcopy(find(run_id)["request"])
        base, n = request["game_id"], 2
        while library.exists("games", f"{base}-{n}") or library.exists("packs", f"{base}-{n}"):
            n += 1
        request["game_id"] = f"{base}-{n}"
        request["title"] = f"{request['title']} ({n})"
        return {"request": request, "from_run": run_id}

    return router
