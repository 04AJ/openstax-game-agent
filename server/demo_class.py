"""A simulated class, so the instructor dashboard can be shown before any real student has played.

    demo-class                                  # about 60 games over 4 weeks into data/demo.sqlite
    demo-class --plays 120 --weeks 6 --seed 2 --games founders-bio2e-12-2,heart-courier --reset

Then start the server on that database (GAME_AGENT_DB=data/demo.sqlite; the `server-demo` launch
config does this) and open /instructor/dashboard. It never writes to the real database.

Every game is played for real, through the server's own API (POST /api/games, then /actions), so it
is logged exactly as a student's game is, against the scripted rival. By default it plays every
approved game data in the library (the latest approved version of each).

How a simulated student answers: before each move it tries the legal moves on a copy of the game
(generated engines: SandboxGame.try_action, in the engine's process; Founders: a deep copy, with
moves from games/founders/simulate.py) to tell right answers from wrong ones. Then it answers right
with probability sigmoid(ability + topic ease + practice + DRIFT x week), where practice grows
toward LEARN with each earlier answer on the topic this game: every topic gets easier with
practice, some topics are harder than others, and later weeks start a little better. Some answers
come with claim-evidence-reasoning. Afterwards the game's times are moved back to its simulated
day, spread over the weeks before today.

A game whose list of moves never includes a right answer (students type their answers, and the
list only offers examples) is skipped and its games removed: a simulated class could only be wrong
at it. The report says which.
"""

from __future__ import annotations

import argparse
import copy
import math
import random
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from core import config
from core.analytics.attempts import PackInfo, graded_correct, pack_from_dir
from core.library import Library
from core.sandbox.process import SandboxGame

ROOT = Path(__file__).resolve().parents[1]
REAL_DBS = (ROOT / "data" / config.DB_FILE, ROOT / "data" / config.OLD_DB_FILE)
DEFAULT_DB = ROOT / "data" / "demo.sqlite"

LEARN = 1.8  # how much practice on a topic (in the same game) helps at most
LEARN_PACE = 3.0  # answers on a topic to get about two thirds of that help
DRIFT = 0.2  # how much better each later week starts
CER_SHARE = 0.4  # answers that come with claim-evidence-reasoning
MAX_TRIES = 24  # moves tried on a copy before choosing one
REASONING = {
    "claim": "My answer follows from the rule this question is about.",
    "evidence": "The textbook passage for this topic states that rule directly.",
    "reasoning": "Applying the rule to these parents or this case gives the answer I chose.",
}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB, help=f"the demo database (default {DEFAULT_DB.relative_to(ROOT)})")
    ap.add_argument("--library", type=Path, default=None, help="the library to play from (default: the real one)")
    ap.add_argument("--plays", type=int, default=60, help="games to play (default 60)")
    ap.add_argument("--weeks", type=int, default=4, help="weeks the games are spread over, ending today (default 4)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--games", default="", help="comma-separated game data ids (default: every approved one)")
    ap.add_argument("--max-actions", type=int, default=80, help="student moves per game at most")
    ap.add_argument("--reset", action="store_true", help="delete the demo database first")
    args = ap.parse_args(argv)
    try:
        report = seed_class(
            args.db, args.library, args.plays, args.weeks, args.seed, [g for g in args.games.split(",") if g], args.max_actions, args.reset
        )
    except ValueError as err:
        sys.exit(f"demo-class: {err}")
    for line in report:
        print(line)


def seed_class(
    db: Path,
    library_root: Path | None = None,
    plays: int = 60,
    weeks: int = 4,
    seed: int = 1,
    game_ids: list[str] | None = None,
    max_actions: int = 80,
    reset: bool = False,
    now: datetime | None = None,
) -> list[str]:
    """Play `plays` simulated games into `db`. Returns a report, one line per game data."""
    from fastapi.testclient import TestClient

    from server.app import create_app

    db = Path(db)
    if any(db.resolve() == real.resolve() for real in REAL_DBS):
        raise ValueError(f"{db} is the real database; the demo class writes to its own (e.g. {DEFAULT_DB.relative_to(ROOT)})")
    if reset and db.exists():
        db.unlink()
    library_root = Path(library_root or config.env("LIBRARY") or ROOT / "data" / "library")
    app = create_app(db_path=db, library_root=library_root, llm_opponent=None, pipeline_llm=None, web_dist=db.parent / ".no-web")
    rng = random.Random(seed)
    now = now or datetime.now(timezone.utc)
    monday = (now - timedelta(days=now.weekday())).replace(hour=8, minute=0, second=0, microsecond=0)
    start = monday - timedelta(weeks=weeks - 1)  # whole calendar weeks, the last one being this week
    played: Counter[str] = Counter()
    right: Counter[str] = Counter()
    answered: Counter[str] = Counter()
    library = Library(library_root)  # create_app has seeded the built-in games into it
    available = {e.id: e for e in library.list("games", status="approved")}  # the latest approved version of each
    ids = game_ids or sorted(available)
    missing = [g for g in ids if g not in available]
    if missing:
        raise ValueError(f"no approved game data {missing}; approved: {sorted(available)}")
    if not ids:
        raise ValueError("the library has no approved game data")
    packs: dict[str, PackInfo] = {}
    for game_id in ids:
        entry = library.resolve_game(game_id, available[game_id].version)["pack"]
        packs[game_id] = pack_from_dir(entry.path, (entry.id, entry.version))
    active, skipped = list(ids), []
    keys: dict[str, list[str]] = defaultdict(list)
    with TestClient(app) as client:
        ease: dict[tuple[str, str | None], float] = {}
        for i in range(plays):
            if not active:
                break
            game_id = active[i % len(active)]
            week = min(weeks - 1, i * weeks // max(plays, 1))
            when = min(start + timedelta(weeks=week, days=rng.uniform(0, 6.5)), now - timedelta(minutes=5 + plays - i))
            student = _Student(rng.gauss(0, 0.6), week, rng, ease, packs[game_id])
            body = {"game_data_id": game_id, "game_data_version": available[game_id].version, "seed": rng.randrange(2**31)}
            started = client.post("/api/games", json=body)
            if started.status_code != 200:
                raise ValueError(f"could not start {game_id}: {started.text}")
            game_key = started.json()["id"]
            game = app.state.games[game_key]
            try:
                for _ in range(max_actions):
                    if game.over:
                        break
                    move = student.choose(game)
                    if move is None:
                        break
                    reply = client.post(f"/api/games/{game_key}/actions", json=move)
                    if reply.status_code == 400 and "reasoning" in move:
                        reply = client.post(f"/api/games/{game_key}/actions", json={k: v for k, v in move.items() if k != "reasoning"})
                    if reply.status_code != 200:
                        break
            finally:
                close = getattr(game, "close", None)
                if callable(close):
                    close()
                app.state.games.pop(game_key, None)
            keys[game_id].append(game_key)
            if student.tried_graded and not student.found_right:
                # Its moves never include a right answer to try (students type their answers): a simulated
                # class could only ever be wrong at it, which would mislead. Leave it out.
                active.remove(game_id)
                skipped.append(game_id)
                _delete(db, keys.pop(game_id))
                continue
            played[game_id] += 1
            answers, good = _backdate(db, game_key, when)
            answered[game_id] += answers
            right[game_id] += good
    report = [f"{sum(played.values())} games over {weeks} weeks into {db}"]
    for game_id in sorted(played):
        n = answered[game_id]
        accuracy = f"{right[game_id] / n:.0%} right" if n else "no graded answers"
        report.append(f"  {game_id}: {played[game_id]} games, {n} answers, {accuracy}")
    for game_id in skipped:
        report.append(f"  {game_id}: skipped (its list of moves never offers a right answer to choose)")
    return report


class _Student:
    """One simulated play: an ability, a week, and what it has answered so far this game."""

    def __init__(self, ability: float, week: int, rng: random.Random, ease: dict[tuple[str, str | None], float], pack: PackInfo):
        self.ability, self.week, self.rng, self.ease, self.pack = ability, week, rng, ease, pack
        self.seen: Counter[str | None] = Counter()
        self.tried_graded = self.found_right = False

    def choose(self, game: Any) -> dict[str, Any] | None:
        moves = _moves(game)
        if not moves:
            return None
        self.rng.shuffle(moves)
        tried: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
        for move in moves[:MAX_TRIES]:
            events = _try(game, move)
            if events is None:
                continue
            graded = next((e for e in events if e.get("actor") == "student" and graded_correct(e.get("data") or {}) is not None), None)
            tried.append((move, graded))
            outcomes = {graded_correct(e["data"]) for _, e in tried if e}
            if outcomes == {True, False}:
                break
        if not tried:
            return None
        graded = [(m, e) for m, e in tried if e]
        if not graded:
            return self.rng.choice(tried)[0]
        self.tried_graded = True
        self.found_right = self.found_right or any(graded_correct(e["data"]) for _, e in graded)
        concept = self.pack.index.resolve(graded[0][1]["data"])
        practice = LEARN * (1 - math.exp(-self.seen[concept] / LEARN_PACE))
        chance = _sigmoid(self.ability + self._ease(concept) + practice + DRIFT * self.week)
        want = self.rng.random() < chance
        same = [(m, e) for m, e in graded if self.pack.index.resolve(e["data"]) == concept]
        pool = [m for m, e in same if graded_correct(e["data"]) == want] or [m for m, e in graded if graded_correct(e["data"]) == want] or [m for m, _ in graded]
        self.seen[concept] += 1
        move = self.rng.choice(pool)
        return {**move, "reasoning": REASONING} if self.rng.random() < CER_SHARE else move

    def _ease(self, concept: str | None) -> float:
        key = (self.pack.section, concept)
        if key not in self.ease:
            self.ease[key] = self.rng.uniform(-1.4, 0.8)
        return self.ease[key]


def _moves(game: Any) -> list[dict[str, Any]]:
    if hasattr(game, "student_moves"):
        return list(game.student_moves())
    from games.founders.simulate import student_candidates  # Founders takes a free-form prediction

    return student_candidates(game)


def _try(game: Any, move: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The events `move` would add, or None if the game refuses it. The game itself is unchanged."""
    try:
        if isinstance(game, SandboxGame):
            return game.try_action(move)
        memo = {id(game.pack): game.pack} if hasattr(game, "pack") else {}  # packs never change: share, don't copy
        trial = copy.deepcopy(game, memo)
        before = len(trial.events)
        trial.act(move)
        return trial.events[before:]
    except ValueError:
        return None


def _backdate(db: Path, game_id: str, when: datetime) -> tuple[int, int]:
    """Move a game's times to its simulated day (a second per event). Returns its graded answers and right ones."""
    import json

    conn = sqlite3.connect(db)
    try:
        with conn:
            conn.execute("UPDATE games SET created = ? WHERE id = ?", (_iso(when), game_id))
            rows = conn.execute("SELECT seq, actor, data FROM events WHERE game_id = ?", (game_id,)).fetchall()
            conn.executemany(
                "UPDATE events SET created = ? WHERE game_id = ? AND seq = ?", [(_iso(when + timedelta(seconds=seq)), game_id, seq) for seq, _, _ in rows]
            )
    finally:
        conn.close()
    graded = [c for _, actor, data in rows if actor == "student" and (c := graded_correct(json.loads(data))) is not None]
    return len(graded), sum(graded)


def _delete(db: Path, game_ids: list[str]) -> None:
    conn = sqlite3.connect(db)
    try:
        with conn:
            for game_id in game_ids:
                conn.execute("DELETE FROM events WHERE game_id = ?", (game_id,))
                conn.execute("DELETE FROM games WHERE id = ?", (game_id,))
    finally:
        conn.close()


def _iso(when: datetime) -> str:
    return when.astimezone(timezone.utc).isoformat(timespec="seconds")


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


if __name__ == "__main__":
    main()
