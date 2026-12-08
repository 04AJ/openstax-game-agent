"""Server on the library: games from game data, the library API, per-game passages, and the SPA fallback.
The library holds the default settings and Punnett Duel's example game (a sandboxed engine)."""

import pytest
from fastapi.testclient import TestClient

from conftest import seed_example_game
from games.builtins import open_library
from server.app import create_app

GAME_ID = "punnett-duel-12-2"
PACK_ID = "punnett-duel-bio2e-12-2"


def make_client(tmp_path, web_dist=None):
    return TestClient(create_app(db_path=tmp_path / "game-agent.sqlite", library_root=tmp_path / "library", web_dist=web_dist or tmp_path / "no-dist"))


@pytest.fixture
def client(tmp_path):
    seed_example_game(open_library(tmp_path / "library", tmp_path / "game-agent.sqlite"), "punnett_duel")  # before the app indexes the files
    return make_client(tmp_path)


def settings(settings_id="short", **fields):
    return {"schema_version": "0.1", "settings_id": settings_id, "name": settings_id.title(), **fields}


def pair(client, game_id="short-game", settings_id="short", **extra):
    body = {
        "game_id": game_id,
        "title": "Short game",
        "engine": {"id": "punnett-duel"},
        "pack": {"id": PACK_ID},
        "settings": {"id": settings_id},
        **extra,
    }
    return client.post("/api/library/games", json=body)


# --------------------------------------------------------------------------- library API


def test_library_lists_the_default_settings_and_the_example_game(client):
    for kind, id in [("engines", "punnett-duel"), ("packs", PACK_ID), ("settings", "default"), ("games", GAME_ID)]:
        entries = client.get(f"/api/library/{kind}", params={"status": "approved"}).json()
        assert [e["id"] for e in entries] == [id]
        assert entries[0]["version"] == 1 and entries[0]["status"] == "approved"


def test_lists_carry_summaries(client):
    pack = client.get("/api/library/packs").json()[0]["summary"]
    assert pack == {"game": "punnett-duel", "section": "12.2", "species": "shorehopper"}
    engine = client.get("/api/library/engines").json()[0]["summary"]
    assert "builtin" not in engine and engine["instructions"] is True and engine["how_to_play"]
    game = client.get(f"/api/library/games/{GAME_ID}").json()["latest"]["summary"]
    assert game == {"engine": {"id": "punnett-duel", "version": 1}, "pack": {"id": PACK_ID, "version": 1}, "settings": {"id": "default", "version": 1}}
    client.post("/api/library/settings", json=settings(rules={"rounds": 5}, cer={"mode": "off"}))
    short = next(s for s in client.get("/api/library/settings").json() if s["id"] == "short")["summary"]
    assert short["rules"] == {"rounds": 5} and short["cer"] == {"mode": "off"}


def test_unknown_kind_and_entry(client):
    assert client.get("/api/library/widgets").status_code == 422
    assert client.get("/api/library/settings/nope").status_code == 404
    assert client.get("/api/library/settings/default/v/9").status_code == 404


def test_version_detail_includes_content(client):
    pack = client.get(f"/api/library/packs/{PACK_ID}/v/1").json()
    assert pack["content"]["concepts"] == "concepts.json" and pack["concepts"]["section"]["number"] == "12.2"
    game = client.get(f"/api/library/games/{GAME_ID}/v/1").json()
    assert game["content"]["pack"] == {"id": PACK_ID, "version": 1}
    assert set(game["parts"]) == {"engine", "pack", "settings"}


def test_add_settings_versions_and_rejects_bad_ones(client):
    assert client.post("/api/library/settings", json=settings(rules={"rounds": 6})).json()["version"] == 1
    assert client.post("/api/library/settings", json=settings(rules={"rounds": 5})).json()["version"] == 2
    history = client.get("/api/library/settings/short").json()
    assert [v["version"] for v in history["versions"]] == [1, 2] and history["latest"]["status"] == "draft"
    bad = client.post("/api/library/settings", json=settings(cer={"mode": "sometimes"}))
    assert bad.status_code == 400 and bad.json()["detail"]["message"] == "invalid settings" and bad.json()["detail"]["issues"]


def test_pairing_errors_list_issues(client):
    client.post("/api/library/settings", json=settings(concept_focus=["nope"]))
    response = pair(client)
    assert response.status_code == 400
    assert any("nope" in issue for issue in response.json()["detail"]["issues"])
    assert pair(client, settings_id="missing").status_code == 400


def test_approval_order_is_enforced(client):
    client.post("/api/library/settings", json=settings())
    assert pair(client).json()["status"] == "draft"
    blocked = client.post("/api/library/games/short-game/v/1/approve")
    assert blocked.status_code == 400 and "settings short v1" in blocked.json()["detail"]["issues"]
    client.post("/api/library/settings/short/v/1/approve")
    assert client.post("/api/library/games/short-game/v/1/approve").json()["status"] == "approved"
    assert [g["id"] for g in client.get("/api/library/games", params={"status": "approved"}).json()] == [GAME_ID, "short-game"]


# --------------------------------------------------------------------------- games from game data


def test_a_game_reports_its_game_data(client):
    game = client.post("/api/games", json={"game_data_id": GAME_ID, "seed": 1}).json()
    assert game["game_data"] == {"id": GAME_ID, "version": 1, "title": "Punnett Duel: Characteristics and Traits", "status": "approved"}
    logged = next(e for e in game["events"] if e["kind"] == "game_data")["data"]
    assert logged["settings"] == {"id": "default", "version": 1} and logged["pack"] == {"id": PACK_ID, "version": 1}
    assert next(e for e in game["events"] if e["kind"] == "opponent_mode")["data"] == {"mode": "scripted"}


def test_a_game_needs_game_data_and_plays_the_scripted_rival(client):
    assert client.post("/api/games", json={"seed": 1}).status_code == 422  # there is no default game
    assert client.post("/api/games", json={"game_data_id": GAME_ID, "opponent": "llm"}).status_code == 422


def test_game_uses_its_game_data_settings(client):
    client.post("/api/library/settings", json=settings(rules={"rounds": 2}, cer={"mode": "mandatory"}))
    pair(client)
    game = client.post("/api/games", json={"seed": 1, "game_data_id": "short-game", "preview": True}).json()  # drafts are playable in a preview
    assert game["rounds"] == 2 and game["cer"]["mode"] == "mandatory" and game["game_data"]["id"] == "short-game"
    game = client.post(f"/api/games/{game['id']}/actions", json={"type": "pass"}).json()
    game = client.post(f"/api/games/{game['id']}/actions", json={"type": "pass"}).json()
    assert game["over"]


def test_game_data_version_is_pinned(client):
    client.post("/api/library/settings", json=settings(rules={"rounds": 3}))
    pair(client)
    client.post("/api/library/settings", json=settings(rules={"rounds": 9}))
    pair(client)  # version 2 pins settings v2
    assert client.post("/api/games", json={"game_data_id": "short-game", "game_data_version": 1, "preview": True}).json()["rounds"] == 3
    assert client.post("/api/games", json={"game_data_id": "short-game", "preview": True}).json()["rounds"] == 9


def test_a_students_game_plays_the_latest_approved_version_and_a_preview_the_latest(client):
    client.post("/api/library/settings", json=settings(rules={"rounds": 3}))
    pair(client)
    new = {"game_data_id": "short-game", "seed": 1}
    assert client.post("/api/games", json=new).status_code == 404  # only a draft so far: nothing for students
    client.post("/api/library/settings/short/v/1/approve")
    client.post("/api/library/games/short-game/v/1/approve")
    client.post("/api/library/settings", json=settings(rules={"rounds": 9}))
    pair(client)  # version 2, a draft

    student = client.post("/api/games", json=new).json()
    assert student["game_data"]["version"] == 1 and student["rounds"] == 3
    preview = client.post("/api/games", json={**new, "preview": True}).json()
    assert preview["game_data"] == {"id": "short-game", "version": 2, "title": "Short game", "status": "draft"} and preview["rounds"] == 9
    assert client.post("/api/games", json={**new, "game_data_version": 2}).status_code == 403  # a draft, asked for by number
    assert client.post("/api/games", json={**new, "game_data_version": 2, "preview": True}).status_code == 200


def test_unknown_game_data_is_404(client):
    assert client.post("/api/games", json={"game_data_id": "nope"}).status_code == 404


def test_pairing_refuses_a_pack_for_another_engine(tmp_path):
    library = open_library(tmp_path / "library", tmp_path / "game-agent.sqlite")
    seed_example_game(library, "punnett_duel")
    library.put_engine({"engine_id": "other", "name": "Other"})  # written before the app indexes the files
    other = make_client(tmp_path)
    response = pair(other, settings_id="default", engine={"id": "other"})
    assert response.status_code == 400 and "is for engine 'punnett-duel'" in response.json()["detail"]["issues"][0]


def test_passages_come_from_the_games_pack(client):
    game = client.post("/api/games", json={"game_data_id": GAME_ID, "seed": 1}).json()
    passage = client.get(f"/api/games/{game['id']}/passages/fs-id1871522").json()
    assert "snapdragon" in passage["text"] and passage["section"]["number"] == "12.2"
    assert client.get(f"/api/games/{game['id']}/passages/fs-id0000000").status_code == 404
    assert client.get("/api/games/nope/passages/fs-id1871522").status_code == 404


# --------------------------------------------------------------------------- web client


def test_spa_fallback_serves_index_for_client_routes(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("no", encoding="utf-8")
    web = make_client(tmp_path, web_dist=dist)
    assert web.get("/").text == "<html>app</html>"
    assert web.get("/play/punnett-duel-12-2").text == "<html>app</html>"
    assert web.get("/instructor/library").text == "<html>app</html>"
    assert web.get("/assets/app.js").text == "console.log(1)"
    # index.html is rechecked on every visit (so an update reaches open browsers); hashed assets aren't.
    for path in ("/", "/instructor/generate", "/index.html"):
        assert web.get(path).headers["cache-control"] == "no-cache"
    assert "cache-control" not in web.get("/assets/app.js").headers
    assert web.get("/../secret.txt").text != "no"
    assert web.get("/api/nope").status_code == 404
    assert web.get("/api/library/settings").status_code == 200


def test_engine_rules_come_from_every_engine(client):
    rules = {e["id"]: e for e in client.get("/api/library/engine-rules").json()}
    assert rules["punnett-duel"]["rules"]["rounds"] == 6 and rules["punnett-duel"]["name"] == "Punnett Duel"
    assert client.get("/api/library/engines").status_code == 200  # the kind routes still match

