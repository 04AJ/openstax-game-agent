"""Instructor API: preview a section's concepts, start pipeline runs, follow them, duplicate them.

    GET  /api/instructor/status                 is the pipeline available (Claude credentials)?
    POST /api/instructor/preview-concepts       {section, ref?} -> a preview job (done at once when the section is already mapped)
    GET  /api/instructor/preview-concepts/{id}  one preview job: working, done (with the summarized concept map), or failed
    POST /api/instructor/runs                   a generation request -> a queued run (runs in the background)
    GET  /api/instructor/runs                   every run, newest first (?kind=generate, pair, settings, import, built-in); no Claude needed
    GET  /api/instructor/runs/{id}              one run: status, stage, report, outputs
    POST /api/instructor/runs/{id}/duplicate    a copy of the run's request to edit and resubmit
    POST /api/instructor/suggest-engines        {query, claude?} -> engines ranked by fit for a section, chapter, unit, or topic
    POST /api/instructor/research-game          {query} -> a research job: engine briefs for a new kind of game, researched on the web
    GET  /api/instructor/research-game/{id}     one research job: working, done (with the briefs), or failed
    POST /api/instructor/engines/{id}/v/{n}/instructions  a job: Claude writes how-to-play instructions for an engine
                                                that has none; the result is the engine's next draft version
    GET  /api/instructor/instructions/{job id}  one instructions job: working, done (with the new version), or failed

A run that succeeds leaves its pack and game data as library drafts; approve them through
the library API. Previews and runs share the runner's concept map cache, so previewing a
section first makes its run faster, and ranking and research read a previewed section's concept
map instead of estimating its facts. Mapping a section and researching games take minutes, so
both are background jobs (server/jobs.py) that the page polls, like a run: no request stays open
long enough for a browser to give up. Jobs live in memory, as the concept map cache does.
"""

from __future__ import annotations

import copy
import re
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core.instructions import shape_problems
from core.library import Library, LibraryError
from core.pipeline import ExtractStageError, GenerationError, NeedsClaude, RequestError, Runner
from core.pipeline.book_index import load_index
from core.pipeline.engine_fit import PATTERN_LABELS, ScopeError, claude_ranking, rank_engines, resolve_scope
from core.pipeline.game_research import research_new_game
from core.pipeline.instructions_gen import write_instructions
from core.runs import KINDS as RUN_KINDS, RunStore

from .jobs import JobBoard, JobFailed


class Preview(BaseModel):
    section: str
    ref: str | None = None


PREVIEW_WAIT = 1.0  # seconds a preview request waits for its job, so an already-mapped section answers at once
RESEARCH_WAIT = 1.0


class Suggest(BaseModel):
    query: str
    claude: bool | None = None  # None: ask Claude whenever the server has credentials


class Research(BaseModel):
    query: str


def instructor_router(runner: Runner | None, runs: RunStore, library: Library, unavailable_reason: str | None, model: str | None) -> APIRouter:
    router = APIRouter(prefix="/api/instructor", tags=["instructor"])

    claude = runner is not None and runner.llm is not None

    def need_runner() -> Runner:
        """The runner with Claude: everything but previews of stored concept maps needs it."""
        if not claude:
            raise HTTPException(503, {"message": unavailable_reason or "The pipeline is not configured.", "issues": []})
        return runner

    def need_previews() -> Runner:
        """The runner, with or without Claude: stored concept maps preview without it."""
        if runner is None:
            raise HTTPException(503, {"message": unavailable_reason or "The pipeline is not configured.", "issues": []})
        return runner

    def find(run_id: str) -> dict[str, Any]:
        run = runs.get(run_id)
        if run is None:
            raise HTTPException(404, {"message": f"no run {run_id!r}", "issues": []})
        return run

    @router.get("/status")
    def status() -> dict[str, Any]:
        """`pipeline`: Claude is available. `mapped`: sections that preview at once, even without it."""
        return {
            "pipeline": claude,
            "reason": None if claude else unavailable_reason,
            "model": model,
            "mapped": runner.mapped_sections() if runner is not None else [],
        }

    previews = JobBoard("preview", "preview")
    researches = JobBoard("research", "research")
    instructing = JobBoard("instructions", "engine")

    def failure(err: GenerationError) -> JobFailed:
        return JobFailed(str(err).split("\n")[0], err.attempts[-1].issues if err.attempts else [])

    def mapped_now() -> dict[str, dict[str, Any]]:
        """Concept maps the runner already holds (previews and runs), by section number."""
        return runner.cached_concept_maps() if runner is not None else {}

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

    def job_or_404(board: JobBoard, job_id: str) -> dict[str, Any]:
        need_previews() if board is previews else need_runner()
        job = board.get(job_id)
        if job is None:
            raise HTTPException(404, {"message": f"no {board.name} {job_id!r} ({board.name} jobs are forgotten when the server restarts)", "issues": []})
        return job

    @router.post("/preview-concepts")
    def preview(body: Preview) -> dict[str, Any]:
        """Start mapping the section's concepts in the background (or join the job already
        mapping it). Waits briefly, so a section that's already mapped comes back done."""
        runner_ = need_previews()
        section = body.section.strip()
        if not re.fullmatch(r"\d+\.\d+", section):
            raise HTTPException(400, {"message": f'section must look like "12.2", not {body.section!r}', "issues": []})

        def work() -> dict[str, Any]:
            try:
                return summarize(*runner_.concept_map(section, body.ref))
            except (ExtractStageError, NeedsClaude) as err:
                raise JobFailed(str(err)) from None
            except GenerationError as err:
                raise failure(err) from None

        return previews.start((section, body.ref), work, wait=PREVIEW_WAIT, section=section, ref=body.ref)

    @router.get("/preview-concepts/{job_id}")
    def preview_status(job_id: str) -> dict[str, Any]:
        """One preview job, for the page to poll until it's done or failed."""
        return job_or_404(previews, job_id)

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
        result = rank_engines(scope, library, mapped_now())
        ask = body.claude if body.claude is not None else claude
        if ask and result["engines"] and result["note"] is None:
            try:
                result = claude_ranking(need_runner().llm, scope, result)
            except GenerationError as err:
                issues = err.attempts[-1].issues if err.attempts else []
                raise HTTPException(502, {"message": str(err).split("\n")[0], "issues": issues}) from None
        return result

    @router.post("/research-game")
    def research(body: Research) -> dict[str, Any]:
        """Start researching two or three engine briefs for a new kind of game for this part of
        the book (Claude with web search, a minute or two), or join the research already running
        for it. Returns the job; the page polls it. Approving a brief starts a new-engine run that
        carries it. A previewed section is judged by its concept map."""
        runner_ = need_runner()
        try:
            scope = resolve_scope(body.query, load_index())
        except ScopeError as err:
            raise HTTPException(400, {"message": str(err), "issues": []}) from None
        ranking = rank_engines(scope, library, mapped_now())
        if ranking["note"]:
            raise HTTPException(400, {"message": ranking["note"], "issues": []})

        def work() -> dict[str, Any]:
            try:
                found = research_new_game(runner_.llm, scope, ranking)
            except GenerationError as err:
                raise failure(err) from None
            return {"scope": ranking["scope"], **found.to_dict()}

        key = tuple(s["number"] for s in scope.sections)
        return researches.start(key, work, wait=RESEARCH_WAIT, query=body.query.strip(), label=scope.label)

    @router.get("/research-game/{job_id}")
    def research_status(job_id: str) -> dict[str, Any]:
        """One research job, for the page to poll until it's done or failed."""
        return job_or_404(researches, job_id)

    @router.post("/engines/{engine_id}/v/{version}/instructions")
    def add_instructions(engine_id: str, version: int) -> dict[str, Any]:
        """Start writing instructions on how to play for an engine version that has none, checked
        by the sandbox gates on the engine's latest pack. The job's result is the new draft version."""
        runner_ = need_runner()
        try:
            engine = library.get("engines", engine_id, version)
        except LibraryError as err:
            raise HTTPException(404, {"message": str(err), "issues": []}) from None
        manifest = library.read(engine)
        if manifest.get("builtin"):
            raise HTTPException(400, {"message": f"{engine.name} is built in and shows its own walkthrough", "issues": []})
        if not shape_problems(manifest):
            raise HTTPException(400, {"message": f"{engine.name} v{version} already has instructions on how to play", "issues": []})
        packs = [p for p in library.list("packs") if library.read(p).get("game") == engine_id]
        if not packs:
            raise HTTPException(400, {"message": f"{engine.name} has no pack to check instructions against", "issues": []})
        pack_entry = packs[0]

        def work() -> dict[str, Any]:
            try:
                result = write_instructions(
                    runner_.llm,
                    engine.path,
                    library.read(pack_entry),
                    library.read(pack_entry, "concepts.json"),
                    library.read(pack_entry, "extract.json"),
                )
            except GenerationError as err:
                raise failure(err) from None
            files = {
                p.relative_to(engine.path).as_posix(): p.read_bytes()
                for p in engine.path.rglob("*")
                if p.is_file() and p.name not in ("manifest.json", "entry.json") and "__pycache__" not in p.parts
            }
            saved = library.put_engine(result.manifest, "draft", files=files)
            return {**saved.to_dict(), "how_to_play": result.manifest["how_to_play"], "usage": result.usage, "attempts": len(result.attempts)}

        return instructing.start((engine_id, version), work, engine_id=engine_id, version=version, name=engine.name)

    @router.get("/instructions/{job_id}")
    def instructions_status(job_id: str) -> dict[str, Any]:
        """One instructions job, for the page to poll until it's done or failed."""
        return job_or_404(instructing, job_id)

    @router.post("/runs")
    def start(request: dict[str, Any]) -> dict[str, Any]:
        try:
            return need_runner().start(request)
        except RequestError as err:
            raise HTTPException(422, {"message": "invalid generation request", "issues": err.problems}) from None

    @router.get("/runs")
    def list_runs(kind: str | None = None) -> list[dict[str, Any]]:
        """Every run, newest first (`?kind=generate` for one kind). Needs no Claude: the run
        pages are where every library version is reviewed and approved."""
        if kind is not None and kind not in RUN_KINDS:
            raise HTTPException(400, {"message": f"unknown run kind {kind!r}", "issues": list(RUN_KINDS)})
        return runs.list(kind)

    @router.get("/runs/{run_id}")
    def run(run_id: str) -> dict[str, Any]:
        return find(run_id)

    @router.post("/runs/{run_id}/duplicate")
    def duplicate(run_id: str) -> dict[str, Any]:
        """The run's request with a game id and title not yet in the library, ready to edit and submit."""
        found = find(run_id)
        if found["kind"] != "generate":
            raise HTTPException(400, {"message": "only generated runs can be duplicated", "issues": []})
        request = copy.deepcopy(found["request"])
        base, n = request["game_id"], 2
        while library.exists("games", f"{base}-{n}") or library.exists("packs", f"{base}-{n}"):
            n += 1
        request["game_id"] = f"{base}-{n}"
        request["title"] = f"{request['title']} ({n})"
        return {"request": request, "from_run": run_id}

    return router
