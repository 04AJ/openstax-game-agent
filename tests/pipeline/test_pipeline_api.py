"""Instructor API over the pipeline, with a fake Anthropic client: preview, background runs, status, duplicate."""

import copy
import time

import pytest
from fastapi.testclient import TestClient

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
    assert preview["counts"] == {"concepts": 12, "computed": 9}
    by_id = {c["id"]: c for c in preview["concepts"]}
    assert by_id["monohybrid-cross"]["computed"] and not by_id["pedigree-analysis"]["computed"]
    assert preview["misconceptions"] and any("no adapter" in w for w in preview["warnings"])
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
    client, _ = make_client(tmp_path, GOLD_CONCEPTS, GOLD_PACK)
    run = wait(client, client.post("/api/instructor/runs", json=request(engine={"new": {"name": "X", "description": "Y"}})).json()["id"])
    assert run["status"] == "failed" and run["stage"] == "pack" and "step 9" in run["error"]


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


def test_runs_interrupted_by_a_restart_are_marked_failed(tmp_path):
    from games.builtins import open_library

    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    runner = Runner(library, StructuredLLM(FakeClient()), tmp_path / "runs", tmp_path / "db.sqlite")
    run_id = runner.create(request())  # queued, never executed
    restarted = Runner(library, StructuredLLM(FakeClient()), tmp_path / "runs", tmp_path / "db.sqlite")
    run = restarted.get(run_id)
    assert run["status"] == "failed" and "stopped" in run["error"]


@pytest.mark.parametrize("missing", ["section", "engine", "game_id", "title"])
def test_required_request_fields(tmp_path, missing):
    client, _ = make_client(tmp_path)
    body = {k: v for k, v in request().items() if k != missing}
    assert client.post("/api/instructor/runs", json=body).status_code == 422
