"""The pipeline runner: generation request -> extract -> concept map -> [engine] -> pack -> library drafts.

Each run gets a directory (request.json, extract.json, concepts.json, pack.json,
report.json) and a row in the SQLite `runs` table, updated as stages finish. A run ends
"succeeded" (the pack and its game data are saved as library drafts for an instructor to
review and approve) or "failed" (the report says which stage failed and why, including
every validation problem from the last attempt).

A request for a new engine adds an "engine" stage: core.pipeline.engine_gen writes and gates the
engine (and its UI, when Node.js is available), it is saved as a draft engine, and its validated
example pack becomes the run's pack. A request for an existing generated engine builds the pack
with builders/generated.py from that engine's latest version.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from jsonschema import Draft202012Validator

from core.library import Library, LibraryError
from core.schema import load_schema

from .builders import BuildError, get_builder
from .engine_gen import generate_engine, slugify
from .concept_map import ConceptMapResult, adapter_concepts, build_concept_map, teachable_concepts
from .extract import ExtractStageError, extract_section
from .llm import GenerationError, StructuredLLM

STAGES = ("extract", "concepts", "engine", "pack", "save")
LOW_COVERAGE = 2  # fewer concepts with facts or a calculator than this gets a warning in the report

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL,          -- queued, running, succeeded, failed
    stage TEXT,                    -- the stage running now, or the one that failed
    request TEXT NOT NULL,
    report TEXT NOT NULL,
    error TEXT,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    owner INTEGER                  -- process id executing the run; a dead owner means the run was interrupted
);
"""
COLUMNS = "id, status, stage, request, report, error, created, updated"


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
    ):
        """`ui_builder` builds generated engines' UIs: "auto" (core.sandbox.ui_build when Node.js
        is available), None (no UI build), or a function engine_dir -> problems."""
        self.library = library
        self.llm = llm
        self.runs_root = Path(runs_root)
        self.extract = extract
        if ui_builder == "auto":
            from core.sandbox.ui_build import build_ui, ui_build_unavailable_reason

            ui_builder = None if ui_build_unavailable_reason() else build_ui
        self.ui_builder = ui_builder
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.executescript(SCHEMA)
        if "owner" not in {row[1] for row in self.conn.execute("PRAGMA table_info(runs)")}:  # databases from before owners
            self.conn.execute("ALTER TABLE runs ADD COLUMN owner INTEGER")
        self._lock = threading.Lock()  # one sqlite connection shared by request threads and run threads
        self._map_lock = threading.Lock()  # one concept map generation at a time, so a section is mapped once
        self._concept_cache: dict[tuple[str, str | None], ConceptMapResult] = {}
        self._fail_interrupted()

    # ----------------------------------------------------------------------- runs

    def create(self, request: dict[str, Any]) -> str:
        """Validate the request and record a queued run. Raises RequestError."""
        problems = [e.message for e in Draft202012Validator(load_schema("generation-request")).iter_errors(request)]
        if problems:
            raise RequestError(problems)
        run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        folder = self.runs_root / run_id
        folder.mkdir(parents=True)
        _write(folder / "request.json", request)
        report = {"stages": [], "outputs": {}}
        now = _now()
        with self._lock, self.conn:
            self.conn.execute(
                f"INSERT INTO runs ({COLUMNS}, owner) VALUES (?, 'queued', NULL, ?, ?, NULL, ?, ?, ?)",
                (run_id, json.dumps(request), json.dumps(report), now, now, os.getpid()),
            )
        return run_id

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute(f"SELECT {COLUMNS} FROM runs WHERE id = ?", (run_id,)).fetchone()
        return _row(row) if row else None

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.conn.execute(f"SELECT {COLUMNS} FROM runs ORDER BY created DESC, id DESC").fetchall()
        return [_row(r) for r in rows]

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
        stage = "extract"
        try:
            self._update(run_id, stage=stage)
            extract = self.extract(request["section"], request.get("ref"))
            _write(folder / "extract.json", extract)
            commit = extract["source"].get("commit")
            self._stage(run_id, report, stage, "ok", detail={"passages": len(extract["passages"]), "commit": commit})

            stage = "concepts"
            self._update(run_id, stage=stage)
            reused = (request["section"], commit) in self._concept_cache  # mapped by a preview or an earlier run
            _, mapped = self.concept_map(request["section"], commit)
            _write(folder / "concepts.json", mapped.concepts)
            computed = adapter_concepts(mapped.concepts)
            teachable = teachable_concepts(mapped.concepts)
            warnings = list(mapped.warnings)
            if len(teachable) < LOW_COVERAGE:
                warnings.insert(0, f"only {len(teachable)} concept(s) in this section have facts or a calculator")
            self._stage(
                run_id, report, stage, "ok", warnings=warnings,
                attempts=[] if reused else mapped.attempts, usage={} if reused else mapped.usage,  # its cost was counted where it was made
                detail={
                    "concepts": len(mapped.concepts["concepts"]), "facts": len(mapped.concepts.get("facts", [])),
                    "teachable": teachable, "computed": computed, **({"reused": True} if reused else {}),
                },
            )

            engine = request["engine"]
            if "new" in engine:
                stage = "engine"
                self._update(run_id, stage=stage)
                engine_id = self._free_engine_id(engine["new"]["name"])
                made = generate_engine(self.llm, request, mapped.concepts, extract, engine_id, ui_builder=self.ui_builder)
                engine_entry = self.library.put_engine(made.manifest, "draft", files=made.files)
                report["outputs"]["engine"] = engine_entry.ref()
                warnings = [] if self.ui_builder else ["the engine's UI was not built (Node.js or web/node_modules is missing); it plays in the generic view"]
                self._stage(
                    run_id, report, stage, "ok", warnings=warnings, attempts=made.attempts, usage=made.usage,
                    detail={"engine": engine_entry.ref(), "simulated_games": made.report.games},
                )
                stage = "pack"
                self._update(run_id, stage=stage)
                pack_data = made.pack
                _write(folder / "pack.json", pack_data)
                self._stage(run_id, report, stage, "ok", detail={"from": "the engine's validated example pack"})
            else:
                engine_entry = self.library.get("engines", engine["existing"])
                generated = not self.library.read(engine_entry).get("builtin", False)
                stage = "pack"
                self._update(run_id, stage=stage)
                builder = get_builder(engine["existing"], generated=generated)
                built = builder(self.llm, mapped.concepts, extract, request, engine_dir=engine_entry.path if generated else None)
                pack_data = built.pack
                _write(folder / "pack.json", pack_data)
                self._stage(run_id, report, stage, "ok", warnings=built.warnings, attempts=built.attempts, usage=built.usage)

            stage = "save"
            self._update(run_id, stage=stage)
            settings = request.get("settings") or {"id": "default"}
            pack = self.library.put_pack(request["game_id"], pack_data, mapped.concepts, extract, "draft")
            game = self.library.pair(
                request["game_id"], request["title"], (engine_entry.id, engine_entry.version), (pack.id, pack.version),
                (settings["id"], settings.get("version")), "draft",
            )
            report["outputs"].update(pack=pack.ref(), game=game.ref())
            self._stage(run_id, report, stage, "ok")
            self._update(run_id, status="succeeded", error=None)
        except (ExtractStageError, BuildError, LibraryError, GenerationError) as err:
            issues = getattr(err, "issues", []) or (err.attempts[-1].issues if isinstance(err, GenerationError) and err.attempts else [])
            attempts = err.attempts if isinstance(err, GenerationError) else []
            usage: dict[str, int] = {}
            for attempt in attempts:  # failed attempts were billed too
                for key, value in attempt.usage.items():
                    usage[key] = usage.get(key, 0) + value
            self._stage(run_id, report, stage, "failed", issues=issues, attempts=attempts, usage=usage)
            self._update(run_id, status="failed", error=str(err).split("\n")[0])
        except Exception as err:  # a bug, not a bad request: record it so the run never hangs in "running"
            self._stage(run_id, report, stage, "failed", issues=[f"{type(err).__name__}: {err}"])
            self._update(run_id, status="failed", error=f"internal error in stage {stage}: {type(err).__name__}: {err}")
            raise
        finally:
            _write(folder / "report.json", report)

    # ----------------------------------------------------------------------- internals

    def _free_engine_id(self, name: str) -> str:
        base = slugify(name)
        engine_id, n = base, 2
        while self.library.exists("engines", engine_id) or engine_id in ("founders",):
            engine_id, n = f"{base}-{n}", n + 1
        return engine_id

    def _execute_quietly(self, run_id: str) -> None:
        try:
            self.execute(run_id)
        except Exception:  # already recorded on the run by execute(); nothing else to tell
            pass

    def _fail_interrupted(self) -> None:
        """Runs left queued or running by a process that has since stopped can never finish;
        mark them failed. Runs owned by a live process (another server, a script) are left alone."""
        with self._lock, self.conn:
            rows = self.conn.execute("SELECT id, owner FROM runs WHERE status IN ('queued', 'running')").fetchall()
            dead = [run_id for run_id, owner in rows if owner is None or not _alive(owner)]
            self.conn.executemany(
                "UPDATE runs SET status = 'failed', error = 'the process running it stopped before it finished', updated = ? WHERE id = ?",
                [(_now(), run_id) for run_id in dead],
            )

    def _stage(self, run_id: str, report: dict[str, Any], name: str, status: str, *, issues=(), warnings=(), attempts=(), usage=None, detail=None) -> None:
        entry = {
            "name": name,
            "status": status,
            "issues": list(issues),
            "warnings": list(warnings),
            "attempts": [asdict(a) for a in attempts],
            "usage": usage or {},
            **({"detail": detail} if detail else {}),
        }
        report["stages"] = [s for s in report["stages"] if s["name"] != name] + [entry]
        self._update(run_id, report=report)

    def _update(self, run_id: str, **fields: Any) -> None:
        if "report" in fields:
            fields["report"] = json.dumps(fields["report"])
        fields["updated"] = _now()
        sets = ", ".join(f"{k} = ?" for k in fields)
        with self._lock, self.conn:
            self.conn.execute(f"UPDATE runs SET {sets} WHERE id = ?", (*fields.values(), run_id))


def _row(row: tuple) -> dict[str, Any]:
    id, status, stage, request, report, error, created, updated = row
    return {
        "id": id, "status": status, "stage": stage, "request": json.loads(request), "report": json.loads(report),
        "error": error, "created": created, "updated": updated,
    }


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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
