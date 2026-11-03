"""Concept maps are made by Claude once per section: committed maps (packs/concepts/) and maps
saved by earlier mappings (data/concepts/) answer at once, without Claude, if they still validate."""

import copy
import json

from core.pipeline import Runner, StructuredLLM, runner as runner_module
from core.pipeline.concept_map import load_stored, stored_path
from core.pipeline.extract import extract_section
from games.builtins import open_library

from test_pipeline import GOLD_CELL_CYCLE, GOLD_CONCEPTS, GOLD_PACK, FakeClient, request

COMMITTED = runner_module.Path(runner_module.__file__).resolve().parents[2] / "packs/concepts"
EXTRACT = extract_section("12.2", fetch=False)


def make_runner(tmp_path, fake, committed=None, saved="auto"):
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    return Runner(library, StructuredLLM(fake) if fake is not None else None, tmp_path / "runs", tmp_path / "db.sqlite",
                  extract=lambda s, r=None: extract_section(s, r, fetch=False), committed_maps=committed, saved_maps=saved)


def test_a_committed_map_answers_without_claude(tmp_path):
    fake = FakeClient()  # any call to Claude would fail: nothing is queued
    runner = make_runner(tmp_path, fake, committed=COMMITTED)
    _, mapped = runner.concept_map("12.2")
    assert fake.requests == [] and mapped.origin == "committed" and mapped.usage == {} and mapped.attempts == []
    assert mapped.concepts["concepts"] == GOLD_CONCEPTS["concepts"]
    assert mapped.concepts["source"]["extract"] == "extract.json"  # resolves inside a run or pack folder


def test_a_run_on_a_committed_section_reports_where_its_map_came_from(tmp_path):
    runner = make_runner(tmp_path, FakeClient(GOLD_PACK), committed=COMMITTED)  # only the pack builder calls Claude
    run_id = runner.create(request())
    runner.execute(run_id)
    run = runner.get(run_id)
    concepts = next(s for s in run["report"]["stages"] if s["name"] == "concepts")
    assert run["status"] == "succeeded"
    assert concepts["detail"]["from"] == "committed" and concepts["detail"]["reused"] and concepts["usage"] == {}


def test_a_new_map_is_saved_and_survives_a_restart(tmp_path):
    first = make_runner(tmp_path, FakeClient(GOLD_CONCEPTS))
    _, mapped = first.concept_map("12.2")
    assert mapped.origin == "claude"
    path = stored_path(tmp_path / "concepts", "12.2", EXTRACT["source"]["commit"])
    assert path.is_file()

    fake = FakeClient()
    restarted = make_runner(tmp_path, fake)
    _, again = restarted.concept_map("12.2")
    assert fake.requests == [] and again.origin == "saved" and again.concepts["concepts"] == mapped.concepts["concepts"]
    assert "12.2" in restarted.cached_concept_maps()  # ranking and research see it too


def test_saving_can_be_turned_off(tmp_path):
    runner = make_runner(tmp_path, FakeClient(GOLD_CONCEPTS), saved=None)
    runner.concept_map("12.2")
    assert not (tmp_path / "concepts").exists()


def test_a_stored_map_from_another_commit_or_that_no_longer_validates_is_mapped_again(tmp_path):
    folder = tmp_path / "maps"
    folder.mkdir()
    other = copy.deepcopy(GOLD_CONCEPTS)
    other["source"]["commit"] = "0" * 40
    (folder / "bio2e-12-2.concepts.json").write_text(json.dumps(other), encoding="utf-8")
    assert load_stored(folder / "bio2e-12-2.concepts.json", EXTRACT, "committed") is None

    broken = copy.deepcopy(GOLD_CONCEPTS)
    broken["concepts"][0]["passages"] = ["fs-made-up"]
    (folder / "bio2e-12-2.concepts.json").write_text(json.dumps(broken), encoding="utf-8")
    assert load_stored(folder / "bio2e-12-2.concepts.json", EXTRACT, "committed") is None

    fake = FakeClient(GOLD_CONCEPTS)
    runner = make_runner(tmp_path, fake, committed=folder)
    _, mapped = runner.concept_map("12.2")
    assert mapped.origin == "claude" and len(fake.requests) == 1


def test_a_stored_map_for_another_section_is_ignored(tmp_path):
    folder = tmp_path / "maps"
    folder.mkdir()
    (folder / "bio2e-12-2.concepts.json").write_text(json.dumps(GOLD_CELL_CYCLE), encoding="utf-8")
    assert load_stored(folder / "bio2e-12-2.concepts.json", EXTRACT, "committed") is None


def test_every_committed_map_loads_against_its_committed_extract():
    for path in sorted(COMMITTED.glob("bio2e-*.concepts.json")):
        section = json.loads(path.read_text(encoding="utf-8"))["section"]["number"]
        assert load_stored(path, extract_section(section, fetch=False), "committed") is not None, path.name


def test_without_claude_stored_maps_still_preview(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from server.app import create_app
    from test_pipeline_api import preview

    monkeypatch.setattr(runner_module, "COMMITTED_MAPS", COMMITTED)
    client = TestClient(create_app(db_path=tmp_path / "db.sqlite", llm_opponent=None, web_dist=tmp_path / "x", pipeline_llm=None))
    status = client.get("/api/instructor/status").json()
    assert status["pipeline"] is False and {"10.2", "12.2"} <= set(status["mapped"])
    job = client.post("/api/instructor/preview-concepts", json={"section": "12.2"}).json()
    assert job["status"] == "done"  # answered within the request's short wait: no Claude involved
    assert job["preview"]["counts"]["facts"] == len(GOLD_CONCEPTS["facts"])
    assert client.get(f"/api/instructor/preview-concepts/{job['id']}").json()["status"] == "done"
    assert client.post("/api/instructor/runs", json=request()).status_code == 503  # runs still need Claude


def test_without_claude_a_new_section_fails_with_the_reason(tmp_path):
    runner = make_runner(tmp_path, None)
    try:
        runner.concept_map("12.2")
    except runner_module.NeedsClaude as err:
        assert "§12.2" in str(err) and "ANTHROPIC_API_KEY" in str(err)
    else:
        raise AssertionError("mapped a section without Claude")

