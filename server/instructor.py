"""Instructor API: preview a section's concepts, start pipeline runs, follow them, duplicate them.

    GET  /api/instructor/status                 is the pipeline available (Claude credentials)?
    POST /api/instructor/preview-concepts       {section, ref?} -> a preview job (done at once when the section is already mapped)
    GET  /api/instructor/preview-concepts/{id}  one preview job: working, done (with the summarized concept map), or failed
    POST /api/instructor/runs                   a generation request -> a queued run (runs in the background)
    GET  /api/instructor/runs                   every run, newest first
    GET  /api/instructor/runs/{id}              one run: status, stage, report, outputs
    POST /api/instructor/runs/{id}/duplicate    a copy of the run's request to edit and resubmit
    POST /api/instructor/suggest-engines        {query, claude?} -> engines ranked by fit for a section, chapter, unit, or topic
    POST /api/instructor/research-game          {query} -> engine briefs for a new kind of game, researched on the web (when no engine fits)

A run that succeeds leaves its pack and game data as library drafts; approve them through
the library API. Previews and runs share the runner's concept map cache, so previewing a
section first makes its run faster. Mapping a section takes minutes, so a preview is a background
job that the page polls, like a run: no request stays open long enough for a browser to give up.
Jobs live in memory, as the concept map cache does.
"""

from __future__ import annotations

import copy
import re
import threading
import time
import uuid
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


PREVIEW_WAIT = 1.0  # seconds a preview request waits for its job, so an already-mapped section answers at once
PREVIEW_JOBS_KEPT = 50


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

    previews: dict[str, dict[str, Any]] = {}  # job id -> job, oldest first
    working: dict[tuple[str, str | None], str] = {}  # (section, ref) -> the job mapping it now
    preview_lock = threading.Lock()

    def summarize(extract: dict[str, Any], mapped: Any) -> dict[str, Any]:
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

    def map_in_background(job_id: str, key: tuple[str, str | None]) -> None:
        try:
            extract, mapped = need_runner().concept_map(*key)
            outcome: dict[str, Any] = {"status": "done", "preview": summarize(extract, mapped)}
        except ExtractStageError as err:
            outcome = {"status": "failed", "error": {"message": str(err), "issues": []}}
        except GenerationError as err:
            issues = err.attempts[-1].issues if err.attempts else []
            outcome = {"status": "failed", "error": {"message": str(err).split("\n")[0], "issues": issues}}
        except Exception as err:  # noqa: BLE001 - reported to the page instead of lost in a thread
            outcome = {"status": "failed", "error": {"message": f"the preview failed: {err}", "issues": []}}
        with preview_lock:
            previews[job_id].update(outcome, finished=time.time())
            working.pop(key, None)

    def preview_job(job_id: str) -> dict[str, Any]:
        with preview_lock:
            return copy.deepcopy(previews[job_id])

    @router.post("/preview-concepts")
    def preview(body: Preview) -> dict[str, Any]:
        """Start mapping the section's concepts in the background (or join the job already
        mapping it). Waits briefly, so a section that's already mapped comes back done."""
        need_runner()
        section = body.section.strip()
        if not re.fullmatch(r"\d+\.\d+", section):
            raise HTTPException(400, {"message": f'section must look like "12.2", not {body.section!r}', "issues": []})
        key = (section, body.ref)
        with preview_lock:
            job_id = working.get(key)
            if job_id is None:
                job_id = uuid.uuid4().hex[:12]
                previews[job_id] = {"id": job_id, "section": section, "ref": body.ref, "status": "working",
                                    "started": time.time(), "finished": None, "preview": None, "error": None}
                working[key] = job_id
                while len(previews) > PREVIEW_JOBS_KEPT:
                    oldest = next((i for i, job in previews.items() if job["status"] != "working"), None)
                    if oldest is None:
                        break
                    del previews[oldest]
                thread = threading.Thread(target=map_in_background, args=(job_id, key), daemon=True, name=f"preview-{section}")
                thread.start()
        deadline = time.time() + PREVIEW_WAIT
        while time.time() < deadline and preview_job(job_id)["status"] == "working":
            time.sleep(0.02)
        return preview_job(job_id)

    @router.get("/preview-concepts/{job_id}")
    def preview_status(job_id: str) -> dict[str, Any]:
        """One preview job, for the page to poll until it's done or failed."""
        need_runner()
        if job_id not in previews:
            raise HTTPException(404, {"message": f"no preview {job_id!r} (previews are forgotten when the server restarts)", "issues": []})
        return preview_job(job_id)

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
