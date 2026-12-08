"""The pack editor's endpoints (server/library.py): the data the editor draws the pack tree from,
the live check of an edited pack, and saving it as a new draft version with the game re-pinned.
Uses Cycle Sprint's engine and §10.2 pack (tests/server/test_overview.py's setup). No Claude."""

import copy

from tests.server.test_overview import CONCEPTS_10_2, SPRINT_PACK, setup


def editor(client, pack):
    response = client.get(f"/api/library/packs/{pack.id}/v/{pack.version}/editor")
    assert response.status_code == 200, response.text
    return response.json()


def test_the_editor_gets_the_pack_its_schema_and_the_concept_map(tmp_path):
    client, _, pack = setup(tmp_path)
    data = editor(client, pack)
    assert data["pack"]["track"] == SPRINT_PACK["track"] and data["entry"]["version"] == 1
    assert data["schema"]["properties"]["track"]["type"] == "array"  # the engine's pack.schema.json
    assert {"game", "section", "source", "license"} <= set(data["envelope"]) and "title" not in data["envelope"]
    assert [c["id"] for c in data["concepts"]] == [c["id"] for c in CONCEPTS_10_2["concepts"]]
    assert all(c["color"] for c in data["concepts"]) and len({c["color"] for c in data["concepts"]}) == len(data["concepts"])
    assert data["facts"] == CONCEPTS_10_2["facts"]
    assert all(f["passage"] in data["passages"] for f in data["facts"])
    assert client.get("/api/library/packs/nope/v/1/editor").status_code == 404


def test_each_pack_gets_its_own_engines_schema(tmp_path):
    client, _, _ = setup(tmp_path, examples=("punnett_duel",))
    data = client.get("/api/library/packs/punnett-duel-bio2e-12-2/v/1/editor").json()
    assert data["schema"]["title"] == "Punnett Duel pack" and "challenges" in data["schema"]["properties"]
    assert "track" not in data["schema"]["properties"]


def test_the_check_finds_problems_without_saving(tmp_path):
    client, _, pack = setup(tmp_path)
    url = f"/api/library/packs/{pack.id}/v/{pack.version}"
    assert client.post(f"{url}/check", json={"pack": SPRINT_PACK}).json() == {"problems": []}
    bad = copy.deepcopy(SPRINT_PACK)
    bad["track"][0]["fact"] = "no-such-fact"
    problems = client.post(f"{url}/check", json={"pack": bad}).json()["problems"]
    assert problems and any("no-such-fact" in p for p in problems)
    assert [v["version"] for v in client.get(f"/api/library/packs/{pack.id}").json()["versions"]] == [1]


def test_saving_makes_a_draft_version_from_an_edit_run(tmp_path):
    client, _, pack = setup(tmp_path)
    url = f"/api/library/packs/{pack.id}/v/{pack.version}"
    edited = copy.deepcopy(SPRINT_PACK)
    edited["title"] = "Cycle Sprint: shorter"
    edited["track"] = edited["track"][::-1]
    edited["game"] = "punnett-duel"  # the envelope is the saved version's, whatever the editor sends
    response = client.post(f"{url}/edit", json={"pack": edited})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["pack"]["version"] == 2 and body["pack"]["status"] == "draft" and body["game"] is None
    saved = client.get(f"/api/library/packs/{pack.id}/v/2").json()["content"]
    assert saved["game"] == "cycle-sprint" and saved["title"] == "Cycle Sprint: shorter" and saved["track"] == SPRINT_PACK["track"][::-1]
    run = client.get(f"/api/instructor/runs/{body['run']}").json()
    assert run["kind"] == "edit" and run["report"]["outputs"]["pack"] == {"id": pack.id, "version": 2}
    assert run["request"]["pack"] == {"id": pack.id, "version": 1}
    assert client.get("/api/library/packs/" + pack.id + "/v/2").json()["entry"]["run"] == body["run"]


def test_saving_refuses_no_change_and_invalid_packs(tmp_path):
    client, _, pack = setup(tmp_path)
    url = f"/api/library/packs/{pack.id}/v/{pack.version}"
    assert client.post(f"{url}/edit", json={"pack": SPRINT_PACK}).json()["detail"]["message"] == "nothing changed"
    bad = copy.deepcopy(SPRINT_PACK)
    bad["track"][0]["fact"] = "no-such-fact"
    response = client.post(f"{url}/edit", json={"pack": bad})
    assert response.status_code == 400 and any("no-such-fact" in i for i in response.json()["detail"]["issues"])
    assert len(client.get(f"/api/library/packs/{pack.id}").json()["versions"]) == 1


def test_saving_re_pins_the_game_that_plays_the_pack(tmp_path):
    client, engine, pack = setup(tmp_path, examples=("punnett_duel",))
    paired = client.post(
        "/api/library/games",
        json={"game_id": "sprint", "title": "Sprint", "engine": engine.ref(), "pack": pack.ref(), "settings": {"id": "default"}},
    )
    assert paired.status_code == 200, paired.text
    edited = copy.deepcopy(SPRINT_PACK)
    edited["track"] = edited["track"][1:]
    body = client.post(f"/api/library/packs/{pack.id}/v/1/edit", json={"pack": edited, "game": {"id": "sprint", "version": 1}}).json()
    assert body["game"]["version"] == 2 and not body["warnings"]
    game = client.get("/api/library/games/sprint/v/2").json()["content"]
    assert game["pack"] == {"id": pack.id, "version": 2} and game["engine"] == engine.ref()
    run = client.get(f"/api/instructor/runs/{body['run']}").json()
    assert run["report"]["outputs"]["game"] == {"id": "sprint", "version": 2}

    # A game that plays another pack is refused before anything is saved.
    other = client.post(f"/api/library/packs/{pack.id}/v/1/edit", json={"pack": edited, "game": {"id": "punnett-duel-12-2", "version": 1}})
    assert other.status_code == 400 and len(client.get(f"/api/library/packs/{pack.id}").json()["versions"]) == 2
