"""SQLite event log. Every game event is stored, so the learner model and the report can replay play."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    id TEXT PRIMARY KEY,
    seed INTEGER NOT NULL,
    pack TEXT NOT NULL,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    game_id TEXT NOT NULL REFERENCES games(id),
    seq INTEGER NOT NULL,
    round INTEGER NOT NULL,
    actor TEXT NOT NULL,
    kind TEXT NOT NULL,
    data TEXT NOT NULL,
    created TEXT NOT NULL,
    PRIMARY KEY (game_id, seq)
);
"""


class EventLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.executescript(SCHEMA)
        self._lock = threading.Lock()  # one connection shared by the server's request threads

    def add_game(self, game_id: str, seed: int, pack: str) -> None:
        with self._lock, self.conn:
            self.conn.execute("INSERT INTO games VALUES (?, ?, ?, ?)", (game_id, seed, pack, _now()))

    def add_events(self, game_id: str, events: list[dict[str, Any]]) -> None:
        with self._lock, self.conn:
            self.conn.executemany(
                "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(game_id, e["seq"], e["round"], e["actor"], e["kind"], json.dumps(e["data"]), _now()) for e in events],
            )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
