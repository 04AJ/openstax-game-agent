"""Server on the library: games from game data, the library API, per-game passages, and the SPA fallback."""

import pytest
from fastapi.testclient import TestClient

from games.builtins import DEFAULT_GAME_ID, DEFAULT_PACK_ID
from server.app import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(db_path=tmp_path / "game-agent.sqlite", llm_opponent=None, web_dist=tmp_path / "no-dist"))


def settings(settings_id="short", **fields):
    return {"schema_version": "0.1", "settings_id": settings_id, "name": settings_id.title(), **fields}


def pair(client, game_id="short-game", settings_id="short", **extra):
    body = {
        "game_id": game_id,
        "title": "Short game",
        "engine": {"id": "founders"},
        "pack": {"id": DEFAULT_PACK_ID},
        "settings": {"id": settings_id},
        **extra,
    }
    return client.post("/api/library/games", json=body)


# --------------------------------------------------------------------------- library API


def test_library_lists_the_seeded_builtins(client):
    for kind, id in [("engines", "founders"), ("packs", DEFAULT_PACK_ID), ("settings", "default"), ("games", DEFAULT_GAME_ID)]:
        entries = client.get(f"/api/library/{kind}", params={"status": "approved"}).json()
        assert [e["id"] for e in entries] == [id]
        assert entries[0]["version"] == 1 and entries[0]["status"] == "approved"


def test_lists_carry_summaries(client):
    pack = client.get("/api/library/packs").json()[0]["summary"]
    assert pack == {"game": "founders", "section": "12.2", "species": "shorehopper"}
    assert client.get("/api/library/engines").json()[0]["summary"]["builtin"] is True
    game = client.get(f"/api/library/games/{DEFAULT_GAME_ID}").json()["latest"]["summary"]
    assert game == {"engine": {"id": "founders", "version": 1}, "pack": {"id": DEFAULT_PACK_ID, "version": 1}, "settings": {"id": "default", "version": 1}}
    client.post("/api/library/settings", json=settings(rules={"rounds": 5}, cer={"mode": "off"}))
    short = next(s for s in client.get("/api/library/settings").json() if s["id"] == "short")["summary"]
    assert short["rules"] == {"rounds": 5} and short["cer"] == {"mode": "off"}


def test_unknown_kind_and_entry(client):
    assert client.get("/api/library/widgets").status_code == 422
    assert client.get("/api/library/settings/nope").status_code == 404
    assert client.get("/api/library/settings/default/v/9").status_code == 404


def test_version_detail_includes_content(client):
    pack = client.get(f"/api/library/packs/{DEFAULT_PACK_ID}/v/1").json()
    assert pack["content"]["concepts"] == "concepts.json" and pack["concepts"]["section"]["number"] == "12.2"
    game = client.get(f"/api/library/games/{DEFAULT_GAME_ID}/v/1").json()
    assert game["content"]["pack"] == {"id": DEFAULT_PACK_ID, "version": 1}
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
    assert [g["id"] for g in client.get("/api/library/games", params={"status": "approved"}).json()] == [DEFAULT_GAME_ID, "short-game"]


# --------------------------------------------------------------------------- games from game data


def test_default_game_reports_its_game_data(client):
    game = client.post("/api/games", json={"game_data_id": DEFAULT_GAME_ID, "seed": 1}).json()
    assert game["game_data"] == {"id": DEFAULT_GAME_ID, "version": 1, "title": "Founders: Characteristics and Traits", "status": "approved"}
    logged = next(e for e in game["events"] if e["kind"] == "game_data")["data"]
    assert logged["settings"] == {"id": "default", "version": 1} and logged["pack"] == {"id": DEFAULT_PACK_ID, "version": 1}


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
    assert client.get("/api/opponents", params={"game_data_id": "short-game"}).status_code == 200
    preview = client.post("/api/games", json={**new, "preview": True}).json()
    assert preview["game_data"] == {"id": "short-game", "version": 2, "title": "Short game", "status": "draft"} and preview["rounds"] == 9
    assert client.post("/api/games", json={**new, "game_data_version": 2}).status_code == 403  # a draft, asked for by number
    assert client.post("/api/games", json={**new, "game_data_version": 2, "preview": True}).status_code == 200


def test_unknown_game_data_is_404(client):
    assert client.post("/api/games", json={"game_data_id": "nope"}).status_code == 404


def test_pairing_refuses_a_pack_for_another_engine(tmp_path):
    from games.builtins import open_library

    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    library.put_engine({"engine_id": "other", "name": "Other"})  # written before the app indexes the files
    other = TestClient(create_app(db_path=tmp_path / "db.sqlite", llm_opponent=None, web_dist=tmp_path / "no-dist"))
    response = pair(other, settings_id="default", engine={"id": "other"})
    assert response.status_code == 400 and "is for engine 'founders'" in response.json()["detail"]["issues"][0]


def test_passages_come_from_the_games_pack(client):
    game = client.post("/api/games", json={"game_data_id": DEFAULT_GAME_ID, "seed": 1}).json()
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
    web = TestClient(create_app(db_path=tmp_path / "db.sqlite", llm_opponent=None, web_dist=dist))
    assert web.get("/").text == "<html>app</html>"
    assert web.get("/play/founders-bio2e-12-2").text == "<html>app</html>"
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
    assert rules["founders"]["rules"]["rounds"] > 0 and rules["founders"]["name"] == "Founders"
    assert client.get("/api/library/engines").status_code == 200  # the kind routes still match

