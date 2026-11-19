"""run-pipeline: the pipeline with Claude Code writing each document instead of the API.

Usage:
    run-pipeline new --section 10.2 --engine cycle-sprint --title "Cell Cycle Sprint" [--job ID]
    run-pipeline new --section 10.2 --new-engine "Cycle Line" --gameplay "Each round ..." --title ...
    run-pipeline new --section 10.2 --research JOB --proposal 1 --title ...   (a brief from `research`)
    run-pipeline edit JOB --concepts interphase,mitosis-phases                (change the request)
    run-pipeline step JOB          the next document to write, or READY
    run-pipeline step JOB --stop-after concepts   stop once a stage passes (extract, concepts, adapters, design, screen-design, engine, pack)
    run-pipeline concepts JOB      the job's concept map: concepts, facts, calculators
    run-pipeline adapters JOB      the job's generated adapters, and whether a person approved them
    run-pipeline design JOB        the job's game design: mechanic, scores, levels
    run-pipeline screen JOB [--serve] [--port 8765]   the new engine's screen at every move of an example game,
                                   as a review page (data/skill-jobs/<job>/screen/), served on 127.0.0.1
    run-pipeline revise JOB TASK --notes "..."   send a passed task back to its agent with a reviewer's changes
                                   (at most 3 revisions per task without --force; never a person's edit)
    run-pipeline save JOB          run it for real: drafts in the library, a run on the Runs page
    run-pipeline reset JOB TASK    start a task (concepts, adapters, design, engine, pack) over, with every task after it
                                   (at most 2 round trips per task without --force; a person's edit needs --discard-edits)
    run-pipeline rank "chapter 10" [--claude]   engines ranked for a section, chapter, unit, or topic
    run-pipeline research "chapter 10"          two or three briefs for a new kind of game
    run-pipeline instructions ENGINE_ID         how-to-play instructions for an engine that has none

Every command that needs a document prints WAITING with the task file to read and the response
file to write (core/pipeline/handoff.py), then exits 2. Run it again after writing the response:
the same checks as on the API run, and a failed response prints its problems and exits 1. A task
out of attempts, or any other failure, exits 3. Done: exit 0.

A person may edit any response after it passed: `step` checks it again and keeps it, and marks
the task as edited so no agent rewrites it. An edit that fails its checks prints EDITED with the
problems, for the person who made it, and exits 4.

Jobs live in data/skill-jobs/<job>/. The library and runs are the server's (GAME_AGENT_DB, default
data/game-agent.sqlite; GAME_AGENT_LIBRARY, default beside it; see core/config.py), so a saved run shows on the
instructor pages at once. skills/game-pipeline and skills/game-research drive these commands.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from core import config
from games.registry import BUILTIN_ENGINES

from core.calculators.generated import GENERATED, adapters_dir
from core.instructions import shape_problems
from core.library import Library, LibraryError
from core.pipeline import ExtractStageError, GenerationError, RequestError, Runner
from core.pipeline.book_index import load_index
from core.pipeline.concept_map import adapter_concepts, teachable_concepts
from core.pipeline.engine_fit import PATTERN_LABELS, ScopeError, claude_ranking, rank_engines, resolve_scope
from core.pipeline.engine_gen import slugify
from core.pipeline.game_research import research_new_game
from core.pipeline.screen_builder import needs_screen
from core.pipeline.handoff import AwaitingDocument, DocumentRejected, EditRejected, HandoffLLM
from core.pipeline.instructions_gen import write_instructions
from core.runs import RunStore
from core.sandbox.screen_review import DEFAULT_PORT, record_game, serve, write_review
from core.schema import load_schema
from games.builtins import open_library

ROOT = Path(__file__).resolve().parents[1]
SERVER = "http://127.0.0.1:8000"

DONE, REJECTED, WAITING, FAILED, EDITED = 0, 1, 2, 3, 4
ROUND_TRIPS = 2  # times a task may be sent back to its agent (reset) before a person must decide
REVISIONS = 3  # times a reviewer may send a passed task back with changes (revise) before a person must decide
TASKS = ("concepts", "adapters", "design", "screen-design", "engine", "pack")  # a run's documents, in the order its stages ask for them
TASK_FILES = {  # task file names, when a stage writes other than one <stage>.task.md
    "adapters": ["adapter-*"],  # one per adapter: adapter-<name>.task.md
    "design": ["design", "scout", "design-scouted"],  # the mapper, its scout fallback, the mapper again
}


# --------------------------------------------------------------------------- places


def db_path() -> Path:
    return config.db_path()


def library_root() -> Path:
    return config.library_root(db_path())


def jobs_root() -> Path:
    return config.jobs_root(db_path())


def open_server_library() -> Library:
    return open_library(library_root(), db_path())


def job_folder(job: str) -> Path:
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", job):
        raise SystemExit(f"job ids are lowercase words joined by hyphens, not {job!r}")
    return jobs_root() / job


def load_request(job: str) -> dict[str, Any]:
    path = job_folder(job) / "request.json"
    if not path.is_file():
        raise SystemExit(f"no job {job!r}: start one with `run-pipeline new`")
    return json.loads(path.read_text(encoding="utf-8"))


def rehearsal_runner(library: Library, job: str) -> Runner:
    """A runner whose documents come from the job folder, with no run record of its own."""
    return Runner(library, HandoffLLM(job_folder(job)), job_folder(job) / "rehearsal", runs=RunStore(":memory:"), reserved_engine_ids=BUILTIN_ENGINES)


# --------------------------------------------------------------------------- output


def show_waiting(llm: HandoffLLM, task: str, limit: int) -> None:
    left = limit - len(llm.attempts(task))
    print(f"WAITING {task}")
    print(f"  read:  {llm.path(task, 'task.md')}")
    print(f"  write: {llm.path(task, 'response.json')}  (schema: {llm.path(task, 'schema.json').name})")
    if task in ("research", "scout"):
        print(f"  log:   {llm.path(task, 'searched.json')}  (every URL your searches returned)")
    if llm.path(task, "revision.md").is_file():
        print(f"  revise: {llm.path(task, 'revision.md')}  (a reviewer's changes to the response that passed)")
    print(f"  attempts left: {left}")


def handoff_result(err: Exception, llm: HandoffLLM, limit: int) -> int:
    """Print what Claude Code must do next after a handoff error, and the exit code."""
    if isinstance(err, AwaitingDocument):
        show_waiting(llm, err.task, limit)
        return WAITING
    if isinstance(err, EditRejected):
        print(f"EDITED {err.task}: a person edited {err.task}.response.json after it passed, and it now fails its checks.")
        print("Show these problems to the user; don't hand the task to its agent, and don't reset it without the user's word:")
        for issue in err.attempts[-1].issues:
            print(f"  - {issue}")
        return EDITED
    if isinstance(err, DocumentRejected):
        print(f"REJECTED {err.task}: {len(err.attempts[-1].issues)} problem(s)")
        print(llm.path(err.task, "feedback.md").read_text(encoding="utf-8"))
        show_waiting(llm, err.task, limit)
        return REJECTED
    print(f"FAILED: {str(err).splitlines()[0]}")
    for issue in getattr(err, "issues", None) or (err.attempts[-1].issues if isinstance(err, GenerationError) and err.attempts else []):
        print(f"  - {issue}")
    return FAILED


def show_stages(report: dict[str, Any]) -> None:
    for stage in report["stages"]:
        tries = f", {len(stage['attempts'])} attempt(s)" if stage["attempts"] else ""
        print(f"  {stage['name']:<9} {stage['status']}{tries}")
        for outcome in (stage.get("detail") or {}).get("adapters", []):
            approval = "approved" if outcome["approved"] else "awaiting approval"
            state = outcome["status"] + (f" ({approval})" if outcome["status"] in ("accepted", "reused") else "")
            print(f"    adapter {outcome['name']}: {state}, for {', '.join(outcome['concepts'])}")
        for warning in stage["warnings"]:
            print(f"    warning: {warning}")


# --------------------------------------------------------------------------- requests


def request_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--section", help='a section number such as "10.2"')
    parser.add_argument("--ref", help="commit of the OpenStax bundle (default: the cached extract)")
    parser.add_argument("--engine", help="an existing engine id, such as founders or cycle-sprint")
    parser.add_argument("--new-engine", metavar="NAME", help="write a new kind of game with this name")
    parser.add_argument("--gameplay", help="the new kind of game's gameplay, in plain terms")
    parser.add_argument("--research", metavar="JOB", help="a research job whose proposal to build")
    parser.add_argument("--proposal", type=int, default=1, help="which proposal of --research (default 1)")
    parser.add_argument("--title", help="what students see on the start page")
    parser.add_argument("--game-id", help="default: the title as lowercase words joined by hyphens")
    parser.add_argument("--concepts", help="comma-separated concept ids (default: every playable concept)")
    parser.add_argument("--settings", help="a settings preset id, optionally id@version (default: default)")
    parser.add_argument("--species-name", help="Founders and other games with an organism: its fictional name")
    parser.add_argument("--species-description")
    parser.add_argument("--setting", help="where the game takes place")
    parser.add_argument("--notes", help="anything else for the builder")


def apply_args(request: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    """The request with every given option applied."""
    request = {"schema_version": "0.1", **request}
    for key in ("section", "ref", "title", "notes"):
        if getattr(args, key):
            request[key] = getattr(args, key)
    if args.game_id:
        request["game_id"] = args.game_id
    elif args.title and "game_id" not in request:
        request["game_id"] = slugify(args.title)
    if args.engine:
        request["engine"] = {"existing": args.engine}
    if args.research:
        found = json.loads((job_folder(args.research) / "research.json").read_text(encoding="utf-8"))
        proposals = found["proposals"]
        if not 1 <= args.proposal <= len(proposals):
            raise SystemExit(f"{args.research} has proposals 1 to {len(proposals)}")
        proposal = dict(proposals[args.proposal - 1])
        name, description = proposal.pop("name"), proposal.pop("description")
        # The brief part of a proposal, as the Generate page builds it (briefOf in GeneratePage.tsx)
        request["engine"] = {"new": {"name": name, "description": description, "brief": {**proposal, "design": {"name": name, "description": description}}}}
    if args.new_engine or args.gameplay:
        new = dict(request.get("engine", {}).get("new", {}))
        new.update({k: v for k, v in (("name", args.new_engine), ("description", args.gameplay)) if v})
        request["engine"] = {"new": new}
    if args.concepts is not None:
        chosen = [c.strip() for c in args.concepts.split(",") if c.strip()]
        if chosen:
            request["concepts"] = chosen
        else:
            request.pop("concepts", None)
    if args.settings:
        sid, _, version = args.settings.partition("@")
        request["settings"] = {"id": sid, **({"version": int(version)} if version else {})}
    theme = {k: v for k, v in (("species_name", args.species_name), ("species_description", args.species_description), ("setting", args.setting)) if v}
    if theme:
        request["theme"] = {**request.get("theme", {}), **theme}
    return request


def save_request(job: str, request: dict[str, Any]) -> int:
    try:
        _check_request(request)
    except RequestError as err:
        print("invalid request:")
        for problem in err.problems:
            print(f"  - {problem}")
        return FAILED
    folder = job_folder(job)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "request.json").write_text(json.dumps(request, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"job {job}: {folder}")
    print(json.dumps(request, ensure_ascii=False, indent=2))
    return DONE


def _check_request(request: dict[str, Any]) -> None:
    problems = [e.message for e in Draft202012Validator(load_schema("generation-request")).iter_errors(request)]
    if problems:
        raise RequestError(problems)


# --------------------------------------------------------------------------- commands


def cmd_new(args: argparse.Namespace) -> int:
    if not (args.section and args.title and (args.engine or args.new_engine or args.research)):
        raise SystemExit("new needs --section, --title, and --engine, --new-engine (with --gameplay), or --research")
    request = apply_args({}, args)
    job = args.job or request["game_id"]
    if (job_folder(job) / "request.json").is_file() and not args.replace:
        raise SystemExit(f"job {job!r} already exists: change it with `run-pipeline edit {job}`, or pass --replace to start over")
    if args.replace and job_folder(job).is_dir():
        shutil.rmtree(job_folder(job))
    return save_request(job, request)


def cmd_edit(args: argparse.Namespace) -> int:
    return save_request(args.job, apply_args(load_request(args.job), args))


def cmd_step(args: argparse.Namespace) -> int:
    request = load_request(args.job)
    library = open_server_library()
    runner = rehearsal_runner(library, args.job)
    try:
        report, err = runner.rehearse(request, job_folder(args.job) / "rehearsal", stop_after=args.stop_after)
    except RequestError as error:
        print("invalid request:", *error.problems, sep="\n  - ")
        return FAILED
    print(f"job {args.job}: §{request['section']}, {request['title']}")
    if isinstance(err, (AwaitingDocument, DocumentRejected)):
        report["stages"][-1]["status"] = "waiting for Claude Code"
    show_stages(report)
    edited = runner.llm.edited()
    if edited:
        print(f"  edited by a person (kept; no agent rewrites them): {', '.join(edited)}")
    if err is None and report.get("stopped_after"):
        print(f"STOPPED after {report['stopped_after']}: every stage up to it passed. Resume with `run-pipeline step {args.job}`.")
        return DONE
    if err is None:
        if args.stop_after and args.stop_after not in {s["name"] for s in report["stages"]}:
            print(f"(the {args.stop_after} stage doesn't run for this job)")
        print("READY: every document passed its checks. Save it with `run-pipeline save " + args.job + "`.")
        return DONE
    return handoff_result(err, runner.llm, limit=3)


def cmd_concepts(args: argparse.Namespace) -> int:
    path = job_folder(args.job) / "rehearsal/concepts.json"
    if not path.is_file():
        raise SystemExit("no concept map yet: run `run-pipeline step " + args.job + "` until the concepts stage passes")
    concepts = json.loads(path.read_text(encoding="utf-8"))
    facts: dict[str, int] = {}
    for fact in concepts.get("facts", []):
        facts[fact["concept"]] = facts.get(fact["concept"], 0) + 1
    teachable, computed = set(teachable_concepts(concepts)), set(adapter_concepts(concepts))
    chosen = set(load_request(args.job).get("concepts") or [])
    print(f"§{concepts['section']['number']} {concepts['section']['title']}: {len(concepts['concepts'])} concepts, {sum(facts.values())} facts")
    for c in concepts["concepts"]:
        badges = [f"{facts.get(c['id'], 0)} facts"]
        if c["id"] in computed:
            badges.append(f"calculator: {PATTERN_LABELS.get(c['adapter'], c['adapter'])}")
        elif c.get("needs_adapter"):
            badges.append(f"needs adapter {c['needs_adapter']} ({len(c.get('textbook_checks', []))} textbook checks)")
        if c["id"] not in teachable:
            badges = ["no facts: can't be played"]
        mark = "x" if (c["id"] in chosen if chosen else c["id"] in teachable) else " "
        print(f"  [{mark}] {c['id']}: {c['name']} ({', '.join(badges)})")
    return DONE


def cmd_adapters(args: argparse.Namespace) -> int:
    """The generated adapters this job's concept map uses or needs, and how a person approves them."""
    path = job_folder(args.job) / "rehearsal/concepts.json"
    if not path.is_file():
        raise SystemExit("no concept map yet: run `run-pipeline step " + args.job + "` until the concepts stage passes")
    concepts = json.loads(path.read_text(encoding="utf-8"))
    entries = GENERATED.entries()
    wanted: dict[str, list[str]] = {}
    for c in concepts["concepts"]:
        name = c.get("needs_adapter") or (c.get("adapter") if c.get("adapter") in entries else None)
        if name:
            wanted.setdefault(name, []).append(c["id"])
    if not wanted:
        print("This job's concept map needs no generated adapters.")
        return DONE
    registry = adapters_dir() / "registry.json"
    waiting = []
    for name, ids in wanted.items():
        entry = entries.get(name)
        if entry is None:
            state = "not written (its concepts are facts-only)"
        elif entry.get("approved"):
            state = f"approved by {entry.get('approved_by', 'someone')}"
        else:
            state = "awaiting approval"
            waiting.append(name)
        where = f" ({adapters_dir() / entry['file']})" if entry else ""
        print(f"  {name}: {state}, for {', '.join(ids)}{where}")
    if waiting:
        print(
            f"To approve one, read its code against the cited passages (it must compute the rule, not look answers up), then set "
            f'"approved": true and "approved_by": "<your name>" for it in {registry}. Until then the game can be previewed '
            "but not approved for students."
        )
    return DONE


def cmd_design(args: argparse.Namespace) -> int:
    """The job's game design, for the design checkpoint."""
    path = job_folder(args.job) / "rehearsal/design.json"
    if not path.is_file():
        raise SystemExit("no design yet: run `run-pipeline step " + args.job + "` until the design stage passes")
    d = json.loads(path.read_text(encoding="utf-8"))
    scores = d["scores"]
    print(f"{d['title']} ({d['id']}), about {d['minutes']:g} minutes")
    print(f"  objective: {d['objective']}")
    print(f"  transfer task: {d['transfer_task']}")
    print(f"  mechanic: {d['mechanic']['card']}: {d['mechanic']['summary']}")
    print(f"  why it fits: {d['mechanic']['why_it_fits']}")
    print(f"  scores: {sum(scores.values())}/10 ({', '.join(f'{k} {v}' for k, v in scores.items())})")
    for alt in d.get("alternatives", []):
        print(f"  not chosen: {alt['card']}: {alt['reason']}")
    for b in d["bypass_audit"]:
        print(f"  shortcut: {b['shortcut']} -> {b['repair']}")
    for n, lv in enumerate(d["levels"], 1):
        source = f"calculator {lv['answer']['adapter']}" if "adapter" in lv["answer"] else "facts " + ", ".join(lv["answer"]["facts"])
        print(f"  level {n}. {lv['title']} [{lv['concept']}; {source}; {lv['minutes']:g} min]")
        print(f"     task: {lv['task']}")
        print(f"     mastery: {lv['mastery_evidence']}")
        if lv.get("randomness"):
            print(f"     chance: {lv['randomness']}")
    return DONE


def cmd_screen(args: argparse.Namespace) -> int:
    """The new engine's screen at every move of an example game, as a review page (and serve it)."""
    folder = job_folder(args.job)
    load_request(args.job)
    engine_dir = folder / "rehearsal/engine"
    if not (engine_dir / "manifest.json").is_file():
        raise SystemExit(f"no engine yet: run `run-pipeline step {args.job}` until the engine stage passes (only a new kind of game has one)")
    if HandoffLLM(folder).path("engine", "revision.md").is_file():
        raise SystemExit(f"the engine is being revised: run `run-pipeline step {args.job}` until it passes again, then review it")
    if not (engine_dir / "ui/dist/index.html").is_file():
        print("NO SCREEN: the engine's screen wasn't built (Node.js or web/node_modules is missing), so it plays in the generic view.")
        return FAILED
    rehearsal = folder / "rehearsal"
    concepts = json.loads((rehearsal / "concepts.json").read_text(encoding="utf-8"))
    extract = json.loads((rehearsal / "extract.json").read_text(encoding="utf-8"))
    pack = json.loads((engine_dir / "example-pack.json").read_text(encoding="utf-8"))
    shots = record_game(engine_dir, pack, concepts, extract, seed=args.seed)
    out = write_review(folder / "screen", engine_dir, shots, extract)
    manifest = json.loads((engine_dir / "manifest.json").read_text(encoding="utf-8"))
    print(f"SCREEN {manifest.get('name', manifest['engine_id'])}: {len(shots)} snapshots of an example game (seed {args.seed}) in {out}")
    for n, shot in enumerate(shots):
        view = shot["view"]
        print(f"  {n:>2}. {shot['label']}: round {min(view['round'], view['rounds'])}/{view['rounds']}, you {view['scores']['student']}, rival {view['scores']['opponent']}")
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Open {url}?step=<n> (add &sandbox=off in a browser that blocks sandboxed frames, &width=640 for a narrow frame).")
    if not args.serve:
        print(f"Serve it with `run-pipeline screen {args.job} --serve`.")
        return DONE
    print(f"SERVING {url} until stopped")
    sys.stdout.flush()
    try:
        serve(out, args.port)
    except OSError as err:
        print(f"FAILED: can't serve on port {args.port}: {err}. Pass another --port.")
        return FAILED
    return DONE


def cmd_revise(args: argparse.Namespace) -> int:
    """Send a task that passed back to its agent with a reviewer's changes (the screen review)."""
    folder = job_folder(args.job)
    load_request(args.job)
    notes = args.notes or (Path(args.notes_file).read_text(encoding="utf-8") if args.notes_file else "")
    if not notes.strip():
        raise SystemExit("revise needs the reviewer's changes: --notes \"...\" or --notes-file FILE")
    trips_file = folder / "revisions.json"
    trips = json.loads(trips_file.read_text(encoding="utf-8")) if trips_file.is_file() else {}
    if trips.get(args.task, 0) >= REVISIONS and not args.force:
        print(f"REFUSED: {args.task} has been revised {trips[args.task]} times already. Stop and report to the user; pass --force only if they ask for another round.")
        return FAILED
    try:
        HandoffLLM(folder).request_revision(args.task, notes)
    except ValueError as err:
        print(f"REFUSED: {err}.")
        return FAILED
    trips[args.task] = trips.get(args.task, 0) + 1
    trips_file.write_text(json.dumps(trips, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        f"revision {trips[args.task]} of {REVISIONS} for {args.task} in job {args.job}: the changes are in "
        f"{folder / (args.task + '.revision.md')}. Hand the task to its agent skill, then run `run-pipeline step {args.job}`."
    )
    return DONE


def cmd_save(args: argparse.Namespace) -> int:
    request = load_request(args.job)
    llm = HandoffLLM(job_folder(args.job))
    if "new" in request["engine"]:
        needed = ["concepts", "design", *(["screen-design"] if needs_screen(request["engine"]["new"].get("brief")) else []), "engine"]
    else:
        needed = ["concepts", "pack"]
    missing = [t for t in needed if not llm.path(t, "response.json").is_file()]
    if missing:
        print(f"not ready: no {', '.join(missing)} response yet. Run `run-pipeline step {args.job}` until it says READY.")
        return WAITING
    db = db_path()
    library = open_server_library()
    runs = RunStore(db)
    runner = Runner(library, llm, db.parent / "runs", db, runs=runs, reserved_engine_ids=BUILTIN_ENGINES)
    run = runner.submit(request)
    print(f"run {run['id']}: {run['status']}")
    show_stages(run["report"])
    if run["status"] != "succeeded":
        failed = run["report"]["stages"][-1]
        print(f"FAILED in {failed['name']}: {run.get('error')}")
        for issue in failed["issues"]:
            print(f"  - {issue}")
        return FAILED
    for kind, ref in run["report"]["outputs"].items():
        print(f"  draft {kind}: {ref['id']} v{ref['version']}")
    print(f"Preview and approve it at {SERVER}/instructor/runs/{run['id']} (start the server with `python -m uvicorn server.main:app`).")
    return DONE


def cmd_reset(args: argparse.Namespace) -> int:
    """Start a task over, with its attempts, and every task after it (they were built on it)."""
    folder = job_folder(args.job)
    load_request(args.job)
    later = TASKS[TASKS.index(args.task):]
    handoff = re.compile(r"(task\.md|schema\.json|response(-\d+)?\.json|feedback\.md|attempts\.json|searched\.json|passed\.json)")
    files = {t: [p for name in TASK_FILES.get(t, [t]) for p in folder.glob(name + ".*") if handoff.fullmatch(p.name.split(".", 1)[1])] for t in later}
    llm = HandoffLLM(folder)
    edited = [name for name in llm.edited() if any(p.name.startswith(name + ".") for paths in files.values() for p in paths)]
    if edited and not args.discard_edits:
        print(f"REFUSED: a person edited {', '.join(f'{n}.response.json' for n in edited)}; resetting would discard their edit.")
        print("Ask the user first, then pass --discard-edits.")
        return FAILED
    trips_file = folder / "resets.json"
    trips = json.loads(trips_file.read_text(encoding="utf-8")) if trips_file.is_file() else {}
    if trips.get(args.task, 0) >= ROUND_TRIPS and not args.force:
        print(f"REFUSED: {args.task} has been sent back {trips[args.task]} times already. Stop and report to the user; pass --force only if they ask for another try.")
        return FAILED
    removed = [p for paths in files.values() for p in paths]
    for path in removed:
        path.unlink()
    trips[args.task] = trips.get(args.task, 0) + 1
    trips_file.write_text(json.dumps(trips, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        f"reset {', '.join(later)} in job {args.job}: {len(removed)} file(s) removed "
        f"(round trip {trips[args.task]} of {ROUND_TRIPS} for {args.task}). Run `run-pipeline step {args.job}` next."
    )
    return DONE


def ranking_for(query: str, library: Library) -> tuple[Any, dict[str, Any]]:
    try:
        scope = resolve_scope(query, load_index())
    except ScopeError as err:
        raise SystemExit(str(err)) from None
    return scope, rank_engines(scope, library)


def cmd_rank(args: argparse.Namespace) -> int:
    library = open_server_library()
    scope, result = ranking_for(args.query, library)
    job = args.job or f"rank-{slugify(args.query)}"
    if args.claude and result["engines"] and result["note"] is None:
        llm = HandoffLLM(job_folder(job))
        try:
            result = claude_ranking(llm, scope, result)
        except GenerationError as err:
            return handoff_result(err, llm, limit=2)
    print(f"{result['scope']['label']}: engines, best fit first (fits at {result['fit_score']}+)")
    for e in result["engines"]:
        judged = ""
        if "claude_fits" in e:
            judged = f"  Claude: {'fits' if e['claude_fits'] else 'does not fit'}: {e['claude_reason']}"
        print(f"  {e['score']:>3}  {e['id']} ({e['name']}, {e.get('status', '')}): {e['reason']}{judged}")
    if result.get("note"):
        print(result["note"])
    if result.get("claude") and result["claude"].get("new_game"):
        print(f"Claude's idea for a new kind of game: {json.dumps(result['claude']['new_game'], ensure_ascii=False)}")
    if not (result["fits"] or any(e.get("claude_fits") for e in result["engines"])):
        print(f'Nothing fits well: research a new kind of game with `run-pipeline research "{args.query}"`.')
    return DONE


def cmd_research(args: argparse.Namespace) -> int:
    library = open_server_library()
    scope, ranking = ranking_for(args.query, library)
    if ranking["note"]:
        raise SystemExit(ranking["note"])
    job = args.job or f"research-{slugify(args.query)}"
    llm = HandoffLLM(job_folder(job))
    try:
        found = research_new_game(llm, scope, ranking)
    except GenerationError as err:
        return handoff_result(err, llm, limit=2)
    out = job_folder(job) / "research.json"
    out.write_text(json.dumps({"scope": ranking["scope"], **found.to_dict()}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(found.proposals)} checked brief(s) for {ranking['scope']['label']}, saved to {out}:")
    for n, p in enumerate(found.proposals, 1):
        content = [*p.get("content", {}).get("fact_kinds", []), *p.get("content", {}).get("calculators", [])]
        print(f"  {n}. {p['name']} ({p.get('genre', '')}): made of {', '.join(content) or 'nothing named'}")
    print(f'Build one with `run-pipeline new --research {job} --proposal N --section <number> --title "..."`.')
    return DONE


def cmd_instructions(args: argparse.Namespace) -> int:
    library = open_server_library()
    try:
        engine = library.get("engines", args.engine_id, args.version)
    except LibraryError as err:
        raise SystemExit(str(err)) from None
    manifest = library.read(engine)
    if manifest.get("builtin"):
        raise SystemExit(f"{engine.name} is built in and shows its own walkthrough")
    if not shape_problems(manifest):
        raise SystemExit(f"{engine.name} v{engine.version} already has instructions on how to play")
    packs = [p for p in library.list("packs") if library.read(p).get("game") == args.engine_id]
    if not packs:
        raise SystemExit(f"{engine.name} has no pack to check instructions against")
    job = args.job or f"instructions-{args.engine_id}-v{engine.version}"
    llm = HandoffLLM(job_folder(job))
    pack = packs[0]
    try:
        result = write_instructions(llm, engine.path, library.read(pack), library.read(pack, "concepts.json"), library.read(pack, "extract.json"))
    except GenerationError as err:
        return handoff_result(err, llm, limit=3)
    files = {
        p.relative_to(engine.path).as_posix(): p.read_bytes()
        for p in engine.path.rglob("*")
        if p.is_file() and p.name not in ("manifest.json", "entry.json") and "__pycache__" not in p.parts
    }
    saved = library.put_engine(result.manifest, "draft", files=files)
    print(f"saved {saved.id} v{saved.version} as a draft with instructions; approve it on the Library page ({SERVER}/instructor).")
    return DONE


# --------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="run-pipeline", description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog="\n".join(__doc__.split("\n")[2:]))
    sub = parser.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new", help="start a job: a generation request")
    request_args(new)
    new.add_argument("--job", help="job id (default: the game id)")
    new.add_argument("--replace", action="store_true", help="delete the job's folder and start over")
    new.set_defaults(run=cmd_new)

    edit = sub.add_parser("edit", help="change a job's request")
    edit.add_argument("job")
    request_args(edit)
    edit.set_defaults(run=cmd_edit)

    for name, run, text in (
        ("step", cmd_step, "the next document to write"), ("concepts", cmd_concepts, "the job's concepts"),
        ("adapters", cmd_adapters, "the job's generated adapters"), ("design", cmd_design, "the job's game design"),
        ("save", cmd_save, "run the job for real"),
    ):
        p = sub.add_parser(name, help=text)
        p.add_argument("job")
        p.set_defaults(run=run)
        if name == "step":
            p.add_argument("--stop-after", choices=("extract", "concepts", "adapters", "design", "screen-design", "engine", "pack"), help="stop once this stage passes")

    reset = sub.add_parser("reset", help="start a task over (and every task after it)")
    reset.add_argument("job")
    reset.add_argument("task", choices=TASKS)
    reset.add_argument("--discard-edits", action="store_true", help="also discard a person's edits (only when they agree)")
    reset.add_argument("--force", action="store_true", help=f"send a task back more than {ROUND_TRIPS} times")
    reset.set_defaults(run=cmd_reset)

    screen = sub.add_parser("screen", help="the new engine's screen at every move of an example game, for review")
    screen.add_argument("job")
    screen.add_argument("--serve", action="store_true", help="serve the review page on 127.0.0.1 until stopped")
    screen.add_argument("--port", type=int, default=DEFAULT_PORT)
    screen.add_argument("--seed", type=int, default=0, help="the example game's seed")
    screen.set_defaults(run=cmd_screen)

    revise = sub.add_parser("revise", help="send a passed task back to its agent with a reviewer's changes")
    revise.add_argument("job")
    revise.add_argument("task", help="the task to revise, such as engine")
    revise.add_argument("--notes", help="the changes, in plain words")
    revise.add_argument("--notes-file", help="a file with the changes")
    revise.add_argument("--force", action="store_true", help=f"revise a task more than {REVISIONS} times")
    revise.set_defaults(run=cmd_revise)

    rank = sub.add_parser("rank", help="engines ranked for part of the book")
    rank.add_argument("query")
    rank.add_argument("--claude", action="store_true", help="also judge the ranking (a document to write)")
    rank.add_argument("--job")
    rank.set_defaults(run=cmd_rank)

    research = sub.add_parser("research", help="briefs for a new kind of game")
    research.add_argument("query")
    research.add_argument("--job")
    research.set_defaults(run=cmd_research)

    instructions = sub.add_parser("instructions", help="how-to-play instructions for an engine")
    instructions.add_argument("engine_id")
    instructions.add_argument("--version", type=int)
    instructions.add_argument("--job")
    instructions.set_defaults(run=cmd_instructions)

    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # section signs and the book's curly quotes, on Windows too
    try:
        return args.run(args)
    except ExtractStageError as err:
        print(f"FAILED: {err}")
        return FAILED


if __name__ == "__main__":
    sys.exit(main())
