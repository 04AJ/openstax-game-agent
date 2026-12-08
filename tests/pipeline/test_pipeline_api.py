"""Instructor API over the pipeline, with a fake Anthropic client: preview jobs, background runs, status, duplicate."""

import copy
import threading
import time

import pytest
from fastapi.testclient import TestClient

from core import calculators
from core.pipeline import Runner, StructuredLLM
from server import instructor
from server.app import create_app

from games.builtins import open_library
from conftest import seed_example_game  # tests/ is on sys.path (its conftest.py)
from test_pipeline import DUEL_PACK, GOLD_CONCEPTS, FakeClient, request  # tests/pipeline is on sys.path (rootdir-relative)


class SlowClient(FakeClient):
    """A FakeClient whose answers wait until the test releases them, like a mapping that takes minutes."""

    def __init__(self, *steps):
        super().__init__(*steps)
        self.release = threading.Event()

    def stream(self, **kwargs):
        assert self.release.wait(20), "the test never released the fake Claude"
        return super().stream(**kwargs)


def make_client(tmp_path, *steps, fake=None):
    """The app with a fake Claude, its library holding Punnett Duel (the engine `request()` builds for)."""
    fake = fake or FakeClient(*steps)
    seed_example_game(open_library(tmp_path / "library", tmp_path / "db.sqlite"))
    app = create_app(db_path=tmp_path / "db.sqlite", library_root=tmp_path / "library", web_dist=tmp_path / "no-dist", pipeline_llm=StructuredLLM(fake))
    return TestClient(app), fake


def preview(client, section, timeout=20.0):
    """Start a concept preview and poll it, as the Generate page does, until it's done or failed."""
    job = client.post("/api/instructor/preview-concepts", json={"section": section}).json()
    deadline = time.monotonic() + timeout
    while job["status"] == "working":
        assert time.monotonic() < deadline, f"preview of {section} still working after {timeout}s"
        time.sleep(0.02)
        job = client.get(f"/api/instructor/preview-concepts/{job['id']}").json()
    return job


def wait(client, run_id, timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = client.get(f"/api/instructor/runs/{run_id}").json()
        if run["status"] in ("succeeded", "failed"):
            return run
        time.sleep(0.05)
    raise AssertionError(f"run {run_id} still {run['status']} after {timeout}s")


# --------------------------------------------------------------------------- status


def test_pipeline_unavailable_without_an_llm(tmp_path):
    client = TestClient(create_app(db_path=tmp_path / "db.sqlite", web_dist=tmp_path / "x", pipeline_llm=None))
    status = client.get("/api/instructor/status").json()
    assert status["pipeline"] is False and status["reason"]
    responses = [
        client.post("/api/instructor/runs", json=request()),
        client.post("/api/instructor/preview-concepts", json={"section": "12.2"}),
        client.get("/api/instructor/preview-concepts/abc"),
    ]
    for response in responses:
        assert response.status_code == 503 and response.json()["detail"]["message"] == status["reason"]
    # Run pages need no Claude: they are where library versions are reviewed and approved.
    listed = client.get("/api/instructor/runs").json()
    assert [r["kind"] for r in listed] == ["built-in"] and client.get(f"/api/instructor/runs/{listed[0]['id']}").status_code == 200


def test_status_reports_the_model(tmp_path):
    client, _ = make_client(tmp_path)
    assert client.get("/api/instructor/status").json() == {"pipeline": True, "reason": None, "model": "claude-opus-5-5"}


# --------------------------------------------------------------------------- preview


def test_preview_summarizes_the_concept_map_and_caches_it(tmp_path):
    client, fake = make_client(tmp_path, GOLD_CONCEPTS)
    job = preview(client, "12.2")
    assert job["status"] == "done" and job["section"] == "12.2" and job["error"] is None
    preview_ = job["preview"]
    assert preview_["section"] == {"number": "12.2", "title": "Characteristics and Traits"}
    assert preview_["counts"] == {"concepts": 12, "computed": 9, "facts": 40, "teachable": 12}
    by_id = {c["id"]: c for c in preview_["concepts"]}
    assert by_id["monohybrid-cross"]["computed"] and not by_id["pedigree-analysis"]["computed"]
    assert by_id["monohybrid-cross"]["calculator"] == calculators.labels()["monohybrid_cross"] and by_id["pedigree-analysis"]["calculator"] is None
    assert "misconceptions" not in preview_
    # The only warning is the every-fact list: cited paragraphs no hand-written fact quotes yet.
    assert [w.split(":")[0] for w in preview_["warnings"]] == ["WARNING facts"]
    # Mapped once: asking again answers done in the request itself, from the runner's cache.
    again = client.post("/api/instructor/preview-concepts", json={"section": "12.2"}).json()
    assert again["status"] == "done" and again["preview"] == preview_ and again["id"] != job["id"]
    assert len(fake.requests) == 1


def test_a_slow_preview_is_a_background_job_the_page_polls(tmp_path, monkeypatch):
    monkeypatch.setattr(instructor, "PREVIEW_WAIT", 0.05)
    fake = SlowClient(GOLD_CONCEPTS)
    client, _ = make_client(tmp_path, fake=fake)
    started = time.monotonic()
    job = client.post("/api/instructor/preview-concepts", json={"section": "12.2"}).json()
    assert time.monotonic() - started < 5, "the request must not wait for the mapping"
    assert job["status"] == "working" and job["preview"] is None and job["finished"] is None
    # Previewing again while it maps joins the same job instead of mapping twice.
    assert client.post("/api/instructor/preview-concepts", json={"section": " 12.2 "}).json()["id"] == job["id"]
    assert client.get(f"/api/instructor/preview-concepts/{job['id']}").json()["status"] == "working"
    fake.release.set()
    deadline = time.monotonic() + 20
    while (done := client.get(f"/api/instructor/preview-concepts/{job['id']}").json())["status"] == "working":
        assert time.monotonic() < deadline
        time.sleep(0.02)
    assert done["status"] == "done" and done["preview"]["counts"]["concepts"] == 12
    assert done["finished"] >= done["started"] and len(fake.requests) == 1


def test_preview_errors(tmp_path):
    bad = copy.deepcopy(GOLD_CONCEPTS)
    bad["concepts"][0]["passages"] = ["fs-made-up"]
    client, fake = make_client(tmp_path, bad, bad, bad, GOLD_CONCEPTS)
    job = preview(client, "12.2")
    assert job["status"] == "failed" and job["preview"] is None
    assert job["error"]["message"] and any("fs-made-up" in i for i in job["error"]["issues"])
    # A failed preview isn't cached: previewing again maps the section again.
    assert preview(client, "12.2")["status"] == "done" and len(fake.requests) == 4
    response = client.post("/api/instructor/preview-concepts", json={"section": "twelve"})
    assert response.status_code == 400 and "12.2" in response.json()["detail"]["message"]
    missing = client.get("/api/instructor/preview-concepts/nope")
    assert missing.status_code == 404 and "restarts" in missing.json()["detail"]["message"]


def test_a_preview_of_a_section_that_cannot_be_extracted_fails_the_job(tmp_path, monkeypatch):
    from core.pipeline import ExtractStageError

    def no_section(self, section, ref=None):
        raise ExtractStageError(f"Biology 2e has no section {section}")

    monkeypatch.setattr(Runner, "concept_map", no_section)
    client, fake = make_client(tmp_path)
    job = preview(client, "99.9")
    assert job["status"] == "failed" and job["error"] == {"message": "Biology 2e has no section 99.9", "issues": []}
    assert fake.requests == []


# --------------------------------------------------------------------------- runs


def test_run_executes_in_the_background_and_saves_drafts(tmp_path):
    client, _ = make_client(tmp_path, GOLD_CONCEPTS, DUEL_PACK)
    queued = client.post("/api/instructor/runs", json=request()).json()
    assert queued["status"] in ("queued", "running", "succeeded")
    run = wait(client, queued["id"])
    assert run["status"] == "succeeded" and run["report"]["outputs"]["game"] == {"id": "demo", "version": 1}
    drafts = client.get("/api/library/games", params={"status": "draft"}).json()
    assert [g["id"] for g in drafts] == ["demo"]
    game = client.post("/api/games", json={"game_data_id": "demo", "seed": 1, "preview": True}).json()  # the draft is playable as a preview
    assert game["game_data"]["status"] == "draft" and game["section"]["number"] == "12.2"
    assert [r["id"] for r in client.get("/api/instructor/runs", params={"kind": "generate"}).json()] == [run["id"]]


def test_failed_run_is_reported(tmp_path):
    bad = copy.deepcopy(GOLD_CONCEPTS)
    bad["concepts"][0]["passages"] = ["fs-made-up"]
    client, _ = make_client(tmp_path, bad, bad, bad)
    run = wait(client, client.post("/api/instructor/runs", json=request()).json()["id"])
    assert run["status"] == "failed" and run["stage"] == "concepts" and "no valid document" in run["error"]


def test_invalid_request_is_422_with_issues(tmp_path):
    client, _ = make_client(tmp_path)
    response = client.post("/api/instructor/runs", json={"section": "12.2"})
    assert response.status_code == 422 and response.json()["detail"]["issues"]
    assert client.get("/api/instructor/runs", params={"kind": "generate"}).json() == []


def test_unknown_run_is_404(tmp_path):
    client, _ = make_client(tmp_path)
    assert client.get("/api/instructor/runs/nope").status_code == 404
    assert client.post("/api/instructor/runs/nope/duplicate").status_code == 404


def test_duplicate_picks_a_free_game_id(tmp_path):
    client, _ = make_client(tmp_path, GOLD_CONCEPTS, DUEL_PACK, DUEL_PACK)
    first = wait(client, client.post("/api/instructor/runs", json=request()).json()["id"])
    copy_ = client.post(f"/api/instructor/runs/{first['id']}/duplicate").json()
    assert copy_["from_run"] == first["id"]
    assert copy_["request"]["game_id"] == "demo-2" and copy_["request"]["title"] == "Demo (2)"
    assert copy_["request"]["section"] == "12.2" and copy_["request"]["engine"] == {"existing": "punnett-duel"}
    second = wait(client, client.post("/api/instructor/runs", json=copy_["request"]).json()["id"])
    assert second["status"] == "succeeded"
    assert client.post(f"/api/instructor/runs/{first['id']}/duplicate").json()["request"]["game_id"] == "demo-3"


# --------------------------------------------------------------------------- runner lifecycle


def test_only_runs_whose_process_stopped_are_marked_failed(tmp_path):
    """A server starting while a script is mid-run must leave that run alone (found by the first live run)."""
    import subprocess
    import sys

    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    runner = Runner(library, StructuredLLM(FakeClient()), tmp_path / "runs", tmp_path / "db.sqlite")
    finished = subprocess.run([sys.executable, "-c", "pass"])  # an exited process: its pid is no longer running
    alive = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        stopped_id, live_id, legacy_id = runner.create(request()), runner.create(request()), runner.create(request())
        with runner.runs.conn:
            runner.runs.conn.execute("UPDATE runs SET status = 'running', owner = ? WHERE id = ?", (999_999_999, stopped_id))
            runner.runs.conn.execute("UPDATE runs SET status = 'running', owner = ? WHERE id = ?", (alive.pid, live_id))
            runner.runs.conn.execute("UPDATE runs SET owner = NULL WHERE id = ?", (legacy_id,))  # a row from before owners
        assert finished.returncode == 0
        restarted = Runner(library, StructuredLLM(FakeClient()), tmp_path / "runs", tmp_path / "db.sqlite")
        assert restarted.get(stopped_id)["status"] == "failed" and "stopped" in restarted.get(stopped_id)["error"]
        assert restarted.get(legacy_id)["status"] == "failed"
        assert restarted.get(live_id)["status"] == "running" and restarted.get(live_id)["error"] is None
    finally:
        alive.kill()
        alive.wait()
    again = Runner(library, StructuredLLM(FakeClient()), tmp_path / "runs", tmp_path / "db.sqlite")
    assert again.get(live_id)["status"] == "failed"  # its owner has now stopped


def test_success_clears_an_earlier_error(tmp_path):
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    seed_example_game(library)
    runner = Runner(library, StructuredLLM(FakeClient(GOLD_CONCEPTS, DUEL_PACK)), tmp_path / "runs", tmp_path / "db.sqlite")
    run_id = runner.create(request())
    with runner.runs.conn:
        runner.runs.conn.execute("UPDATE runs SET error = 'stale' WHERE id = ?", (run_id,))
    runner.execute(run_id)
    assert runner.get(run_id)["status"] == "succeeded" and runner.get(run_id)["error"] is None


@pytest.mark.parametrize("missing", ["section", "engine", "game_id", "title"])
def test_required_request_fields(tmp_path, missing):
    client, _ = make_client(tmp_path)
    body = {k: v for k, v in request().items() if k != missing}
    assert client.post("/api/instructor/runs", json=body).status_code == 422
