"""Background jobs for instructor work that takes minutes (concept previews, game research).

A page starts a job, gets its id at once, and polls it until it's done or failed, so no request
stays open long enough for a browser to give up. Starting a job that's already running for the
same key joins it, so the same work never runs twice at once. Jobs live in memory.
"""

from __future__ import annotations

import copy
import threading
import time
import uuid
from typing import Any, Callable, Hashable


class JobFailed(Exception):
    """Raised by a job's work to fail it with a message and the problems behind it."""

    def __init__(self, message: str, issues: list[str] | None = None):
        super().__init__(message)
        self.message = message
        self.issues = issues or []


class JobBoard:
    """Jobs of one kind. Each job's result goes in its `field` ("preview", "research")."""

    def __init__(self, name: str, field: str, wait: float = 1.0, kept: int = 50):
        self.name = name  # for messages: "preview", "research"
        self.field = field
        self.wait = wait  # seconds start() waits for the job, so quick work answers in one request
        self.kept = kept  # finished jobs kept, oldest dropped first
        self._jobs: dict[str, dict[str, Any]] = {}
        self._working: dict[Hashable, str] = {}
        self._lock = threading.Lock()

    def start(self, key: Hashable, work: Callable[[], dict[str, Any]], wait: float | None = None, **info: Any) -> dict[str, Any]:
        """Start `work` in a background thread (or join the job already running for `key`), wait
        up to `wait` (default `self.wait`) seconds, and return the job. `info` is copied into the job."""
        with self._lock:
            job_id = self._working.get(key)
            if job_id is None:
                job_id = uuid.uuid4().hex[:12]
                self._jobs[job_id] = {**info, "id": job_id, "status": "working", "started": time.time(), "finished": None, self.field: None, "error": None}
                self._working[key] = job_id
                self._prune()
                threading.Thread(target=self._run, args=(job_id, key, work), daemon=True, name=f"{self.name}-{job_id}").start()
        deadline = time.time() + (self.wait if wait is None else wait)
        while time.time() < deadline and self.get(job_id)["status"] == "working":
            time.sleep(0.02)
        return self.get(job_id)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return copy.deepcopy(job) if job else None

    def _run(self, job_id: str, key: Hashable, work: Callable[[], dict[str, Any]]) -> None:
        try:
            outcome: dict[str, Any] = {"status": "done", self.field: work()}
        except JobFailed as err:
            outcome = {"status": "failed", "error": {"message": err.message, "issues": err.issues}}
        except Exception as err:  # noqa: BLE001 - reported to the page instead of lost in a thread
            outcome = {"status": "failed", "error": {"message": f"the {self.name} failed: {err}", "issues": []}}
        with self._lock:
            self._jobs[job_id].update(outcome, finished=time.time())
            self._working.pop(key, None)

    def _prune(self) -> None:
        while len(self._jobs) > self.kept:
            oldest = next((i for i, job in self._jobs.items() if job["status"] != "working"), None)
            if oldest is None:
                return
            del self._jobs[oldest]
