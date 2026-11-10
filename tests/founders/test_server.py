"""Founders HTTP API and SQLite event log."""

import pytest
from fastapi.testclient import TestClient

from games.founders import load_pack
from games.founders.llm_opponent import LLMOpponent
from games.builtins import DEFAULT_GAME_ID as GAME
from server.app import create_app

from test_llm_opponent import FakeClient  # tests/founders is on sys.path (pytest rootdir-relative import)


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(db_path=tmp_path / "founders.sqlite", llm_opponent=None))


@pytest.fixture
def llm_client(tmp_path):
    fake = FakeClient(*[[("apply_move", {"move_id": "pass"})]] * 10)
    opponent = LLMOpponent(load_pack(), fake)
    return TestClient(create_app(db_path=tmp_path / "founders.sqlite", llm_opponent=opponent))


def test_llm_mode_is_unavailable_without_an_llm(client):
    modes = {m["mode"]: m for m in client.get("/api/opponents", params={"game_data_id": GAME}).json()}
    assert modes["scripted"]["available"] and not modes["llm"]["available"] and modes["llm"]["reason"]
    assert client.post("/api/games", json={"game_data_id": GAME, "opponent": "llm"}).status_code == 400
    game = client.post("/api/games", json={"game_data_id": GAME, "seed": 1}).json()
    assert game["opponent"]["mode"] == "scripted"
    assert client.post(f"/api/games/{game['id']}/opponent", json={"mode": "llm"}).status_code == 400


def test_toggle_between_llm_and_scripted(llm_client):
    game = llm_client.post("/api/games", json={"game_data_id": GAME, "seed": 1, "opponent": "llm"}).json()
    assert game["opponent"]["mode"] == "llm"
    assert {m["mode"] for m in game["opponent_modes"] if m["available"]} == {"scripted", "llm"}
    after = llm_client.post(f"/api/games/{game['id']}/actions", json={"type": "pass"}).json()
    assert [e.get("source") for e in after["events"] if e["actor"] == "opponent" and e["kind"] == "pass"] == ["llm"]

    switched = llm_client.post(f"/api/games/{game['id']}/opponent", json={"mode": "scripted"}).json()
    assert switched["opponent"]["mode"] == "scripted"
    assert switched["events"][-1]["kind"] == "opponent_mode"
    after = llm_client.post(f"/api/games/{game['id']}/actions", json={"type": "pass"}).json()
    moves = [e for e in after["events"] if e["actor"] == "opponent" and e["kind"] in ("breed", "recruit", "pass")]
    assert after["round"] == 3 and moves[-1]["source"] == "scripted"
    assert llm_client.get("/api/grounding").json()["llm_explanations"] == 0


def test_new_game_and_pass(client):
    game = client.post("/api/games", json={"game_data_id": GAME, "seed": 1}).json()
    assert game["round"] == 1 and not game["over"]
    after = client.post(f"/api/games/{game['id']}/actions", json={"type": "pass"}).json()
    assert after["round"] == 2
    assert client.get(f"/api/games/{game['id']}").json()["round"] == 2


def test_illegal_action_is_400_and_does_not_advance(client):
    game = client.post("/api/games", json={"game_data_id": GAME, "seed": 1}).json()
    response = client.post(f"/api/games/{game['id']}/actions", json={"type": "fly"})
    assert response.status_code == 400 and "unknown action" in response.json()["detail"]
    assert client.get(f"/api/games/{game['id']}").json()["round"] == 1


def test_unknown_game_is_404(client):
    assert client.get("/api/games/nope").status_code == 404


def test_passage_endpoint_carries_attribution(client):
    game = client.post("/api/games", json={"game_data_id": GAME, "seed": 1}).json()
    passage = client.get(f"/api/games/{game['id']}/passages/fs-id1871522").json()
    assert "snapdragon" in passage["text"]
    assert "CC BY-NC-SA 4.0" in passage["attribution"]
    assert client.get(f"/api/games/{game['id']}/passages/fs-id0000000").status_code == 404


def test_there_is_no_default_game(client):
    assert client.post("/api/games", json={"seed": 1}).status_code == 422
    assert client.get("/api/opponents").status_code == 422
    assert client.get("/api/passages/fs-id1871522").status_code == 404  # the old default-pack route is gone
    assert client.get("/api/health").json() == {"ok": True}


def test_breed_is_logged_as_a_prediction(client):
    game = client.post("/api/games", json={"game_data_id": GAME, "seed": 1}).json()
    action = {
        "type": "breed",
        "parent1": "c1",
        "parent2": "c2",
        "hex": "1,0",
        "prediction": {"assumed": ["L/l", "L/l"], "phenotype_ratio": {"long tail": 3, "short tail": 1}},
        "reasoning": {"claim": "x" * 20, "evidence": "y" * 20, "reasoning": "z" * 20},
    }
    view = client.post(f"/api/games/{game['id']}/actions", json=action).json()
    assert any(e["kind"] == "explanation" for e in view["events"])
    rows = client.get(f"/api/games/{game['id']}/predictions").json()
    assert len(rows) == 1
    assert rows[0]["habitat"] == "tall-grass"
    assert rows[0]["correct"] == 0  # c1 is L/L, so 3:1 was wrong
    assert rows[0]["punnett_correct"] == 1
    assert rows[0]["inference_correct"] == 0
