"""Every library version has a run (core/runs.py): built-ins, settings, pairing, script saves, and
generated runs, so the Library links each name to the run page where it is approved."""

import json
import sqlite3

from fastapi.testclient import TestClient

from conftest import seed_example_game
from core.runs import RunStore
from games.builtins import open_library
from server.app import create_app


def make(tmp_path):
    return TestClient(create_app(db_path=tmp_path / "db.sqlite", library_root=tmp_path / "library", web_dist=tmp_path / "x", pipeline_llm=None))


def with_example_game(tmp_path):
    """Punnett Duel's engine, pack, and game data, saved by a script before the server starts. Returns the library."""
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    seed_example_game(library, "punnett_duel")
    return library


def runs_listing(client, kind=None):
    return client.get("/api/instructor/runs", params={"kind": kind} if kind else None).json()


def test_the_built_ins_have_one_built_in_run(tmp_path):
    client = make(tmp_path)
    [run] = runs_listing(client)
    assert run["kind"] == "built-in" and run["status"] == "succeeded" and run["request"]["title"]
    assert run["report"]["outputs"] == {"settings": {"id": "default", "version": 1}}  # tests ship no games
    for kind in ("engines", "packs", "settings", "games"):
        for entry in client.get(f"/api/library/{kind}").json():
            assert entry["run"] == run["id"], (kind, entry["id"])
    # Restarting adopts nothing new.
    assert len(runs_listing(make(tmp_path))) == 1


def test_saving_settings_and_pairing_record_their_runs(tmp_path):
    with_example_game(tmp_path)
    client = make(tmp_path)
    saved = client.post("/api/library/settings", json={"schema_version": "0.1", "settings_id": "short", "name": "Short", "rules": {"rounds": 8}}).json()
    [settings_run] = runs_listing(client, "settings")
    assert saved["run"] == settings_run["id"] and settings_run["request"]["title"] == "Short"
    assert settings_run["report"]["outputs"] == {"settings": {"id": "short", "version": 1}}

    body = {"game_id": "short-game", "title": "Short game", "engine": {"id": "punnett-duel"}, "pack": {"id": "punnett-duel-bio2e-12-2"}, "settings": {"id": "short"}}
    paired = client.post("/api/library/games", json=body).json()
    [pair_run] = runs_listing(client, "pair")
    assert paired["run"] == pair_run["id"] and pair_run["request"]["title"] == "Short game"
    assert pair_run["request"]["settings"] == {"id": "short", "version": 1} and pair_run["report"]["outputs"] == {"game": {"id": "short-game", "version": 1}}

    # The game's version shows the run of each part it pins, so its run page can approve them.
    version = client.get("/api/library/games/short-game/v/1").json()
    assert version["entry"]["run"] == pair_run["id"] and version["parts"]["settings"]["run"] == settings_run["id"]
    approved = client.post("/api/library/settings/short/v/1/approve").json()
    assert approved["status"] == "approved" and approved["run"] == settings_run["id"]


def test_entries_saved_by_a_script_get_one_import_run(tmp_path):
    client = make(tmp_path)
    library = with_example_game(tmp_path)  # a script using the same library
    client.get("/api/library/games")  # listing adopts what it saved
    [example] = runs_listing(client, "import")  # the game takes the parts it pins that have no run
    assert example["report"]["outputs"] == {k: {"id": i, "version": 1} for k, i in [("game", "punnett-duel-12-2"), ("engine", "punnett-duel"), ("pack", "punnett-duel-bio2e-12-2")]}
    library.put_settings({"schema_version": "0.1", "settings_id": "quick", "name": "Quick", "rules": {"rounds": 6}})
    library.pair("quick-game", "Quick game", ("punnett-duel", None), ("punnett-duel-bio2e-12-2", None), ("quick", None))
    library.put_settings({"schema_version": "0.1", "settings_id": "alone", "name": "Alone", "rules": {"rounds": 4}})

    games = {g["id"]: g for g in client.get("/api/library/games").json()}  # listing adopts them
    imports = [r for r in runs_listing(client, "import") if r["id"] != example["id"]]
    assert len(imports) == 2
    together = next(r for r in imports if "game" in r["report"]["outputs"])
    assert together["report"]["outputs"] == {"game": {"id": "quick-game", "version": 1}, "settings": {"id": "quick", "version": 1}}
    assert games["quick-game"]["run"] == together["id"] and together["request"]["note"]
    alone = next(r for r in imports if r is not together)
    assert alone["report"]["outputs"] == {"settings": {"id": "alone", "version": 1}}


def test_run_kinds_and_duplicates(tmp_path):
    client = make(tmp_path)
    assert client.get("/api/instructor/runs", params={"kind": "nope"}).status_code == 400
    built_in = runs_listing(client)[0]["id"]
    refused = client.post(f"/api/instructor/runs/{built_in}/duplicate")
    assert refused.status_code == 400 and "only generated runs" in refused.json()["detail"]["message"]
    assert client.get("/api/instructor/runs/nope").status_code == 404


def test_a_database_from_before_run_kinds_keeps_its_runs(tmp_path):
    db = tmp_path / "old.sqlite"
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE runs (id TEXT PRIMARY KEY, status TEXT NOT NULL, stage TEXT, request TEXT NOT NULL, report TEXT NOT NULL, "
        "error TEXT, created TEXT NOT NULL, updated TEXT NOT NULL, owner INTEGER)"
    )
    report = {"stages": [], "outputs": {"pack": {"id": "p", "version": 2}, "game": {"id": "g", "version": 1}}}
    conn.execute("INSERT INTO runs VALUES ('r1', 'succeeded', NULL, ?, ?, NULL, '2026-10-01', '2026-10-01', NULL)", (json.dumps({"title": "Old"}), json.dumps(report)))
    conn.commit()
    conn.close()
    store = RunStore(db)
    assert store.get("r1")["kind"] == "generate"
    assert store.run_for("packs", "p", 2) == "r1" and store.run_for("games", "g", 1) == "r1" and store.run_for("packs", "p", 1) is None
