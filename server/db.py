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
DROP VIEW IF EXISTS predictions;  -- a view holds no data; recreated so older databases get its current columns
CREATE VIEW predictions AS
SELECT
    game_id,
    round,
    json_extract(data, '$.habitat') AS habitat,
    json_extract(data, '$.gene') AS gene,
    json_extract(data, '$.evaluation.correct') AS correct,
    json_extract(data, '$.evaluation.inference_correct') AS inference_correct,
    json_extract(data, '$.evaluation.punnett_correct') AS punnett_correct,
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
    json_extract(data, '$.source') AS source,
    json_extract(data, '$.passed') AS passed,
    json_array_length(json_extract(data, '$.attempts')) AS llm_attempts,
    json_extract(data, '$.attempts') AS attempts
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

    def predictions(self, game_id: str) -> list[dict[str, Any]]:
        with self._lock:
            cursor = self.conn.execute("SELECT * FROM predictions WHERE game_id = ? ORDER BY round", (game_id,))
            columns = [c[0] for c in cursor.description]
            rows = cursor.fetchall()
        return [dict(zip(columns, row)) for row in rows]

    def grounding(self, game_id: str | None = None) -> dict[str, Any]:
        """How LLM explanations fared against the Grounding post-check.

        An LLM explanation is accepted on the first try, accepted on the retry, or replaced
        by the template ("fallback"). The failure rate counts first tries that failed.
        """
        where, args = ("WHERE llm_attempts > 0 AND game_id = ?", (game_id,)) if game_id else ("WHERE llm_attempts > 0", ())
        with self._lock:
            rows = self.conn.execute(f"SELECT source, llm_attempts FROM grounding {where}", args).fetchall()
        first = sum(1 for source, n in rows if source == "llm" and n == 1)
        retry = sum(1 for source, n in rows if source == "llm" and n > 1)
        fallback = sum(1 for source, _ in rows if source == "fallback")
        total = len(rows)
        return {
            "llm_explanations": total,
            "accepted_first_try": first,
            "accepted_on_retry": retry,
            "fell_back_to_template": fallback,
            "first_try_failure_rate": (total - first) / total if total else None,
        }


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
