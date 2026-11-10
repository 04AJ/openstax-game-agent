"""The pipeline runner: generation request -> extract -> concept map -> [adapters] -> [engine] -> pack -> library drafts.

Each run gets a directory (request.json, extract.json, concepts.json, pack.json,
report.json) and a `generate` row in the runs table (core.runs.RunStore), updated as stages finish. A run ends
"succeeded" (the pack and its game data are saved as library drafts for an instructor to
review and approve) or "failed" (the report says which stage failed and why, including
every validation problem from the last attempt).

A concept map with `needs_adapter` concepts adds an "adapters" stage: core.pipeline.adapter_writer
writes, gates and saves each generated adapter (packs/adapters/<book>/, unapproved until a person
approves it) and switches its concepts over; every later stage uses that concept map. The whole
run may use unapproved adapters (calculators.allow_unapproved); students can't, and the library
refuses to approve a pack or game that needs one.

A request for a new engine adds a "design" stage first: Xinghe's concept-game-mapper
(core.pipeline.design) designs the game from the concept map, with the game-idea-scout as its
fallback, and its design becomes the engine brief (merged with any researched brief). Then an
"engine" stage: core.pipeline.engine_gen writes and gates the
engine (and its UI, when Node.js is available), it is saved as a draft engine, and its validated
example pack becomes the run's pack. A request for an existing generated engine builds the pack
with builders/generated.py from that engine's latest version.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Iterable

from jsonschema import Draft202012Validator

from core.calculators import allow_unapproved
from core.library import Library, LibraryError
from core.runs import RunStore
from core.schema import load_schema

from .adapter_writer import needed_adapters, write_adapters
from .builders import BuildError, get_builder
from .design import design_game
from .engine_gen import generate_engine, slugify
from .screen_builder import build_screen, needs_screen
from .concept_map import ConceptMapResult, adapter_concepts, build_concept_map, teachable_concepts
from .extract import ExtractStageError, extract_section
from .llm import GenerationError, StructuredLLM

STAGES = ("extract", "concepts", "adapters", "design", "screen-design", "engine", "pack", "save")
LOW_COVERAGE = 2  # fewer concepts with facts or a calculator than this gets a warning in the report

class RequestError(ValueError):
    """The generation request is invalid; no run is created."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("invalid generation request: " + "; ".join(problems))


class Runner:
    def __init__(
        self,
        library: Library,
        llm: StructuredLLM,
        runs_root: str | Path,
        db_path: str | Path = ":memory:",
        extract: Callable[..., dict[str, Any]] = extract_section,
        ui_builder: Callable[[Path], list[str]] | None | str = "auto",
        runs: RunStore | None = None,
        reserved_engine_ids: Iterable[str] = (),
    ):
        """`ui_builder` builds generated engines' UIs: "auto" (core.sandbox.ui_build when Node.js
        is available), None (no UI build), or a function engine_dir -> problems. `runs` is the run
        store to use (the server shares one with the library pages); by default one on `db_path`.
        `reserved_engine_ids` are ids a new engine may never take (the server passes its built-in engines')."""
        self.library = library
        self.llm = llm
        self.runs_root = Path(runs_root)
        self.extract = extract
        if ui_builder == "auto":
            from core.sandbox.ui_build import build_ui, ui_build_unavailable_reason

            ui_builder = None if ui_build_unavailable_reason() else build_ui
        self.ui_builder = ui_builder
        self.runs = runs or RunStore(db_path)
        self.reserved_engine_ids = frozenset(reserved_engine_ids)
        self._map_lock = threading.Lock()  # one concept map generation at a time, so a section is mapped once
        self._concept_cache: dict[tuple[str, str | None], ConceptMapResult] = {}
        self.runs.fail_interrupted(_alive)

    # ----------------------------------------------------------------------- runs

    def create(self, request: dict[str, Any]) -> str:
        """Validate the request and record a queued run. Raises RequestError."""
        problems = [e.message for e in Draft202012Validator(load_schema("generation-request")).iter_errors(request)]
        if problems:
            raise RequestError(problems)
        run_id = self.runs.create("generate", request)
        folder = self.runs_root / run_id
        folder.mkdir(parents=True)
        _write(folder / "request.json", request)
        return run_id

    def get(self, run_id: str) -> dict[str, Any] | None:
        return self.runs.get(run_id)

    def list(self, kind: str | None = None) -> list[dict[str, Any]]:
        return self.runs.list(kind)

    def start(self, request: dict[str, Any]) -> dict[str, Any]:
        """Create a run and execute it in a background thread. Returns the queued run."""
        run_id = self.create(request)
        threading.Thread(target=self._execute_quietly, args=(run_id,), name=f"run-{run_id}", daemon=True).start()
        return self.get(run_id)

    def submit(self, request: dict[str, Any]) -> dict[str, Any]:
        """Create a run and execute it now (the server runs `execute` in a background thread instead)."""
        run_id = self.create(request)
        self.execute(run_id)
        return self.get(run_id)

    # ----------------------------------------------------------------------- stages

    def cached_concept_maps(self) -> dict[str, dict[str, Any]]:
        """The concept maps already made (by previews and runs), by section number. Never maps
        anything, and doesn't wait for a mapping in progress."""
        return {section: result.concepts for (section, _commit), result in list(self._concept_cache.items())}

    def concept_map(self, section: str, ref: str | None = None) -> tuple[dict[str, Any], ConceptMapResult]:
        """Extract + concept map for a section, cached per (section, commit). Also used for previews."""
        extract = self.extract(section, ref)
        key = (section, extract["source"].get("commit"))
        with self._map_lock:
            if key not in self._concept_cache:
                self._concept_cache[key] = build_concept_map(self.llm, extract)
        return extract, self._concept_cache[key]

    def execute(self, run_id: str) -> None:
        run = self.get(run_id)
        request, report = run["request"], run["report"]
        folder = self.runs_root / run_id
        self._update(run_id, status="running", owner=os.getpid())
        at = {"stage": "extract"}

        def start(stage: str) -> None:
            at["stage"] = stage
            self._update(run_id, stage=stage)

        def record(name: str, status: str, **fields: Any) -> None:
            self._stage(run_id, report, name, status, **fields)

        try:
            self._stages(request, report, folder, start, record, save=True)
            self._update(run_id, status="succeeded", error=None)
        except STAGE_ERRORS as err:
            record(at["stage"], "failed", **_failure(err))
            self._update(run_id, status="failed", error=str(err).split("\n")[0])
        except Exception as err:  # a bug, not a bad request: record it so the run never hangs in "running"
            record(at["stage"], "failed", issues=[f"{type(err).__name__}: {err}"])
            self._update(run_id, status="failed", error=f"internal error in stage {at['stage']}: {type(err).__name__}: {err}")
            raise
        finally:
            _write(folder / "report.json", report)

    def rehearse(self, request: dict[str, Any], folder: str | Path, stop_after: str | None = None) -> tuple[dict[str, Any], Exception | None]:
        """Run a request's stages with no run record and nothing saved to the library.

        Returns the report so far and the error that stopped it (None if every stage passed, or
        every stage up to `stop_after`, after which it stops: `report["stopped_after"]`).
        Claude Code uses this (server/pipeline_cli.py) to find the next document to write: with
        core.pipeline.handoff, a stage still waiting for its document fails with AwaitingDocument.
        Raises RequestError for an invalid request."""
        problems = [e.message for e in Draft202012Validator(load_schema("generation-request")).iter_errors(request)]
        if problems:
            raise RequestError(problems)
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        report: dict[str, Any] = {"stages": [], "outputs": {}}
        at = {"stage": "extract"}

        def start(stage: str) -> None:
            at["stage"] = stage

        def record(name: str, status: str, **fields: Any) -> None:
            entry = _stage_entry(name, status, **fields)
            report["stages"] = [s for s in report["stages"] if s["name"] != name] + [entry]
            if name == stop_after and status == "ok":
                raise _Stop

        try:
            self._stages(request, report, folder, start, record, save=False)
        except _Stop:
            report["stopped_after"] = stop_after
        except STAGE_ERRORS as err:
            record(at["stage"], "failed", **_failure(err))
            return report, err
        return report, None

    def _stages(
        self,
        request: dict[str, Any],
        report: dict[str, Any],
        folder: Path,
        start: Callable[[str], None],
        record: Callable[..., None],
        save: bool,
    ) -> None:
        """Every stage of a run, in order. `start` is told each stage as it begins and `record`
        gets each result; with save=False nothing is written to the library (generated adapters
        are still saved to packs/adapters/, unapproved: later stages need them)."""
        with allow_unapproved():
            self._run_stages(request, report, folder, start, record, save)

    def _run_stages(self, request, report, folder, start, record, save) -> None:
        stage = "extract"
        start(stage)
        extract = self.extract(request["section"], request.get("ref"))
        _write(folder / "extract.json", extract)
        commit = extract["source"].get("commit")
        record(stage, "ok", detail={"passages": len(extract["passages"]), "commit": commit})

        stage = "concepts"
        start(stage)
        reused = (request["section"], commit) in self._concept_cache  # mapped by a preview or an earlier run
        _, mapped = self.concept_map(request["section"], commit)
        _write(folder / "concepts.json", mapped.concepts)
        computed = adapter_concepts(mapped.concepts)
        teachable = teachable_concepts(mapped.concepts)
        warnings = list(mapped.warnings)
        if len(teachable) < LOW_COVERAGE:
            warnings.insert(0, f"only {len(teachable)} concept(s) in this section have facts or a calculator")
        record(
            stage, "ok", warnings=warnings,
            attempts=[] if reused else mapped.attempts, usage={} if reused else mapped.usage,  # its cost was counted where it was made
            detail={
                "concepts": len(mapped.concepts["concepts"]), "facts": len(mapped.concepts.get("facts", [])),
                "teachable": teachable, "computed": computed, **({"reused": True} if reused else {}),
            },
        )

        concepts = mapped.concepts
        if needed_adapters(concepts):
            stage = "adapters"
            start(stage)
            made = write_adapters(self.llm, concepts, extract)
            concepts = made.concepts
            _write(folder / "concepts.json", concepts)
            record(
                stage, "ok", warnings=made.warnings, attempts=made.attempts, usage=made.usage,
                detail={"adapters": [asdict(o) for o in made.outcomes], "switched": made.switched},
            )

        engine = request["engine"]
        if "new" in engine:
            stage = "design"
            start(stage)
            designed = design_game(self.llm, request, concepts, extract)
            _write(folder / "design.json", designed.design)
            request = {**request, "engine": {"new": {**engine["new"], "brief": with_design(engine["new"].get("brief"), designed.brief)}}}
            record(
                stage, "ok", attempts=designed.attempts, usage=designed.usage,
                detail={
                    "design": designed.design["id"], "title": designed.design["title"], "mechanic": designed.design["mechanic"]["card"],
                    "levels": [lv["id"] for lv in designed.design["levels"]], "scouted": [c["id"] for c in designed.scouted],
                },
            )

            brief = request["engine"]["new"]["brief"]
            if needs_screen(brief):  # the instructor described the game themself: no researched screen design
                stage = "screen-design"
                start(stage)
                built = build_screen(self.llm, request, concepts, brief)
                _write(folder / "screen.json", built.screen)
                request = {**request, "engine": {"new": {**request["engine"]["new"], "brief": {**brief, "screen": built.screen}}}}
                record(stage, "ok", attempts=built.attempts, usage=built.usage, detail={"screen": built.screen})

            stage = "engine"
            start(stage)
            engine_id = self._free_engine_id(engine["new"]["name"])
            made = generate_engine(self.llm, request, concepts, extract, engine_id, ui_builder=self.ui_builder)
            warnings = [] if self.ui_builder else ["the engine's UI was not built (Node.js or web/node_modules is missing); it plays in the generic view"]
            detail: dict[str, Any] = {"engine_id": engine_id, "simulated_games": made.report.games}
            if save:
                engine_entry = self.library.put_engine(made.manifest, "draft", files=made.files)
                report["outputs"]["engine"] = engine_entry.ref()
                detail = {"engine": engine_entry.ref(), "simulated_games": made.report.games}
            else:
                _write_engine(folder / "engine", made.manifest, made.files)  # for the screen review (run-pipeline screen)
            record(stage, "ok", warnings=warnings, attempts=made.attempts, usage=made.usage, detail=detail)
            stage = "pack"
            start(stage)
            pack_data = made.pack
            _write(folder / "pack.json", pack_data)
            record(stage, "ok", detail={"from": "the engine's validated example pack"})
        else:
            engine_entry = self.library.get("engines", engine["existing"])
            generated = not self.library.read(engine_entry).get("builtin", False)
            stage = "pack"
            start(stage)
            builder = get_builder(engine["existing"], generated=generated)
            built = builder(self.llm, concepts, extract, request, engine_dir=engine_entry.path if generated else None)
            pack_data = built.pack
            _write(folder / "pack.json", pack_data)
            record(stage, "ok", warnings=built.warnings, attempts=built.attempts, usage=built.usage)

        if not save:
            return
        stage = "save"
        start(stage)
        settings = request.get("settings") or {"id": "default"}
        pack = self.library.put_pack(request["game_id"], pack_data, concepts, extract, "draft")
        game = self.library.pair(
            request["game_id"], request["title"], (engine_entry.id, engine_entry.version), (pack.id, pack.version),
            (settings["id"], settings.get("version")), "draft",
        )
        report["outputs"].update(pack=pack.ref(), game=game.ref())
        record(stage, "ok")

    # ----------------------------------------------------------------------- internals

    def _free_engine_id(self, name: str) -> str:
        base = slugify(name)
        engine_id, n = base, 2
        while self.library.exists("engines", engine_id) or engine_id in self.reserved_engine_ids:
            engine_id, n = f"{base}-{n}", n + 1
        return engine_id

    def _execute_quietly(self, run_id: str) -> None:
        try:
            self.execute(run_id)
        except Exception:  # already recorded on the run by execute(); nothing else to tell
            pass

    def _stage(self, run_id: str, report: dict[str, Any], name: str, status: str, **fields: Any) -> None:
        entry = _stage_entry(name, status, **fields)
        report["stages"] = [s for s in report["stages"] if s["name"] != name] + [entry]
        self._update(run_id, report=report)

    def _update(self, run_id: str, **fields: Any) -> None:
        self.runs.update(run_id, **fields)


class _Stop(Exception):
    """A rehearsal asked to stop after a stage that has passed."""


STAGE_ERRORS = (ExtractStageError, BuildError, LibraryError, GenerationError)  # a bad request or bad output, not a bug


def with_design(researched: dict[str, Any] | None, designed: dict[str, Any]) -> dict[str, Any]:
    """The engine brief: the design's, keeping a researched brief's name, screen design, inspirations and sources."""
    if not researched:
        return designed
    merged = {**designed}
    for key in ("inspirations", "sources"):
        items = [*researched.get(key, []), *designed.get(key, [])]
        merged[key] = [x for i, x in enumerate(items) if x not in items[:i]]
    if researched.get("design"):
        merged["design"] = researched["design"]
    if researched.get("screen"):
        merged["screen"] = researched["screen"]  # research's screen design; without one, the screen stage makes it
    return merged


def _stage_entry(name: str, status: str, *, issues=(), warnings=(), attempts=(), usage=None, detail=None) -> dict[str, Any]:
    return {
        "name": name,
        "status": status,
        "issues": list(issues),
        "warnings": list(warnings),
        "attempts": [asdict(a) for a in attempts],
        "usage": usage or {},
        **({"detail": detail} if detail else {}),
    }


def _failure(err: Exception) -> dict[str, Any]:
    """A failed stage's issues, attempts, and usage (failed attempts were billed too)."""
    issues = getattr(err, "issues", []) or (err.attempts[-1].issues if isinstance(err, GenerationError) and err.attempts else [])
    attempts = err.attempts if isinstance(err, GenerationError) else []
    usage: dict[str, int] = {}
    for attempt in attempts:
        for key, value in attempt.usage.items():
            usage[key] = usage.get(key, 0) + value
    return {"issues": issues, "attempts": attempts, "usage": usage}


def _alive(pid: int) -> bool:
    """Whether a process with this id is running."""
    if pid == os.getpid():
        return True
    if os.name == "nt":  # os.kill would terminate the process on Windows
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        try:
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        finally:
            kernel32.CloseHandle(handle)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _write(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def _write_engine(folder: Path, manifest: dict[str, Any], files: dict[str, bytes]) -> None:
    """A rehearsal's engine, as the library would hold it (its screen built in ui/dist), replacing the last one."""
    shutil.rmtree(folder, ignore_errors=True)
    for rel, data in files.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    _write(folder / "manifest.json", manifest)
