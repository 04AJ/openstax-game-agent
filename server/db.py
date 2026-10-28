"""SQLite event log. Every game event is stored, so the learner model and the report can replay play."""

from __future__ import annotations

import json
import sqlite3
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
CREATE VIEW IF NOT EXISTS predictions AS
SELECT
    game_id,
    round,
    json_extract(data, '$.habitat') AS habitat,
    json_extract(data, '$.gene') AS gene,
    json_extract(data, '$.evaluation.correct') AS correct,
    json_extract(data, '$.evaluation.inference_correct') AS inference_correct,
    json_extract(data, '$.evaluation.punnett_correct') AS punnett_correct,
    json_extract(data, '$.evaluation.misconceptions') AS misconceptions,
    json_extract(data, '$.reasoning') AS reasoning
FROM events
WHERE kind = 'breed' AND actor = 'student';
CREATE VIEW IF NOT EXISTS grounding AS
SELECT
    game_id,
    round,
    json_extract(data, '$.explanation') AS explanation_seq,
    json_extract(data, '$.kind') AS kind,
    json_extract(data, '$.habitat') AS habitat,
    json_extract(data, '$.passed') AS passed,
    json_extract(data, '$.problems') AS problems
FROM events
WHERE kind = 'grounding';
"""


class EventLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.executescript(SCHEMA)

    def add_game(self, game_id: str, seed: int, pack: str) -> None:
        with self.conn:
            self.conn.execute("INSERT INTO games VALUES (?, ?, ?, ?)", (game_id, seed, pack, _now()))

    def add_events(self, game_id: str, events: list[dict[str, Any]]) -> None:
        with self.conn:
            self.conn.executemany(
                "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(game_id, e["seq"], e["round"], e["actor"], e["kind"], json.dumps(e["data"]), _now()) for e in events],
            )

    def predictions(self, game_id: str) -> list[dict[str, Any]]:
        cursor = self.conn.execute("SELECT * FROM predictions WHERE game_id = ? ORDER BY round", (game_id,))
        columns = [c[0] for c in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
