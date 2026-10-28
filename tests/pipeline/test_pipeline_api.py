"""Instructor API over the pipeline, with a fake Anthropic client: preview, background runs, status, duplicate."""

import copy
import time

import pytest
from fastapi.testclient import TestClient

from core import calculators
from core.pipeline import Runner, StructuredLLM
from server.app import create_app

from test_pipeline import GOLD_CONCEPTS, GOLD_PACK, FakeClient, request  # tests/pipeline is on sys.path (rootdir-relative)


def make_client(tmp_path, *steps):
    fake = FakeClient(*steps)
    app = create_app(db_path=tmp_path / "db.sqlite", llm_opponent=None, web_dist=tmp_path / "no-dist", pipeline_llm=StructuredLLM(fake))
    return TestClient(app), fake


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
    client = TestClient(create_app(db_path=tmp_path / "db.sqlite", llm_opponent=None, web_dist=tmp_path / "x", pipeline_llm=None))
    status = client.get("/api/instructor/status").json()
    assert status["pipeline"] is False and status["reason"]
    responses = [
        client.post("/api/instructor/runs", json=request()),
        client.get("/api/instructor/runs"),
        client.post("/api/instructor/preview-concepts", json={"section": "12.2"}),
    ]
    for response in responses:
        assert response.status_code == 503 and response.json()["detail"]["message"] == status["reason"]


def test_status_reports_the_model(tmp_path):
    client, _ = make_client(tmp_path)
    assert client.get("/api/instructor/status").json() == {"pipeline": True, "reason": None, "model": "claude-opus-5-5"}


# --------------------------------------------------------------------------- preview


def test_preview_summarizes_the_concept_map_and_caches_it(tmp_path):
    client, fake = make_client(tmp_path, GOLD_CONCEPTS)
    preview = client.post("/api/instructor/preview-concepts", json={"section": "12.2"}).json()
    assert preview["section"] == {"number": "12.2", "title": "Characteristics and Traits"}
    assert preview["counts"] == {"concepts": 12, "computed": 9, "facts": 40, "teachable": 12}
    by_id = {c["id"]: c for c in preview["concepts"]}
    assert by_id["monohybrid-cross"]["computed"] and not by_id["pedigree-analysis"]["computed"]
    assert by_id["monohybrid-cross"]["calculator"] == calculators.labels()["monohybrid_cross"] and by_id["pedigree-analysis"]["calculator"] is None
    assert preview["misconceptions"] and preview["warnings"] == []
    again = client.post("/api/instructor/preview-concepts", json={"section": "12.2"}).json()
    assert again == preview and len(fake.requests) == 1


def test_preview_errors(tmp_path):
    bad = copy.deepcopy(GOLD_CONCEPTS)
    bad["concepts"][0]["passages"] = ["fs-made-up"]
    client, _ = make_client(tmp_path, bad, bad, bad)
    response = client.post("/api/instructor/preview-concepts", json={"section": "12.2"})
    assert response.status_code == 502 and any("fs-made-up" in i for i in response.json()["detail"]["issues"])
    assert client.post("/api/instructor/preview-concepts", json={"section": "twelve"}).status_code == 400


# --------------------------------------------------------------------------- runs


def test_run_executes_in_the_background_and_saves_drafts(tmp_path):
    client, _ = make_client(tmp_path, GOLD_CONCEPTS, GOLD_PACK)
    queued = client.post("/api/instructor/runs", json=request()).json()
    assert queued["status"] in ("queued", "running", "succeeded")
    run = wait(client, queued["id"])
    assert run["status"] == "succeeded" and run["report"]["outputs"]["game"] == {"id": "demo", "version": 1}
    drafts = client.get("/api/library/games", params={"status": "draft"}).json()
    assert [g["id"] for g in drafts] == ["demo"]
    game = client.post("/api/games", json={"game_data_id": "demo", "seed": 1}).json()  # the draft is playable as a preview
    assert game["game_data"]["status"] == "draft" and game["section"]["number"] == "12.2"
    assert [r["id"] for r in client.get("/api/instructor/runs").json()] == [run["id"]]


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
    assert client.get("/api/instructor/runs").json() == []


def test_unknown_run_is_404(tmp_path):
    client, _ = make_client(tmp_path)
    assert client.get("/api/instructor/runs/nope").status_code == 404
    assert client.post("/api/instructor/runs/nope/duplicate").status_code == 404


def test_duplicate_picks_a_free_game_id(tmp_path):
    client, _ = make_client(tmp_path, GOLD_CONCEPTS, GOLD_PACK, GOLD_PACK)
    first = wait(client, client.post("/api/instructor/runs", json=request()).json()["id"])
    copy_ = client.post(f"/api/instructor/runs/{first['id']}/duplicate").json()
    assert copy_["from_run"] == first["id"]
    assert copy_["request"]["game_id"] == "demo-2" and copy_["request"]["title"] == "Demo (2)"
    assert copy_["request"]["section"] == "12.2" and copy_["request"]["engine"] == {"existing": "founders"}
    second = wait(client, client.post("/api/instructor/runs", json=copy_["request"]).json()["id"])
    assert second["status"] == "succeeded"
    assert client.post(f"/api/instructor/runs/{first['id']}/duplicate").json()["request"]["game_id"] == "demo-3"


# --------------------------------------------------------------------------- runner lifecycle


def test_only_runs_whose_process_stopped_are_marked_failed(tmp_path):
    """A server starting while a script is mid-run must leave that run alone (found by the first live run)."""
    import subprocess
    import sys

    from games.builtins import open_library

    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    runner = Runner(library, StructuredLLM(FakeClient()), tmp_path / "runs", tmp_path / "db.sqlite")
    finished = subprocess.run([sys.executable, "-c", "pass"])  # an exited process: its pid is no longer running
    alive = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        stopped_id, live_id, legacy_id = runner.create(request()), runner.create(request()), runner.create(request())
        with runner.conn:
            runner.conn.execute("UPDATE runs SET status = 'running', owner = ? WHERE id = ?", (999_999_999, stopped_id))
            runner.conn.execute("UPDATE runs SET status = 'running', owner = ? WHERE id = ?", (alive.pid, live_id))
            runner.conn.execute("UPDATE runs SET owner = NULL WHERE id = ?", (legacy_id,))  # a row from before owners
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
    from games.builtins import open_library

    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    runner = Runner(library, StructuredLLM(FakeClient(GOLD_CONCEPTS, GOLD_PACK)), tmp_path / "runs", tmp_path / "db.sqlite")
    run_id = runner.create(request())
    with runner.conn:
        runner.conn.execute("UPDATE runs SET error = 'stale' WHERE id = ?", (run_id,))
    runner.execute(run_id)
    assert runner.get(run_id)["status"] == "succeeded" and runner.get(run_id)["error"] is None


@pytest.mark.parametrize("missing", ["section", "engine", "game_id", "title"])
def test_required_request_fields(tmp_path, missing):
    client, _ = make_client(tmp_path)
    body = {k: v for k, v in request().items() if k != missing}
    assert client.post("/api/instructor/runs", json=body).status_code == 422
