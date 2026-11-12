"""The instructor preview's level jump (server/app.py): POST /api/games with `start_level` plays the
game data's pack starting at that level, for a pack with `levels` (Heart Courier's §40.3 pack)."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from games.builtins import DEFAULT_GAME_ID, open_library
from server.app import create_app

REPO = Path(__file__).resolve().parents[2]
ENGINE = REPO / "games/generated/heart_courier"


def load(path):
    return json.loads((REPO / path).read_text(encoding="utf-8"))


PACK = load("games/generated/heart_courier/example-pack.json")
LEVELS = [lv["id"] for lv in PACK["levels"]]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("start-level")
    library = open_library(tmp / "library", tmp / "db.sqlite")
    files = {p.relative_to(ENGINE).as_posix(): p.read_bytes() for p in ENGINE.rglob("*") if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}
    engine = library.put_engine(load("games/generated/heart_courier/manifest.json"), "draft", files=files)
    pack = library.put_pack("heart-courier", PACK, load("packs/concepts/bio2e-40-3.concepts.json"), load("content/extracted/bio2e-40-3.json"))
    library.pair("heart-courier", "Heart Courier", (engine.id, engine.version), (pack.id, pack.version), ("default", None))
    return TestClient(create_app(db_path=tmp / "db.sqlite", llm_opponent=None, web_dist=tmp / "x", pipeline_llm=None))


def test_a_game_lists_its_packs_levels(client):
    view = client.post("/api/games", json={"game_data_id": "heart-courier"}).json()
    assert [lv["id"] for lv in view["pack_levels"]] == LEVELS and view["pack_levels"][0]["title"] == PACK["levels"][0]["title"]
    assert view["start_level"] is None


def test_a_game_can_start_at_any_level(client):
    response = client.post("/api/games", json={"game_data_id": "heart-courier", "start_level": "valve-gates"})
    assert response.status_code == 200, response.text
    view = response.json()
    assert view["start_level"] == "valve-gates"
    assert view["state"]["levels"][0]["id"] == "valve-gates" and view["state"]["level"] == 0
    assert [lv["id"] for lv in view["pack_levels"]] == LEVELS  # the dropdown still offers every level
    assert any(e["kind"] == "start_level" and e["data"]["level"] == "valve-gates" for e in view["events"])

    # The game plays: a legal move is accepted.
    move = view["student_moves"][0]
    assert client.post(f"/api/games/{view['id']}/actions", json=move).status_code == 200

    # The first level is the pack itself; the same level again reuses its cached pack.
    first = client.post("/api/games", json={"game_data_id": "heart-courier", "start_level": LEVELS[0]}).json()
    assert first["state"]["levels"][0]["id"] == LEVELS[0] and len(first["state"]["levels"]) == len(LEVELS)
    again = client.post("/api/games", json={"game_data_id": "heart-courier", "start_level": "valve-gates"}).json()
    assert again["state"]["levels"][0]["id"] == "valve-gates"


def test_an_unknown_level_or_a_pack_without_levels_is_refused(client):
    assert client.post("/api/games", json={"game_data_id": "heart-courier", "start_level": "nope"}).status_code == 400
    founders = client.post("/api/games", json={"game_data_id": DEFAULT_GAME_ID})
    assert founders.json()["pack_levels"] == []
    assert client.post("/api/games", json={"game_data_id": DEFAULT_GAME_ID, "start_level": "tier-1"}).status_code == 400
