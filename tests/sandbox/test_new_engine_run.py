"""A new engine end to end with a fake Anthropic client: request -> generated, gated engine -> drafts ->
played through the server in the sandbox -> its UI served -> reused for another pack -> approved."""

import copy
import time

import pytest
from fastapi.testclient import TestClient

from core.pipeline import StructuredLLM
from core.sandbox.ui_build import ui_build_unavailable_reason
from server.app import create_app

from conftest import SCREEN_DESIGN, design_response  # tests/ is on sys.path (its conftest.py)
from test_engine_gen import document, fake_client  # tests/sandbox is on sys.path (rootdir-relative)
from test_sandbox import EXAMPLE, PACK

GOLD_CONCEPTS = __import__("json").loads((EXAMPLE.parents[2] / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))
UI_SOURCE = (EXAMPLE / "ui/Game.tsx").read_text(encoding="utf-8")


def new_engine_request(**extra):
    return {
        "schema_version": "0.1",
        "section": "12.2",
        "engine": {"new": {"name": "Cross Duel", "description": "Pick a cross from the table and predict how likely a phenotype is."}},
        "game_id": "cross-duel-12-2",
        "title": "Cross Duel: Traits",
        **extra,
    }


def wait(client, run_id, timeout=120.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = client.get(f"/api/instructor/runs/{run_id}").json()
        if run["status"] in ("succeeded", "failed"):
            return run
        time.sleep(0.1)
    raise AssertionError(f"run {run_id} did not finish")


@pytest.fixture
def server(tmp_path):
    steps = [GOLD_CONCEPTS, design_response("12.2"), SCREEN_DESIGN, document(ui_game_tsx=UI_SOURCE), copy.deepcopy(PACK)]
    fake = fake_client(*steps)
    app = create_app(db_path=tmp_path / "db.sqlite", llm_opponent=None, web_dist=tmp_path / "no-dist", pipeline_llm=StructuredLLM(fake))
    return TestClient(app), fake


def test_new_engine_from_request_to_play(server):
    client, _ = server
    run = wait(client, client.post("/api/instructor/runs", json=new_engine_request()).json()["id"])
    assert run["status"] == "succeeded", run["error"]
    stages = {s["name"]: s for s in run["report"]["stages"]}
    assert list(stages) == ["extract", "concepts", "design", "screen-design", "engine", "pack", "save"]
    assert stages["screen-design"]["detail"]["screen"] == SCREEN_DESIGN
    assert stages["design"]["detail"]["mechanic"] == "genotype"
    assert run["report"]["outputs"]["engine"] == {"id": "cross-duel", "version": 1}
    assert len(stages["engine"]["detail"]["simulated_games"]) == 4

    engine = client.get("/api/library/engines/cross-duel/v/1").json()
    assert engine["entry"]["status"] == "draft" and engine["content"]["name"] == "Cross Duel" and engine["content"]["builtin"] is False
    assert engine["entry"]["run"] == run["id"] and run["kind"] == "generate"  # the Library links the engine to this run
    assert client.get("/api/library/games/cross-duel-12-2/v/1").json()["entry"]["run"] == run["id"]
    game_data = client.get("/api/library/games/cross-duel-12-2/v/1").json()
    assert game_data["parts"]["engine"]["id"] == "cross-duel" and game_data["parts"]["pack"]["id"] == "cross-duel-12-2"

    # Play it through the server: the game runs in the sandbox.
    game = client.post("/api/games", json={"game_data_id": "cross-duel-12-2", "seed": 3, "preview": True}).json()
    assert game["engine_info"]["id"] == "cross-duel" and game["opponent"]["mode"] == "scripted"
    assert game["section"]["number"] == "12.2" and game["student_moves"]
    assert [s["title"] for s in game["how_to_play"][:2]] == ["Your goal", "Controls"]
    assert set(game["tips"]) == {"predict", "square", "pass", "rival", "wrong", "end"} and "+2" in game["tips"]["predict"]  # rules filled in
    llm = next(m for m in game["opponent_modes"] if m["mode"] == "llm")
    assert not llm["available"] and "scripted rival" in llm["reason"]
    after = client.post(f"/api/games/{game['id']}/actions", json=game["student_moves"][0]).json()
    assert after["round"] == 2 and any(e["kind"] == "explanation" for e in after["events"])
    explanation = next(e["data"] for e in after["events"] if e["kind"] == "explanation")
    passage = client.get(f"/api/games/{game['id']}/passages/{explanation['citations'][0]}").json()
    assert passage["section"]["number"] == "12.2" and passage["text"]
    illegal = client.post(f"/api/games/{game['id']}/actions", json={"type": "fly"})
    assert illegal.status_code == 400 and "unknown action type" in illegal.json()["detail"]
    assert client.post(f"/api/games/{game['id']}/opponent", json={"mode": "llm"}).status_code == 400

    # The engine's UI, if this machine can build one.
    if ui_build_unavailable_reason() is None:
        assert game["engine_info"]["ui"] == "/engines/cross-duel/v/1/index.html"
        page = client.get(game["engine_info"]["ui"])
        assert page.status_code == 200 and "./assets/" in page.text
        assert page.headers["access-control-allow-origin"] == "*" and "connect-src 'none'" in page.headers["content-security-policy"]
        asset = page.text.split('src="./')[1].split('"')[0]
        assert client.get(f"/engines/cross-duel/v/1/{asset}").status_code == 200
        assert client.get("/engines/cross-duel/v/1/../../manifest.json").status_code == 404
    assert client.get("/engines/nope/v/1/index.html").status_code == 404


def test_generated_engine_is_reused_for_another_pack(server):
    client, fake = server
    wait(client, client.post("/api/instructor/runs", json=new_engine_request()).json()["id"])
    second = {
        "schema_version": "0.1",
        "section": "12.2",
        "engine": {"existing": "cross-duel"},
        "game_id": "cross-duel-again",
        "title": "Cross Duel, again",
    }
    run = wait(client, client.post("/api/instructor/runs", json=second).json()["id"])
    assert run["status"] == "succeeded", run["error"]
    assert [s["name"] for s in run["report"]["stages"]] == ["extract", "concepts", "pack", "save"]
    assert run["report"]["outputs"]["pack"] == {"id": "cross-duel-again", "version": 1}
    assert "def validate_pack" in fake.requests[-1]["system"][1]["text"]  # the generated builder read the engine


def test_approving_a_generated_game(server):
    client, _ = server
    wait(client, client.post("/api/instructor/runs", json=new_engine_request()).json()["id"])
    blocked = client.post("/api/library/games/cross-duel-12-2/v/1/approve")
    assert blocked.status_code == 400 and any("engine cross-duel v1" in i for i in blocked.json()["detail"]["issues"])
    for path in ("engines/cross-duel/v/1", "packs/cross-duel-12-2/v/1", "games/cross-duel-12-2/v/1"):
        assert client.post(f"/api/library/{path}/approve").json()["status"] == "approved"
    assert "cross-duel-12-2" in [g["id"] for g in client.get("/api/library/games", params={"status": "approved"}).json()]


def test_settings_are_checked_by_the_generated_engine(server):
    client, _ = server
    wait(client, client.post("/api/instructor/runs", json=new_engine_request()).json()["id"])
    client.post("/api/library/settings", json={"schema_version": "0.1", "settings_id": "odd", "name": "Odd", "rules": {"habitats": 3}})
    client.post("/api/library/settings", json={"schema_version": "0.1", "settings_id": "short", "name": "Short", "rules": {"rounds": 2}})
    body = {"game_id": "duel-odd", "title": "Odd", "engine": {"id": "cross-duel"}, "pack": {"id": "cross-duel-12-2"}, "settings": {"id": "odd"}}
    refused = client.post("/api/library/games", json=body)
    assert refused.status_code == 400 and any("unknown rule 'habitats'" in i for i in refused.json()["detail"]["issues"])
    assert client.post("/api/library/games", json={**body, "game_id": "duel-short", "settings": {"id": "short"}}).status_code == 200
    game = client.post("/api/games", json={"game_data_id": "duel-short", "preview": True}).json()
    assert game["rounds"] == 2
    # The instructions show this game's own rules, and the reasoning step its settings ask for.
    assert "2 rounds" in game["how_to_play"][0]["body"] and not any("{" in s["body"] for s in game["how_to_play"])
    assert game["how_to_play"][-1]["title"] == "Explain your thinking"
