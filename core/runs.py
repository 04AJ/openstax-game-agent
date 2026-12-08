"""Runs: the record of how every library version was made, and where an instructor approves it.

A run is a row in the SQLite `runs` table. Its `kind` says what made it:

    generate   the pipeline (core.pipeline.Runner): stages, a report, drafts at the end
    pair       the Pair page: one game data entry pinning an engine, a pack, and settings
    settings   the Settings page: one settings preset version
    edit       the pack editor on a run page: a new pack version, and the game it plays in re-pinned to it
    import     library versions saved some other way (a script, or before runs were kept)
    built-in   the entries the server seeds from the repo (already approved)

Only generated runs need Claude; the others are recorded the moment their entries are saved
and finish at once. Every run's `report.outputs` names what it made ({"engine": ref, "pack":
ref, "settings": ref, "game": ref}), and the `run_outputs` table indexes those, so each library
version knows its run: the Library links every name to its run page, where drafts are approved.
`adopt` gives a run to any version that has none (built-ins, script saves, older databases).
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

KINDS = ("generate", "pair", "settings", "edit", "import", "built-in")
OUTPUT_KINDS = {"engine": "engines", "pack": "packs", "settings": "settings", "game": "games"}  # report key -> library kind
LIBRARY_KEYS = {v: k for k, v in OUTPUT_KINDS.items()}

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
CREATE TABLE IF NOT EXISTS run_outputs (
    kind TEXT NOT NULL,            -- library kind: engines, packs, settings, games
    id TEXT NOT NULL,
    version INTEGER NOT NULL,
    run_id TEXT NOT NULL,          -- the run that made this version (the first one recorded)
    PRIMARY KEY (kind, id, version)
);
"""
COLUMNS = "id, kind, status, stage, request, report, error, created, updated"


class RunStore:
    def __init__(self, db_path: str | Path = ":memory:"):
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.executescript(SCHEMA)
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(runs)")}
        if "owner" not in columns:  # databases from before owners
            self.conn.execute("ALTER TABLE runs ADD COLUMN owner INTEGER")
        if "kind" not in columns:  # databases from before run kinds: every run was a generated one
            self.conn.execute("ALTER TABLE runs ADD COLUMN kind TEXT NOT NULL DEFAULT 'generate'")
        self._lock = threading.Lock()  # one sqlite connection shared by request threads and run threads
        self._adopting = threading.Lock()  # one adoption at a time, so a version never gets two runs
        with self._lock, self.conn:
            for run_id, report in self.conn.execute("SELECT id, report FROM runs ORDER BY created, id").fetchall():
                self._index(run_id, json.loads(report).get("outputs", {}))

    # ----------------------------------------------------------------------- runs

    def create(self, kind: str, request: dict[str, Any], status: str = "queued", report: dict[str, Any] | None = None) -> str:
        if kind not in KINDS:
            raise ValueError(f"unknown run kind {kind!r}")
        run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        report = report or {"stages": [], "outputs": {}}
        now = _now()
        with self._lock, self.conn:
            self.conn.execute(
                f"INSERT INTO runs ({COLUMNS}, owner) VALUES (?, ?, ?, NULL, ?, ?, NULL, ?, ?, ?)",
                (run_id, kind, status, json.dumps(request), json.dumps(report), now, now, os.getpid()),
            )
            self._index(run_id, report.get("outputs", {}))
        return run_id

    def record(self, kind: str, request: dict[str, Any], outputs: dict[str, Any]) -> dict[str, Any]:
        """A run that finished when its entries were saved (pair, settings, import, built-in)."""
        return self.get(self.create(kind, request, "succeeded", {"stages": [], "outputs": outputs}))

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute(f"SELECT {COLUMNS} FROM runs WHERE id = ?", (run_id,)).fetchone()
        return _row(row) if row else None

    def list(self, kind: str | None = None) -> list[dict[str, Any]]:
        where, args = ("WHERE kind = ?", (kind,)) if kind else ("", ())
        with self._lock:
            rows = self.conn.execute(f"SELECT {COLUMNS} FROM runs {where} ORDER BY created DESC, id DESC", args).fetchall()
        return [_row(r) for r in rows]

    def update(self, run_id: str, **fields: Any) -> None:
        if "report" in fields:
            outputs = fields["report"].get("outputs", {})
            fields["report"] = json.dumps(fields["report"])
        fields["updated"] = _now()
        sets = ", ".join(f"{k} = ?" for k in fields)
        with self._lock, self.conn:
            self.conn.execute(f"UPDATE runs SET {sets} WHERE id = ?", (*fields.values(), run_id))
            if "report" in fields:
                self._index(run_id, outputs)

    def fail_interrupted(self, alive: Callable[[int], bool]) -> None:
        """Runs left queued or running by a process that has since stopped can never finish;
        mark them failed. Runs owned by a live process (another server, a script) are left alone."""
        with self._lock, self.conn:
            rows = self.conn.execute("SELECT id, owner FROM runs WHERE status IN ('queued', 'running')").fetchall()
            dead = [run_id for run_id, owner in rows if owner is None or not alive(owner)]
            self.conn.executemany(
                "UPDATE runs SET status = 'failed', error = 'the process running it stopped before it finished', updated = ? WHERE id = ?",
                [(_now(), run_id) for run_id in dead],
            )

    # ----------------------------------------------------------------------- library versions

    def run_for(self, kind: str, id: str, version: int) -> str | None:
        """The id of the run that made a library version."""
        with self._lock:
            row = self.conn.execute("SELECT run_id FROM run_outputs WHERE kind = ? AND id = ? AND version = ?", (kind, id, version)).fetchone()
        return row[0] if row else None

    def adopt(self, library: Any, built_in: Callable[[Any], bool]) -> list[str]:
        """Give every library version without a run a `built-in` (when `built_in(entry)`) or
        `import` run. A game data version takes the parts it pins that have no run either, so
        approving it from its run page approves them all. Returns the new run ids."""
        with self._adopting:
            return self._adopt(library, built_in)

    def _adopt(self, library: Any, built_in: Callable[[Any], bool]) -> list[str]:
        with self._lock:
            have = {tuple(r) for r in self.conn.execute("SELECT kind, id, version FROM run_outputs")}
        orphans = [
            e
            for kind in OUTPUT_KINDS.values()
            for latest in library.list(kind)
            for e in library.versions(kind, latest.id)
            if (kind, e.id, e.version) not in have
        ]
        if not orphans:
            return []
        left = {(e.kind, e.id, e.version): e for e in orphans}
        groups = []
        for game in [e for e in orphans if e.kind == "games"]:
            parts = library.resolve_game(game.id, game.version)
            group = [left.pop(("games", game.id, game.version))]
            group += [left.pop((p.kind, p.id, p.version)) for k, p in parts.items() if k != "game" and (p.kind, p.id, p.version) in left]
            groups.append(group)
        groups += [[e] for e in left.values()]
        made = []
        for group in groups:
            main = group[0]
            kind = "built-in" if all(built_in(e) for e in group) else "import"
            note = "Built into the server from the repository." if kind == "built-in" else "Saved to the library outside the Generate, Pair, and Settings pages (for example by a script), or before runs were kept."
            outputs = {LIBRARY_KEYS[e.kind]: {"id": e.id, "version": e.version} for e in group}
            made.append(self.record(kind, {"title": main.name, "note": note}, outputs)["id"])
        return made

    def _index(self, run_id: str, outputs: dict[str, Any]) -> None:
        for key, ref in (outputs or {}).items():
            kind = OUTPUT_KINDS.get(key)
            if kind and isinstance(ref, dict) and ref.get("id") and ref.get("version") is not None:
                self.conn.execute("INSERT OR IGNORE INTO run_outputs (kind, id, version, run_id) VALUES (?, ?, ?, ?)", (kind, ref["id"], int(ref["version"]), run_id))


def _row(row: tuple) -> dict[str, Any]:
    id, kind, status, stage, request, report, error, created, updated = row
    return {
        "id": id, "kind": kind, "status": status, "stage": stage, "request": json.loads(request), "report": json.loads(report),
        "error": error, "created": created, "updated": updated,
    }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
