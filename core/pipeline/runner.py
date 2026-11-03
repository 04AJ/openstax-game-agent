"""The pipeline runner: generation request -> extract -> concept map -> [engine] -> pack -> library drafts.

Each run gets a directory (request.json, extract.json, concepts.json, pack.json,
report.json) and a `generate` row in the runs table (core.runs.RunStore), updated as stages finish. A run ends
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
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable

from jsonschema import Draft202012Validator

from core.library import Library, LibraryError
from core.runs import RunStore
from core.schema import load_schema

from .builders import BuildError, get_builder
from .engine_gen import generate_engine, slugify
from .concept_map import ConceptMapResult, adapter_concepts, build_concept_map, load_stored, save, stored_path, teachable_concepts
from .extract import ExtractStageError, extract_section
from .llm import GenerationError, StructuredLLM

STAGES = ("extract", "concepts", "engine", "pack", "save")
COMMITTED_MAPS = Path(__file__).resolve().parents[2] / "packs/concepts"
LOW_COVERAGE = 2  # fewer concepts with facts or a calculator than this gets a warning in the report

class NeedsClaude(RuntimeError):
    """The section has no committed or saved concept map, and this runner has no Claude to map it."""


class RequestError(ValueError):
    """The generation request is invalid; no run is created."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("invalid generation request: " + "; ".join(problems))


class Runner:
    def __init__(
        self,
        library: Library,
        llm: StructuredLLM | None,
        runs_root: str | Path,
        db_path: str | Path = ":memory:",
        extract: Callable[..., dict[str, Any]] = extract_section,
        ui_builder: Callable[[Path], list[str]] | None | str = "auto",
        runs: RunStore | None = None,
        committed_maps: str | Path | None = "auto",
        saved_maps: str | Path | None | str = "auto",
    ):
        """`ui_builder` builds generated engines' UIs: "auto" (core.sandbox.ui_build when Node.js
        is available), None (no UI build), or a function engine_dir -> problems. `runs` is the run
        store to use (the server shares one with the library pages); by default one on `db_path`.
        A section is mapped by Claude only once: the concept map comes from `committed_maps` ("auto":
        the repository's packs/concepts/), else from `saved_maps` ("auto": concepts/ beside the runs
        folder, which is where every new map is saved), else from Claude. None turns either off."""
        self.library = library
        self.llm = llm
        self.runs_root = Path(runs_root)
        self.extract = extract
        if ui_builder == "auto":
            from core.sandbox.ui_build import build_ui, ui_build_unavailable_reason

            ui_builder = None if ui_build_unavailable_reason() else build_ui
        self.ui_builder = ui_builder
        self.runs = runs or RunStore(db_path)
        self._map_lock = threading.Lock()  # one concept map generation at a time, so a section is mapped once
        self._concept_cache: dict[tuple[str, str | None], ConceptMapResult] = {}
        committed_maps = COMMITTED_MAPS if committed_maps == "auto" else committed_maps
        self.committed_maps = Path(committed_maps) if committed_maps is not None else None
        self.saved_maps = self.runs_root.parent / "concepts" if saved_maps == "auto" else Path(saved_maps) if saved_maps is not None else None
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
        """The concept maps already made (committed, saved, or made by previews and runs since
        the server started), by section number. Never maps anything, and doesn't wait for a mapping
        in progress."""
        found: dict[str, dict[str, Any]] = {}
        for folder in (self.saved_maps, self.committed_maps):  # committed maps win over saved ones
            for path in sorted(folder.glob("bio2e-*.concepts.json")) if folder is not None and folder.is_dir() else ():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    found[data["section"]["number"]] = data
                except (OSError, ValueError, KeyError, TypeError):
                    continue
        found.update({section: result.concepts for (section, _commit), result in list(self._concept_cache.items())})
        return found

    def concept_map(self, section: str, ref: str | None = None) -> tuple[dict[str, Any], ConceptMapResult]:
        """Extract + concept map for a section, cached per (section, commit). Also used for previews."""
        extract = self.extract(section, ref)
        key = (section, extract["source"].get("commit"))
        with self._map_lock:
            if key not in self._concept_cache:
                self._concept_cache[key] = self._stored_map(section, extract) or self._new_map(extract)
        return extract, self._concept_cache[key]

    def _stored_map(self, section: str, extract: dict[str, Any]) -> ConceptMapResult | None:
        commit = extract["source"].get("commit") or "none"
        if self.committed_maps is not None:
            found = load_stored(stored_path(self.committed_maps, section), extract, "committed")
            if found is not None:
                return found
        if self.saved_maps is not None:
            return load_stored(stored_path(self.saved_maps, section, commit), extract, "saved")
        return None

    def mapped_sections(self) -> list[str]:
        """Sections whose concept map is at hand without Claude, in book order."""
        return sorted(self.cached_concept_maps(), key=lambda s: tuple(int(n) for n in s.split(".")))

    def _new_map(self, extract: dict[str, Any]) -> ConceptMapResult:
        if self.llm is None:
            raise NeedsClaude(
                f"§{extract['section']['number']} has no concept map yet, and mapping it needs Claude: "
                "set ANTHROPIC_API_KEY and restart the server."
            )
        mapped = build_concept_map(self.llm, extract)
        if self.saved_maps is not None:
            try:
                save(self.saved_maps, mapped)
            except OSError:
                pass  # still cached in memory; it's mapped again after a restart
        return mapped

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
            reused = reused or mapped.origin != "claude"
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
                    **({"from": mapped.origin} if mapped.origin != "claude" else {}),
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
        self.runs.update(run_id, **fields)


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
