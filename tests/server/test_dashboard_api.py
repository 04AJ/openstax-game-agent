"""The instructor dashboard API and the demo class seeder, on Punnett Duel's example game (no Claude)."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from conftest import seed_example_game
from core.analytics.asked import try_move
from core.analytics.attempts import graded_correct
from games.builtins import open_library
from server.app import create_app
from server.demo_class import REAL_DBS, _moves, seed_class

GAME_ID = "punnett-duel-12-2"


def make_app(tmp_path):
    return create_app(db_path=tmp_path / "x.sqlite", library_root=tmp_path / "library", pipeline_llm=None, web_dist=tmp_path / "no-dist")


@pytest.fixture
def library(tmp_path):
    library = open_library(tmp_path / "library", tmp_path / "x.sqlite")
    seed_example_game(library, "punnett_duel")
    return library


def answer(app, game_id, right):
    """An answer that is right (or wrong), found by trying the moves on a copy."""
    game = app.state.games[game_id]
    for move in _moves(game):
        events = try_move(game, move) or []
        if any(e["actor"] == "student" and graded_correct(e["data"]) is right for e in events):
            return move
    raise AssertionError(f"no {'right' if right else 'wrong'} answer to give")


def test_a_played_game_shows_up_per_chapter_and_topic(library, tmp_path):
    app = make_app(tmp_path)
    client = TestClient(app)
    assert client.get("/api/instructor/dashboard/chapters").json()["chapters"] == []
    game_id = client.post("/api/games", json={"game_data_id": GAME_ID, "seed": 1}).json()["id"]
    try:
        for right in (False, True):
            assert client.post(f"/api/games/{game_id}/actions", json=answer(app, game_id, right)).status_code == 200
    finally:
        app.state.games[game_id].close()

    listed = client.get("/api/instructor/dashboard/chapters").json()
    assert [(c["number"], c["games"], c["answers"], c["sections"]) for c in listed["chapters"]] == [(12, 1, 2, ["12.2"])]
    s = client.get("/api/instructor/dashboard", params={"chapter": 12}).json()
    assert s["overview"]["answers"] == 2 and s["overview"]["accuracy"] == 0.5 and s["overview"]["mapped"] == 1.0
    assert sum(t["answers"] for t in s["topics"]) == 2
    assert all(t["passage"] and t["passage"]["text"] for t in s["topics"])
    [wrong] = [w for t in s["topics"] for w in t["wrong_answers"]]  # Punnett Duel logs what it asked and the right answer
    assert wrong["asked"] and "what is the chance an offspring is" in wrong["question"] and wrong["expected"]
    assert s["latest"] == listed["latest"] > 0


def test_previews_are_hidden_unless_asked_for(library, tmp_path):
    parts = library.resolve_game(GAME_ID)
    library.pair("draft-duel", "Draft duel", *((parts[k].id, parts[k].version) for k in ("engine", "pack", "settings")), "draft")
    app = make_app(tmp_path)
    client = TestClient(app)
    game_id = client.post("/api/games", json={"game_data_id": "draft-duel", "seed": 2, "preview": True}).json()["id"]
    try:
        client.post(f"/api/games/{game_id}/actions", json=answer(app, game_id, True))
    finally:
        app.state.games[game_id].close()

    hidden = client.get("/api/instructor/dashboard/chapters").json()
    assert hidden["chapters"] == [] and hidden["previews_hidden"] == 1
    shown = client.get("/api/instructor/dashboard/chapters", params={"include_previews": True}).json()
    assert [(c["number"], c["answers"]) for c in shown["chapters"]] == [(12, 1)]
    s = client.get("/api/instructor/dashboard", params={"chapter": 12, "include_previews": True}).json()
    assert s["overview"]["answers"] == 1 and s["previews_hidden"] == 0


def test_the_seeder_plays_a_class_into_its_own_database(library, tmp_path):
    db = tmp_path / "demo.sqlite"
    report = seed_class(db, tmp_path / "library", plays=2, weeks=2, seed=4, game_ids=[GAME_ID])
    assert report[0].startswith("2 games over 2 weeks") and GAME_ID in report[1]
    conn = sqlite3.connect(db)
    created = [c for (c,) in conn.execute("SELECT created FROM games")]
    assert len(created) == 2 and len(set(created)) == 2  # spread over the weeks
    assert conn.execute("SELECT COUNT(*) FROM events WHERE actor = 'student' AND kind IN ('predict', 'square')").fetchone()[0] > 0


def test_the_seeder_never_writes_to_the_real_database():
    with pytest.raises(ValueError, match="real database"):
        seed_class(REAL_DBS[0])
