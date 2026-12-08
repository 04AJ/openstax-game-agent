"""Versioned library of engines, packs, settings, and game data.

Layout (one directory per version; content never changes once written):

    <root>/engines/<id>/v<n>/manifest.json
    <root>/packs/<id>/v<n>/pack.json, concepts.json, extract.json
    <root>/settings/<id>/v<n>/settings.json
    <root>/games/<id>/v<n>/game.json
    every version dir also holds entry.json (name, status, created, parent_version)

A pack version is self-contained: its pack.json points at the concepts.json and
extract.json beside it, so `load_pack(path, root=version_dir)` validates and loads it.
Game data pins one version of an engine, a pack, and a settings preset.

The files are the source of truth. SQLite holds an index of entry.json that is
rebuilt from the files on startup. Only `status` (draft -> approved) ever changes
after a version is written.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import sqlite3
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterable

from jsonschema import Draft202012Validator

from core.schema import load_schema
from core.validation import Issue, errors, validate_pack

KINDS = ("engines", "packs", "settings", "games")
MAIN_FILE = {"engines": "manifest.json", "packs": "pack.json", "settings": "settings.json", "games": "game.json"}
STATUSES = ("draft", "approved")
ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

# How each engine's packs are validated, keyed by the pack's "game" field.
PACK_VALIDATORS: dict[str, Callable[[dict[str, Any], Path], list[Issue]]] = {"founders": validate_pack}

SCHEMA = """
CREATE TABLE IF NOT EXISTS library (
    kind TEXT NOT NULL,
    id TEXT NOT NULL,
    version INTEGER NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    created TEXT NOT NULL,
    parent_version INTEGER,
    PRIMARY KEY (kind, id, version)
);
"""


class LibraryError(ValueError):
    """A library request that cannot be done: unknown entry, invalid content, or a bad pairing."""

    def __init__(self, message: str, issues: Iterable[Issue | str] = ()):
        self.issues = [str(i) for i in issues]
        super().__init__(message + ("".join(f"\n  {i}" for i in self.issues)))


@dataclass(frozen=True)
class Entry:
    kind: str
    id: str
    version: int
    name: str
    status: str
    created: str
    parent_version: int | None
    path: Path  # the version directory

    @property
    def file(self) -> Path:
        return self.path / MAIN_FILE[self.kind]

    def ref(self) -> dict[str, Any]:
        return {"id": self.id, "version": self.version}

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if k != "path"}


class Library:
    def __init__(
        self,
        root: str | Path,
        db_path: str | Path = ":memory:",
        settings_checks: dict[str, Callable[[dict[str, Any]], Any]] | None = None,
        pack_checker: Callable[[str], Callable[[dict[str, Any], Path], list[str]] | None] | None = None,
        settings_checker: Callable[[str], Callable[[dict[str, Any]], Any] | None] | None = None,
    ):
        """`settings_checks` maps an engine id to a function that raises ValueError when
        that engine cannot use a settings preset (e.g. games.founders.game_rules).
        For engines not built in (generated engines), `pack_checker(game)` returns a function
        (pack, pack_dir) -> problems, and `settings_checker(engine_id)` a settings check, or None."""
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.executescript(SCHEMA)
        self.settings_checks = dict(settings_checks or {})
        self.pack_checker = pack_checker
        self.settings_checker = settings_checker
        # One connection is shared by the server's request threads: every statement on it, reads
        # included, runs under _lock. Writes also take _writing for their whole length (version
        # numbers, folders, the pack checks), which can take seconds, so reads never wait for them.
        self._lock = threading.RLock()
        self._writing = threading.Lock()
        self.reindex()

    # ----------------------------------------------------------------------- reading

    def reindex(self) -> None:
        """Rebuild the SQLite index from the entry.json files."""
        rows = []
        for kind in KINDS:
            for entry_file in sorted((self.root / kind).glob("*/v*/entry.json")):
                meta = json.loads(entry_file.read_text(encoding="utf-8"))
                rows.append((kind, meta["id"], meta["version"], meta["name"], meta["status"], meta["created"], meta["parent_version"]))
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM library")
            self.conn.executemany("INSERT INTO library VALUES (?, ?, ?, ?, ?, ?, ?)", rows)

    def get(self, kind: str, id: str, version: int | None = None) -> Entry:
        """One version, or the latest version when `version` is None."""
        _check_kind(kind)
        with self._lock:
            if version is None:
                row = self.conn.execute(
                    "SELECT * FROM library WHERE kind = ? AND id = ? ORDER BY version DESC LIMIT 1", (kind, id)
                ).fetchone()
            else:
                row = self.conn.execute("SELECT * FROM library WHERE kind = ? AND id = ? AND version = ?", (kind, id, version)).fetchone()
        if row is None:
            raise LibraryError(f"no {kind} entry {id!r}" + (f" version {version}" if version is not None else ""))
        return self._entry(row)

    def exists(self, kind: str, id: str) -> bool:
        _check_kind(kind)
        with self._lock:
            return self.conn.execute("SELECT 1 FROM library WHERE kind = ? AND id = ?", (kind, id)).fetchone() is not None

    def versions(self, kind: str, id: str) -> list[Entry]:
        _check_kind(kind)
        with self._lock:
            rows = self.conn.execute("SELECT * FROM library WHERE kind = ? AND id = ? ORDER BY version", (kind, id)).fetchall()
        return [self._entry(r) for r in rows]

    def list(self, kind: str, status: str | None = None) -> list[Entry]:
        """The latest version of each entry (the latest with `status`, if given), by id."""
        _check_kind(kind)
        where, args = ("AND status = ?", (kind, status, kind, status)) if status else ("", (kind, kind))
        with self._lock:
            rows = self.conn.execute(
                f"""SELECT l.* FROM library l
                    JOIN (SELECT id, MAX(version) AS v FROM library WHERE kind = ? {where} GROUP BY id) m
                      ON l.id = m.id AND l.version = m.v
                    WHERE l.kind = ? {where.replace("status", "l.status")}
                    ORDER BY l.id""",
                args,
            ).fetchall()
        return [self._entry(r) for r in rows]

    def read(self, entry: Entry, name: str | None = None) -> dict[str, Any]:
        """A version's main JSON file (or another file in it, by name)."""
        return json.loads((entry.path / (name or MAIN_FILE[entry.kind])).read_text(encoding="utf-8"))

    def resolve_game(self, game_id: str, version: int | None = None) -> dict[str, Entry]:
        """A game data entry and the engine, pack, and settings versions it pins."""
        game = self.get("games", game_id, version)
        data = self.read(game)
        return {
            "game": game,
            "engine": self.get("engines", data["engine"]["id"], data["engine"]["version"]),
            "pack": self.get("packs", data["pack"]["id"], data["pack"]["version"]),
            "settings": self.get("settings", data["settings"]["id"], data["settings"]["version"]),
        }

    # ----------------------------------------------------------------------- writing

    def put_engine(
        self, manifest: dict[str, Any], status: str = "draft", files: dict[str, bytes] | None = None, check_instructions: bool = True
    ) -> Entry:
        """A new engine version: its manifest plus any code or asset files (paths relative to the version dir).

        `check_instructions=False` only for a copy of a version a person already approved, whose instructions
        may predate today's limits (games/builtins.py seed_shipped); students can still play such engines."""
        problems = [f"manifest needs {k!r}" for k in ("engine_id", "name") if not manifest.get(k)]
        if problems:
            raise LibraryError("invalid engine manifest", problems)
        if status == "approved" and check_instructions:
            _check_instructions(manifest)
        contents: dict[str, Any] = {"manifest.json": manifest}
        for rel, data in (files or {}).items():
            parts = PurePosixPath(rel.replace("\\", "/"))
            if Path(rel).anchor or parts.is_absolute() or ":" in rel or ".." in parts.parts or str(parts) in ("manifest.json", "entry.json"):
                raise LibraryError(f"engine file path {rel!r} is not allowed")
            contents[rel] = data
        return self._write("engines", manifest["engine_id"], manifest["name"], status, contents)

    def put_pack(
        self,
        pack_id: str,
        pack: dict[str, Any],
        concepts: dict[str, Any],
        extract: dict[str, Any],
        status: str = "draft",
    ) -> Entry:
        """A new pack version, stored with its own concept map and extract. Refused if it fails validation."""
        contents, check = self._pack_contents(pack, concepts, extract)
        pack = contents["pack.json"]
        return self._write("packs", pack_id, pack.get("title") or pack_id, status, contents, check=check)

    def check_pack(self, pack: dict[str, Any], concepts: dict[str, Any], extract: dict[str, Any]) -> list[str]:
        """The problems put_pack would refuse this pack for, without saving anything (the pack editor's live check)."""
        contents, check = self._pack_contents(pack, concepts, extract)
        scratch = self.root / ".checks" / uuid.uuid4().hex
        try:
            for rel, data in contents.items():
                scratch.mkdir(parents=True, exist_ok=True)
                _write_json(scratch / rel, data)
            return [str(p) for p in check(scratch)]
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def _pack_contents(
        self, pack: dict[str, Any], concepts: dict[str, Any], extract: dict[str, Any]
    ) -> tuple[dict[str, Any], Callable[[Path], list[Any]]]:
        """A pack version's files (pack pointing at the concepts and extract beside it) and its validation check."""
        pack, concepts = copy.deepcopy(pack), copy.deepcopy(concepts)
        if not isinstance(pack.get("source"), dict):
            raise LibraryError("invalid pack", ["pack needs a 'source' object"])
        pack["concepts"] = "concepts.json"
        pack["source"]["extract"] = concepts["source"]["extract"] = "extract.json"
        validator = PACK_VALIDATORS.get(pack.get("game"))
        checker = None if validator or not self.pack_checker else self.pack_checker(pack.get("game"))
        if validator is None and checker is None:
            raise LibraryError(f"no validator for packs of game {pack.get('game')!r}")
        contents = {"pack.json": pack, "concepts.json": concepts, "extract.json": extract}
        check = (lambda d: errors(validator(pack, d))) if validator else (lambda d: checker(pack, d))
        return contents, check

    def put_pack_files(self, pack_id: str, pack_path: str | Path, root: str | Path, status: str = "draft") -> Entry:
        """put_pack from files on disk, e.g. the golden pack in the repo (paths in it resolve against `root`)."""
        root = Path(root)
        pack = _load(Path(pack_path))
        concepts = _load(root / pack["concepts"])
        return self.put_pack(pack_id, pack, concepts, _load(root / pack["source"]["extract"]), status)

    def put_settings(self, settings: dict[str, Any], status: str = "draft") -> Entry:
        problems = [e.message for e in Draft202012Validator(load_schema("game-settings")).iter_errors(settings)]
        if problems:
            raise LibraryError("invalid settings", problems)
        return self._write("settings", settings["settings_id"], settings["name"], status, {"settings.json": settings})

    def pair(
        self,
        game_id: str,
        title: str,
        engine: tuple[str, int | None],
        pack: tuple[str, int | None],
        settings: tuple[str, int | None],
        status: str = "draft",
    ) -> Entry:
        """New game data pinning an engine, a pack, and a settings version (None = latest).

        Refused unless the pack is for that engine, the settings' concept focus exists in the
        pack's concept map, and the engine accepts the settings.
        """
        e, p, s = self.get("engines", *engine), self.get("packs", *pack), self.get("settings", *settings)
        manifest, pack_data, settings_data = self.read(e), self.read(p), self.read(s)
        concepts = self.read(p, "concepts.json")
        problems = []
        if pack_data.get("game") != manifest["engine_id"]:
            problems.append(f"pack {p.id!r} is for engine {pack_data.get('game')!r}, not {manifest['engine_id']!r}")
        known = {c["id"] for c in concepts.get("concepts", [])}
        missing = [c for c in settings_data.get("concept_focus", []) if c not in known]
        if missing:
            problems.append(f"settings {s.id!r} focus on concepts pack {p.id!r} does not have: {missing}")
        check = self.settings_checks.get(manifest["engine_id"])
        if check is None and self.settings_checker is not None:
            check = self.settings_checker(manifest["engine_id"])
        if check is not None:
            try:
                check(settings_data)
            except ValueError as err:
                problems.append(f"engine {e.id!r} cannot use settings {s.id!r}: {err}")
        if problems:
            raise LibraryError(f"cannot pair game {game_id!r}", problems)
        data = {"schema_version": "0.1", "game_id": game_id, "title": title, "engine": e.ref(), "pack": p.ref(), "settings": s.ref()}
        schema_problems = [x.message for x in Draft202012Validator(load_schema("game-data")).iter_errors(data)]
        if schema_problems:
            raise LibraryError("invalid game data", schema_problems)
        return self._write("games", game_id, title, status, {"game.json": data})

    def approve(self, kind: str, id: str, version: int) -> Entry:
        """Mark a version approved. Game data needs its engine, pack, and settings approved first,
        and neither a pack nor a game is approved while its concept map needs a generated adapter
        a person hasn't approved (packs/adapters/<book>/registry.json)."""
        entry = self.get(kind, id, version)
        if kind == "engines":
            _check_instructions(json.loads((entry.path / "manifest.json").read_text(encoding="utf-8")))
        if kind == "packs":
            _check_adapters(entry.path / "concepts.json", f"pack {id!r}")
        if kind == "games":
            parts = self.resolve_game(id, version)
            drafts = [f"{k} {p.id} v{p.version}" for k, p in parts.items() if k != "game" and p.status != "approved"]
            if drafts:
                raise LibraryError(f"approve these before game {id!r}", drafts)
            _check_adapters(parts["pack"].path / "concepts.json", f"game {id!r}")
        meta = json.loads((entry.path / "entry.json").read_text(encoding="utf-8"))
        meta["status"] = "approved"
        _write_json(entry.path / "entry.json", meta)
        with self._lock, self.conn:
            self.conn.execute("UPDATE library SET status = 'approved' WHERE kind = ? AND id = ? AND version = ?", (kind, id, version))
        return self.get(kind, id, version)

    # ----------------------------------------------------------------------- internals

    def _write(
        self,
        kind: str,
        id: str,
        name: str,
        status: str,
        contents: dict[str, Any],
        check: Callable[[Path], list[Issue]] | None = None,
    ) -> Entry:
        if not ID.match(id or ""):
            raise LibraryError(f"{kind} id {id!r} must be lowercase words joined by hyphens")
        if status not in STATUSES:
            raise LibraryError(f"status must be one of {STATUSES}")
        with self._writing:
            folder = self.root / kind / id
            folder.mkdir(parents=True, exist_ok=True)
            with self._lock:
                row = self.conn.execute("SELECT MAX(version) FROM library WHERE kind = ? AND id = ?", (kind, id)).fetchone()
            parent = row[0]
            version = (parent or 0) + 1
            tmp = folder / f".tmp-{uuid.uuid4().hex}"
            tmp.mkdir()
            try:
                for rel, data in contents.items():
                    target = tmp / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if isinstance(data, bytes):
                        target.write_bytes(data)
                    else:
                        _write_json(target, data)
                if check is not None:
                    problems = check(tmp)
                    if problems:
                        raise LibraryError(f"{kind} {id!r} failed validation", problems)
                meta = {"id": id, "version": version, "name": name, "status": status, "created": _now(), "parent_version": parent}
                _write_json(tmp / "entry.json", meta)
                final = folder / f"v{version}"
                os.replace(tmp, final)
            except BaseException:
                shutil.rmtree(tmp, ignore_errors=True)
                raise
            with self._lock, self.conn:
                self.conn.execute(
                    "INSERT INTO library VALUES (?, ?, ?, ?, ?, ?, ?)", (kind, id, version, name, status, meta["created"], parent)
                )
        return self.get(kind, id, version)

    def _entry(self, row: tuple) -> Entry:
        kind, id, version, name, status, created, parent = row
        return Entry(kind, id, version, name, status, created, parent, self.root / kind / id / f"v{version}")


def _check_kind(kind: str) -> None:
    if kind not in KINDS:
        raise LibraryError(f"unknown library kind {kind!r}; kinds are {list(KINDS)}")


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def unapproved_adapters(concepts: dict[str, Any]) -> list[str]:
    """The generated adapters this concept map's concepts compute with that no person has approved."""
    from core.calculators.generated import GENERATED

    entries = GENERATED.entries()
    return sorted({
        c["adapter"] for c in concepts.get("concepts", [])
        if c.get("adapter") in entries and not entries[c["adapter"]].get("approved")
    })


def _check_adapters(concepts_path: Path, what: str) -> None:
    if not concepts_path.is_file():
        return
    waiting = unapproved_adapters(json.loads(concepts_path.read_text(encoding="utf-8")))
    if waiting:
        raise LibraryError(
            f"{what} uses generated adapters no one has approved yet: review each one's code against the textbook, "
            "then set \"approved\": true and \"approved_by\" in packs/adapters/bio2e/registry.json",
            [f"adapter {name!r} is not approved" for name in waiting],
        )


def _check_instructions(manifest: dict[str, Any]) -> None:
    """Students must be told how to play: an engine without instructions can't be approved
    (built-in engines show their own walkthrough)."""
    from core.instructions import shape_problems

    if manifest.get("builtin"):
        return
    problems = shape_problems(manifest)
    if problems:
        raise LibraryError(f"engine {manifest.get('engine_id')!r} has no instructions on how to play; add them before approving it", problems)
