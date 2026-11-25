"""Instructor dashboard API: how the class does per chapter, from the event log (core/analytics).

    GET /api/instructor/dashboard/chapters      chapters with graded answers (?include_previews=true counts previews)
    GET /api/instructor/dashboard?chapter=12    one chapter: overview, most-missed topics, learning curves, sections

Both are anonymous and class-level, and leave instructor previews out unless include_previews is set.
Each answer carries `latest` (the newest event's id), so a page that polls can tell when nothing changed.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

from fastapi import APIRouter

from core.analytics.attempts import library_packs
from core.analytics.dashboard import chapters, summary
from core.library import Library

from .db import EventLog


def dashboard_router(log: EventLog, library: Library) -> APIRouter:
    router = APIRouter(prefix="/api/instructor/dashboard", tags=["dashboard"])
    packs = library_packs(library)  # pack versions never change, so they are loaded once

    @contextmanager
    def reader() -> Iterator[sqlite3.Connection]:
        """Its own connection, so a page polling the dashboard never shares the game log's writer."""
        if str(log.path) == ":memory:":
            yield log.conn
            return
        conn = sqlite3.connect(f"file:{log.path.resolve().as_posix()}?mode=ro", uri=True)
        try:
            yield conn
        finally:
            conn.close()

    @router.get("/chapters")
    def list_chapters(include_previews: bool = False) -> dict[str, Any]:
        with reader() as conn:
            return chapters(conn, packs, include_previews)

    @router.get("")
    def chapter_summary(chapter: int, include_previews: bool = False) -> dict[str, Any]:
        with reader() as conn:
            return summary(conn, packs, chapter, include_previews)

    return router
