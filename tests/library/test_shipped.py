"""Shipped games (games/shipped/, games/builtins.py seed_shipped): every clone's library starts with
them approved and playable, seeding twice writes nothing, a library's own versions are left alone,
and `python -m games.ship` writes back exactly what is shipped."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from games.builtins import SHIPPED_DIR, is_built_in, open_library
from games.ship import ship
from server.app import create_app

REPO = Path(__file__).resolve().parents[2]
SHIPPED = sorted(p.name for p in SHIPPED_DIR.iterdir() if (p / "game.json").is_file())
KINDS = ("engines", "packs", "settings", "games")


@pytest.fixture(autouse=True)
def _real_shipped_games(monkeypatch):
    monkeypatch.setenv("GAME_AGENT_SHIPPED", str(SHIPPED_DIR))
    monkeypatch.setenv("OPENSTAX_ADAPTERS_DIR", str(REPO / "packs/adapters/bio2e"))  # Helixle's approved generated adapters (read only)


def versions(library):
    return {(k, e.id, v.version, v.status) for k in KINDS for e in library.list(k) for v in library.versions(k, e.id)}


def test_games_are_shipped():
    assert SHIPPED, "games/shipped/ has no games"
    for game_id in SHIPPED:
        spec = json.loads((SHIPPED_DIR / game_id / "game.json").read_text(encoding="utf-8"))
        assert spec["game_id"] == game_id
        assert (SHIPPED_DIR / game_id / "engine/manifest.json").is_file()
        assert {p.name for p in (SHIPPED_DIR / game_id / "pack").iterdir()} >= {"pack.json", "concepts.json", "extract.json"}


def test_a_new_library_has_every_shipped_game_approved_and_seeding_again_writes_nothing(tmp_path):
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    games = {e.id: e for e in library.list("games", status="approved")}
    assert set(SHIPPED) <= set(games)
    for game_id in SHIPPED:
        parts = library.resolve_game(game_id)
        assert all(p.status == "approved" for p in parts.values())
        assert all(is_built_in(p) for k, p in parts.items() if k != "settings")
    first = versions(library)
    again = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    assert versions(again) == first


def test_students_can_play_every_shipped_game(tmp_path):
    client = TestClient(create_app(db_path=tmp_path / "db.sqlite", llm_opponent=None, web_dist=tmp_path / "x", pipeline_llm=None))
    listed = {e["id"]: e for e in client.get("/api/library/games", params={"status": "approved"}).json()}
    assert set(SHIPPED) <= set(listed)
    kinds = {client.get(f"/api/instructor/runs/{listed[g]['run']}").json()["kind"] for g in SHIPPED}
    assert kinds == {"built-in"}  # on the Runs page as Built in, not Imported
    for game_id in SHIPPED:
        response = client.post("/api/games", json={"game_data_id": game_id, "seed": 1})
        assert response.status_code == 200, (game_id, response.text)
        view = response.json()
        assert view["game_data"]["status"] == "approved" and view["student_moves"], game_id


def test_a_librarys_own_newer_versions_are_left_alone(tmp_path):
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    game_id = SHIPPED[0]
    parts = library.resolve_game(game_id)
    newer = library.pair(game_id, "Renamed by an instructor", *((parts[k].id, parts[k].version) for k in ("engine", "pack", "settings")), "approved")
    again = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    assert [v.version for v in again.versions("games", game_id)] == [1, newer.version]
    assert again.get("games", game_id).name == "Renamed by an instructor"


def test_ship_writes_back_what_is_shipped(tmp_path):
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    for game_id in SHIPPED:
        out = ship(library, game_id, tmp_path / "out")
        expected = {p.relative_to(SHIPPED_DIR / game_id).as_posix(): p.read_bytes() for p in (SHIPPED_DIR / game_id).rglob("*") if p.is_file()}
        written = {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}
        assert written.keys() == expected.keys(), game_id
        for rel in expected:
            if rel.endswith(".json"):
                assert json.loads(written[rel]) == json.loads(expected[rel]), (game_id, rel)
            else:
                assert written[rel] == expected[rel], (game_id, rel)


def test_drafts_never_ship(tmp_path):
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    game_id = SHIPPED[0]
    parts = library.resolve_game(game_id)
    library.pair("draft-only", "Draft only", *((parts[k].id, parts[k].version) for k in ("engine", "pack", "settings")))
    with pytest.raises(ValueError, match="no approved version"):
        ship(library, "draft-only", tmp_path / "out")
    with pytest.raises(ValueError, match="built in"):
        ship(library, "founders-bio2e-12-2", tmp_path / "out")
