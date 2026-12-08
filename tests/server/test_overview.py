"""The run page's Engine and Pack panels (core/overview.py and the library's /overview endpoints):
where an engine came from, its gameplay loop and win condition with a game's settings filled in,
and the concepts and textbook passages a pack is built from. No Claude involved."""

import copy
import json
from pathlib import Path

from fastapi.testclient import TestClient

from conftest import seed_example_game
from core.overview import engine_origin, pack_overview
from core.runs import RunStore
from games.builtins import open_library
from server.app import create_app

REPO = Path(__file__).resolve().parents[2]
SPRINT = REPO / "games/examples/cycle_sprint"


def load(path):
    return json.loads((REPO / path).read_text(encoding="utf-8"))


CONCEPTS_10_2 = load("packs/concepts/bio2e-10-2.concepts.json")
EXTRACT_10_2 = load("content/extracted/bio2e-10-2.json")
SPRINT_PACK = load("games/examples/cycle_sprint/example-pack.json")
MANIFEST = load("games/examples/cycle_sprint/manifest.json")
BRIEF = {
    "genre": "card duel",
    "design": {"name": "Phase Race", "description": "Race through the stages by answering cards."},
    "content": {"fact_kinds": ["ordering", "definition"], "calculators": []},
    "answers": "From facts.",
    "objectives": [],
    "ui": "Cards.",
    "why": "Stages have an order.",
    "inspirations": ["Ticket to Ride"],
    "sources": [{"title": "A study", "url": "https://example.org/study"}],
}


def setup(tmp_path, *, generated=None, pack_concepts=None, examples=()):
    """A library with Cycle Sprint's engine and §10.2 pack. `generated` records them as made by a
    generate run with that engine request; otherwise they get an import run (hand-written).
    `examples` names reference games (tests/conftest.py seed_example_game) to add as well."""
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    for name in examples:
        seed_example_game(library, name)
    files = {p.relative_to(SPRINT).as_posix(): p.read_bytes() for p in SPRINT.rglob("*") if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}
    manifest = copy.deepcopy(MANIFEST)
    if generated and generated.get("brief"):
        manifest["brief"] = generated["brief"]
    engine = library.put_engine(manifest, "draft", files=files)
    pack = library.put_pack("cycle-sprint-10-2", copy.deepcopy(SPRINT_PACK), CONCEPTS_10_2, EXTRACT_10_2)
    if generated:
        request = {"title": "T", "section": "10.2", "game_id": "t", "engine": {"new": generated}, "notes": "Keep it short."}
        if pack_concepts:
            request["concepts"] = pack_concepts
        RunStore(tmp_path / "db.sqlite").record("generate", request, {"engine": engine.ref(), "pack": pack.ref()})
    client = TestClient(create_app(db_path=tmp_path / "db.sqlite", library_root=tmp_path / "library", web_dist=tmp_path / "x", pipeline_llm=None))
    return client, engine, pack


def engine_panel(client, entry, **params):
    response = client.get(f"/api/library/engines/{entry.id}/v/{entry.version}/overview", params=params)
    assert response.status_code == 200, response.text
    return response.json()


# --------------------------------------------------------------------------- engines


def test_a_described_engine_shows_the_instructors_text_and_the_games_rules(tmp_path):
    client, engine, _ = setup(tmp_path, generated={"name": "Cycle Sprint", "description": "Answer cards about the cell cycle."})
    o = engine_panel(client, engine)
    assert o["origin"]["kind"] == "described" and o["origin"]["gameplay"] == "Answer cards about the cell cycle."
    assert o["origin"]["notes"] == "Keep it short." and o["origin"]["run"]
    assert o["win_condition"].startswith("The first token to reach Finish wins; if the 16 rounds run out") and "{" not in o["gameplay_loop"]
    assert [s["title"] for s in o["how_to_play"]] == [s["title"] for s in MANIFEST["how_to_play"]]

    # With a game's settings, its rules and reasoning step are filled in.
    client.post("/api/library/settings", json={"schema_version": "0.1", "settings_id": "short", "name": "Short", "rules": {"rounds": 4}, "cer": {"mode": "mandatory", "min_chars": 15, "bonus": 1}})
    short = engine_panel(client, engine, settings="short", settings_version=1)
    assert "if the 4 rounds run out" in short["win_condition"] and short["how_to_play"][-1]["title"] == "Explain your thinking"


def test_a_researched_engine_shows_its_brief_and_sources(tmp_path):
    client, engine, _ = setup(tmp_path, generated={"name": "Phase Race", "description": BRIEF["design"]["description"], "brief": BRIEF})
    origin = engine_panel(client, engine)["origin"]
    assert origin["kind"] == "research" and origin["edited"] is False
    assert origin["brief"]["inspirations"] == ["Ticket to Ride"] and origin["brief"]["sources"][0]["url"] == "https://example.org/study"


def test_an_edited_researched_engine_shows_both_texts(tmp_path):
    client, engine, _ = setup(tmp_path, generated={"name": "Phase Race", "description": "Race, but with a timer.", "brief": BRIEF})
    origin = engine_panel(client, engine)["origin"]
    assert origin["edited"] is True and origin["gameplay"] == "Race, but with a timer."
    assert origin["brief"]["design"]["description"] == BRIEF["design"]["description"]


def test_hand_written_and_unknown_engines(tmp_path):
    client, engine, _ = setup(tmp_path)
    assert engine_panel(client, engine)["origin"] == {"kind": "hand-written", "description": MANIFEST["description"]}
    assert client.get("/api/library/engines/nope/v/1/overview").status_code == 404


def test_a_later_version_takes_the_origin_of_the_version_it_came_from():
    runs = {1: {"id": "r1", "kind": "generate", "request": {"engine": {"new": {"name": "X", "description": "Do things."}}}}, 2: {"id": "r2", "kind": "import", "request": {}}}
    origin = engine_origin({"description": "d"}, 2, runs.get, {2: 1, 1: None}.get)
    assert origin["kind"] == "described" and origin["run"] == "r1"


def test_an_engine_without_a_loop_or_win_condition_says_so(tmp_path):
    client, engine, _ = setup(tmp_path)
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    bare = {k: v for k, v in MANIFEST.items() if k not in ("gameplay_loop", "win_condition")}
    old = library.put_engine(bare, "draft", files={p.relative_to(SPRINT).as_posix(): p.read_bytes() for p in SPRINT.rglob("*.py")})
    o = engine_panel(client, old)
    assert o["gameplay_loop"] is None and o["win_condition"] is None and o["how_to_play"]


# --------------------------------------------------------------------------- packs


def check_passages(o, extract):
    ids = [p["id"] for p in o["passages"]]
    order = [p["id"] for p in extract["passages"]]
    assert len(ids) == len(set(ids)) and ids == [i for i in order if i in set(ids)]  # each once, in book order
    assert o["counts"]["passages_cited"] == len(ids) and o["counts"]["passages_total"] == len(order)
    assert all(p["cited_by"]["concepts"] or p["cited_by"]["items"] for p in o["passages"])
    assert all(p["text"] == next(x["text"] for x in extract["passages"] if x["id"] == p["id"]) for p in o["passages"])


def test_the_cycle_sprint_pack_lists_its_concepts_and_passages(tmp_path):
    client, _, pack = setup(tmp_path)
    o = client.get(f"/api/library/packs/{pack.id}/v/{pack.version}/overview").json()
    check_passages(o, EXTRACT_10_2)
    facts = {f["id"]: f for f in CONCEPTS_10_2["facts"]}
    card = SPRINT_PACK["track"][0]
    cited = next(p for p in o["passages"] if p["id"] == facts[card["fact"]]["passage"])
    assert card["id"] in cited["cited_by"]["items"]
    rows = {c["id"]: c for c in o["concepts"]}
    mitosis = rows[facts[card["fact"]]["concept"]]
    assert card["id"] in mitosis["items"] and mitosis["facts_total"] == sum(f["concept"] == mitosis["id"] for f in facts.values())
    assert 0 < mitosis["facts_used"] <= mitosis["facts_total"] and all(c["selected"] for c in o["concepts"])
    assert o["engine_content"]["fact_kinds"] == MANIFEST["content"]["fact_kinds"]
    assert o["counts"]["items"] == len(SPRINT_PACK["track"])


def test_a_selected_concept_no_item_uses_is_flagged(tmp_path):
    used = sorted({f["concept"] for f in CONCEPTS_10_2["facts"] if f["id"] in {x for t in SPRINT_PACK["track"] for x in t.get("facts", [t.get("fact")])}})
    unused = next(c["id"] for c in CONCEPTS_10_2["concepts"] if c["id"] not in used)
    client, _, pack = setup(tmp_path, generated={"name": "Cycle Sprint", "description": "Cards."}, pack_concepts=[*used, unused])
    o = client.get(f"/api/library/packs/{pack.id}/v/{pack.version}/overview").json()
    row = next(c for c in o["concepts"] if c["id"] == unused)
    assert row["selected"] and row["items"] == [] and row["facts_used"] == 0
    assert unused not in [c["id"] for c in o["unselected"]]


def test_the_punnett_duel_pack_lists_its_calculated_concepts(tmp_path):
    client, _, _ = setup(tmp_path, examples=("punnett_duel",))
    o = client.get("/api/library/packs/punnett-duel-bio2e-12-2/v/1/overview").json()
    extract = load("content/extracted/bio2e-12-2.json")
    check_passages(o, extract)
    pack = load("games/examples/punnett_duel/example-pack.json")
    challenge = pack["challenges"][0]
    for pid in challenge["passages"]:
        assert challenge["id"] in next(p for p in o["passages"] if p["id"] == pid)["cited_by"]["items"]
    rows = {c["id"]: c for c in o["concepts"]}
    assert challenge["id"] in rows[challenge["concept"]]["items"] and rows[challenge["concept"]]["calculator"]


def test_references_are_found_by_id_in_any_engines_pack():
    concepts = {"concepts": [{"id": "c1", "name": "C1", "passages": ["p1"]}, {"id": "c2", "name": "C2", "passages": ["p2"]}], "facts": [{"id": "f1", "concept": "c1", "kind": "definition", "passage": "p1"}], "misconceptions": [{"id": "m1", "concept": "c2", "passages": ["p3"]}]}
    extract = {"passages": [{"id": p, "heading_path": [], "text": p} for p in ("p1", "p2", "p3", "p4")]}
    pack = {"game": "x", "section": "1.1", "rounds": [{"id": "r1", "nested": {"facts": ["f1"]}}, {"name": "Second", "about": "m1"}], "board": {"cites": "p4"}}
    o = pack_overview(pack, concepts, extract)
    assert {c["id"]: c["items"] for c in o["concepts"]} == {"c1": ["r1"], "c2": ["Second"]}
    assert {p["id"]: p["cited_by"] for p in o["passages"]} == {
        "p1": {"concepts": ["c1"], "items": ["r1"]},
        "p2": {"concepts": ["c2"], "items": []},
        "p3": {"concepts": [], "items": ["Second"]},
        "p4": {"concepts": [], "items": ["board"]},
    }
    assert o["counts"] == {"items": 3, "concepts_used": 2, "concepts_total": 2, "passages_cited": 4, "passages_cited_by_items": 3, "passages_total": 4}
