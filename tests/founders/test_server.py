"""Founders HTTP API and SQLite event log."""

import pytest
from fastapi.testclient import TestClient

from server.app import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(db_path=tmp_path / "founders.sqlite"))


def test_new_game_and_pass(client):
    game = client.post("/api/games", json={"seed": 1}).json()
    assert game["round"] == 1 and not game["over"]
    after = client.post(f"/api/games/{game['id']}/actions", json={"type": "pass"}).json()
    assert after["round"] == 2
    assert client.get(f"/api/games/{game['id']}").json()["round"] == 2


def test_illegal_action_is_400_and_does_not_advance(client):
    game = client.post("/api/games", json={"seed": 1}).json()
    response = client.post(f"/api/games/{game['id']}/actions", json={"type": "fly"})
    assert response.status_code == 400 and "unknown action" in response.json()["detail"]
    assert client.get(f"/api/games/{game['id']}").json()["round"] == 1


def test_unknown_game_is_404(client):
    assert client.get("/api/games/nope").status_code == 404


def test_passage_endpoint_carries_attribution(client):
    passage = client.get("/api/passages/fs-id1871522").json()
    assert "snapdragon" in passage["text"]
    assert "CC BY-NC-SA 4.0" in passage["attribution"]
    assert client.get("/api/passages/fs-id0000000").status_code == 404


def test_breed_is_logged_as_a_prediction(client):
    game = client.post("/api/games", json={"seed": 1}).json()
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
