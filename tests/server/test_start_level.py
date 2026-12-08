"""The instructor preview's level jump (server/app.py): POST /api/games with `start_level` plays the
game data's pack starting at that level, for a pack with `levels` (Heart Courier's §40.3 pack, and
Hex Settlers' §12.2 pack, whose levels share regions)."""

import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import seed_example_game
from games.builtins import open_library
from server.app import create_app, start_orders

REPO = Path(__file__).resolve().parents[2]
ENGINE = REPO / "games/generated/heart_courier"
HEX = REPO / "games/generated/hex_settlers"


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
    seed_example_game(library, "punnett_duel")  # a pack without levels
    return TestClient(create_app(db_path=tmp / "db.sqlite", library_root=tmp / "library", web_dist=tmp / "x", pipeline_llm=None))


def test_a_game_lists_its_packs_levels(client):
    view = client.post("/api/games", json={"game_data_id": "heart-courier", "preview": True}).json()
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
    duel = client.post("/api/games", json={"game_data_id": "punnett-duel-12-2"})
    assert duel.json()["pack_levels"] == []
    assert client.post("/api/games", json={"game_data_id": "punnett-duel-12-2", "start_level": "tier-1"}).status_code == 400


def test_start_orders_try_the_level_then_the_earlier_ones_it_follows():
    assert start_orders(list("abcd"), 2) == [list("cd"), list("cdab"), list("cbda"), list("cabd")]
    assert start_orders(list("ab"), 1) == [list("b"), list("ba"), list("ba")]


def install(library, engine_dir, manifest, pack_id, pack, concepts, extract, title):
    files = {p.relative_to(engine_dir).as_posix(): p.read_bytes() for p in engine_dir.rglob("*") if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}
    engine = library.put_engine(manifest, "draft", files=files)
    entry = library.put_pack(pack_id, pack, concepts, extract)
    library.pair(pack_id, title, (engine.id, engine.version), (entry.id, entry.version), ("default", None))


@pytest.fixture(scope="module")
def hex_client(tmp_path_factory):
    """Hex Settlers, with a copy of the codominance level right after it (as the pack editor's Duplicate makes)."""
    tmp = tmp_path_factory.mktemp("start-level-hex")
    library = open_library(tmp / "library", tmp / "db.sqlite")
    pack = load("games/generated/hex_settlers/example-pack.json")
    i = next(n for n, lv in enumerate(pack["levels"]) if lv["id"] == "both-alleles-show")
    pack["levels"].insert(i + 1, {**copy.deepcopy(pack["levels"][i]), "id": "both-alleles-show-copy"})
    concepts = load("packs/concepts/bio2e-12-2-hex-settlers.concepts.json")
    install(library, HEX, load("games/generated/hex_settlers/manifest.json"), "hex-settlers", pack, concepts, load("content/extracted/bio2e-12-2.json"), "Hex Settlers")
    return TestClient(create_app(db_path=tmp / "db.sqlite", library_root=tmp / "library", web_dist=tmp / "x", pipeline_llm=None))


@pytest.mark.parametrize(("level", "then"), [("carrier-crosses", "hidden-alleles"), ("both-alleles-show-copy", "both-alleles-show")])
def test_a_level_that_shares_a_region_with_earlier_ones_can_start(hex_client, level, then):
    response = hex_client.post("/api/games", json={"game_data_id": "hex-settlers", "start_level": level})
    assert response.status_code == 200, response.text
    view = response.json()
    assert view["start_level"] == level
    assert [lv["id"] for lv in view["state"]["levels"]][:2] == [level, then]
