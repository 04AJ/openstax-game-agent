"""Engine suggestions for a section, chapter, or unit: the book index, scopes, content manifests,
ranking, Claude's fit judgment, web research for an engine brief when nothing fits, and the API."""

import copy
import json
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from core.genetics import ADAPTERS
from core.library import Library
from core.pipeline import GenerationError, StructuredLLM
from core import calculators
from core.pipeline.book_index import index_section, load_index, outline, signals
from core.facts import KINDS
from core.pipeline.engine_content import estimate_section, mapped_section, pack_content, playable
from core.pipeline.engine_fit import FIT_SCORE, PATTERN_LABELS, ScopeError, claude_ranking, rank_engines, resolve_scope
from core.pipeline.game_research import SCHEMA as BRIEF_SCHEMA, research_new_game, searched_urls
from games.builtins import open_library, seed_builtins
from server.app import create_app

from conftest import seed_example_game  # tests/ is on sys.path (its conftest.py)
from test_pipeline import DUEL_PACK, EXTRACT, GOLD_CONCEPTS, FakeClient, llm  # tests/pipeline is on sys.path

INDEX = load_index()


def section(number, title, signals=None, terms=(), chapter=(1, "Chapter One"), unit=(1, "Unit One")):
    return {
        "number": number,
        "title": title,
        "module_id": "m0",
        "chapter": {"number": chapter[0], "title": chapter[1]},
        "unit": {"number": unit[0], "title": unit[1]},
        "learning_objectives": [f"Explain {title.lower()}"],
        "terms": list(terms),
        "signals": signals or {},
    }


TINY = {
    "sections": [
        section("1.1", "Cells", terms=["membrane"]),
        section("1.2", "Crosses", {"monohybrid_cross": 20, "codominance": 1}, chapter=(1, "Chapter One")),
        section("2.1", "Sex Linkage", {"x_linked": 9, "monohybrid_cross": 3}, terms=["hemizygous"], chapter=(2, "Heredity"), unit=(2, "Genetics")),
        section("2.2", "Blood Types", {"multiple_alleles": 4, "codominance": 4}, chapter=(2, "Heredity"), unit=(2, "Genetics")),
    ]
}


ROOT = Path(__file__).resolve().parents[2]
SPRINT = json.loads((ROOT / "games/examples/cycle_sprint/manifest.json").read_text(encoding="utf-8"))
PUNNETT = json.loads((ROOT / "games/examples/punnett_duel/manifest.json").read_text(encoding="utf-8"))
CONCEPTS_10_2 = json.loads((ROOT / "packs/concepts/bio2e-10-2.concepts.json").read_text(encoding="utf-8"))


@pytest.fixture
def library(tmp_path):
    """Punnett Duel (approved, with its §12.2 pack; every §12.2 pattern but the test cross) plus "duel",
    whose one pack uses only codominance."""
    lib = Library(tmp_path / "library", tmp_path / "db.sqlite")
    seed_builtins(lib)
    lib.pack_checker = lambda game: (lambda pack, pack_dir: [])
    seed_example_game(lib)
    lib.put_engine({"engine_id": "duel", "name": "Duel", "description": "Claim crosses before the rival does."})
    pack = {k: copy.deepcopy(v) for k, v in DUEL_PACK.items() if k in ("schema_version", "section", "concepts", "source", "license")}
    pack.update(game="duel", pack_id="duel/blood", title="Blood", rounds=[{"concept": "codominance"}])
    lib.put_pack("duel-blood", pack, GOLD_CONCEPTS, EXTRACT)
    return lib


# --------------------------------------------------------------------------- the book index


def test_signals_cover_every_adapter_and_ignore_other_words():
    assert set(calculators.signals()) == set(ADAPTERS)  # this test's calculators: genetics, no generated adapters
    assert set(ADAPTERS) <= set(PATTERN_LABELS)  # labelled when engine_fit was imported, with the repo's generated adapters too
    assert signals("A test cross and a testcross; codominance, codominant. Photosynthesis.") == {"test_cross": 2, "codominance": 2}


def test_committed_index_matches_the_pinned_extract():
    by_number = {s["number"]: s for s in INDEX["sections"]}
    s = by_number["12.2"]
    assert INDEX["source"]["commit"] == EXTRACT["source"]["commit"]
    assert s["module_id"] == EXTRACT["source"]["module_id"] and s["title"] == EXTRACT["section"]["title"]
    assert s["learning_objectives"] == EXTRACT["learning_objectives"]
    assert s["unit"] == {"number": 3, "title": "Genetics"} and set(s["signals"]) == set(ADAPTERS)
    assert not by_number["8.1"]["signals"]  # photosynthesis names no inheritance pattern


def test_outline_skips_chapter_introductions():
    collection = b"""<col:collection xmlns:col="http://cnx.rice.edu/collxml" xmlns:md="http://cnx.rice.edu/mdml"><col:content>
      <col:subcollection><md:title>Genetics</md:title><col:content>
        <col:subcollection><md:title>Heredity</md:title><col:content>
          <col:module document="m1"/><col:module document="m2"/><col:module document="m3"/>
        </col:content></col:subcollection>
      </col:content></col:subcollection></col:content></col:collection>"""
    assert [(s["number"], s["module_id"], s["unit"]["title"]) for s in outline(collection)] == [("1.1", "m2", "Genetics"), ("1.2", "m3", "Genetics")]


def test_index_section_reads_title_objectives_terms_and_signals():
    cnxml = b"""<document xmlns="http://cnx.rice.edu/cnxml" xmlns:md="http://cnx.rice.edu/mdml"><title>Blood</title>
      <metadata><md:abstract><list><item>Explain codominance</item></list></md:abstract></metadata>
      <content><para>ABO blood types show multiple alleles.</para></content>
      <glossary><definition><term>allele</term><meaning>a gene variant</meaning></definition></glossary></document>"""
    entry = index_section({"number": "2.2"}, cnxml)
    assert entry["title"] == "Blood" and entry["learning_objectives"] == ["Explain codominance"] and entry["terms"] == ["allele"]
    assert entry["signals"] == {"codominance": 1, "multiple_alleles": 2}


# --------------------------------------------------------------------------- scopes


@pytest.mark.parametrize(
    "query, kind, numbers",
    [
        ("1.2", "section", ["1.2"]),
        ("§2.1", "section", ["2.1"]),
        ("2", "chapter", ["2.1", "2.2"]),
        ("Chapter 1", "chapter", ["1.1", "1.2"]),
        ("unit 2", "unit", ["2.1", "2.2"]),
        ("genetics", "unit", ["2.1", "2.2"]),
        ("heredity", "chapter", ["2.1", "2.2"]),
        ("hemizygous", "search", ["2.1"]),
        ("blood", "search", ["2.2"]),
    ],
)
def test_scopes(query, kind, numbers):
    scope = resolve_scope(query, TINY)
    assert scope.kind == kind and [s["number"] for s in scope.sections] == numbers


@pytest.mark.parametrize("query", ["", "9.9", "chapter 7", "unit 5", "quantum"])
def test_unknown_scopes_are_refused(query):
    with pytest.raises(ScopeError):
        resolve_scope(query, TINY)


# --------------------------------------------------------------------------- ranking


def test_engines_are_ranked_by_the_content_they_play(library):
    result = rank_engines(resolve_scope("2", TINY), library)
    punnett, duel = result["engines"]
    assert punnett["id"] == "punnett-duel" and punnett["missing"] == [] and punnett["content_fit"] == 1.0
    assert punnett["score"] == 70 and punnett["playable_sections"] == ["2.1", "2.2"]  # no topic overlap, no pack here
    assert duel["covers"] == ["codominance"] and set(duel["missing"]) == {"x_linked", "multiple_alleles", "monohybrid_cross"}
    assert duel["score"] == 18 and duel["playable_sections"] == ["2.2"] and "1 of the 2 sections" in duel["reason"] and "1 of the 4 patterns" in duel["reason"]
    patterns = result["scope"]["patterns"]
    assert patterns[0] == {"adapter": "x_linked", "label": "X-linked traits", "weight": 0.96}  # named 9 times in 2.1
    assert result["note"] is None and result["claude"] is None


def test_a_section_with_a_pack_uses_its_concept_map(library):
    result = rank_engines(resolve_scope("12.2", INDEX), library)
    section = result["scope"]["sections"][0]
    assert section["source"] == "concept map" and section["kinds"]["definition"] > 0 and section["facts"] == len(GOLD_CONCEPTS["facts"])
    punnett = result["engines"][0]
    assert punnett["id"] == "punnett-duel" and punnett["missing"] == ["test_cross"] and punnett["content_fit"] == 0.88
    assert punnett["score"] == 91 and punnett["built_for"] == ["12.2"] and "already has a pack for §12.2" in punnett["reason"]  # 70 x 7/8 + 15 + 15


def test_any_chapter_ranks_by_textbook_facts(library):
    library.put_engine(SPRINT)
    result = rank_engines(resolve_scope("chapter 10", INDEX), library)
    sprint = result["engines"][0]
    assert sprint["id"] == "cycle-sprint" and sprint["fits"] and result["fits"] and result["note"] is None
    assert sprint["playable_sections"] == ["10.1", "10.2", "10.3", "10.4", "10.5"] and "definition" in sprint["kinds"]
    assert {e["id"]: e["score"] for e in result["engines"]}["punnett-duel"] == 0  # chapter 10 needs no calculator
    assert "definition" in {k["kind"] for k in result["scope"]["kinds"]} and not result["scope"]["patterns"]
    assert rank_engines(resolve_scope("1.1", TINY), library)["engines"][0]["id"] == "cycle-sprint"  # one glossary term is still content


def test_a_scope_with_no_content_says_so(library):
    empty = {"sections": [{**section("9.9", "Untitled"), "learning_objectives": [], "title": ""}]}
    result = rank_engines(resolve_scope("9.9", empty), library)
    assert result["note"] and "nothing" not in result["note"] and {e["score"] for e in result["engines"]} == {0}


def test_whole_units_rank_from_the_real_index(library):
    result = rank_engines(resolve_scope("unit 3", INDEX), library)
    assert result["scope"]["label"] == "Unit 3: Genetics" and result["engines"][0]["id"] == "punnett-duel"
    assert {p["adapter"] for p in result["scope"]["patterns"]} == set(ADAPTERS)


# --------------------------------------------------------------------------- content manifests


def test_sections_estimate_their_facts_from_glossary_and_objectives():
    entry = next(s for s in INDEX["sections"] if s["number"] == "10.2")
    estimate = estimate_section(entry)
    assert estimate["source"] == "text" and estimate["kinds"]["definition"] == len(entry["terms"]) and estimate["kinds"]["ordering"] > 0
    assert estimate["calculators"] == {}
    exact = mapped_section(CONCEPTS_10_2)
    assert exact["source"] == "concept map" and sum(exact["kinds"].values()) == len(CONCEPTS_10_2["facts"]) and exact["calculators"] == {}


def test_a_pack_shows_what_its_engine_plays():
    pack = json.loads((ROOT / "games/examples/cycle_sprint/example-pack.json").read_text(encoding="utf-8"))
    assert pack_content(pack, CONCEPTS_10_2, uses_calculator=False) == SPRINT["content"]
    played = pack_content(DUEL_PACK, GOLD_CONCEPTS)
    assert played == {"fact_kinds": [], "min_facts": 0, "calculators": ["codominance", "incomplete_dominance", "monohybrid_cross"]}
    assert set(played["calculators"]) <= set(PUNNETT["content"]["calculators"])


def test_playable_is_the_share_of_a_pack_a_section_supplies():
    facts = {"fact_kinds": ["definition"], "min_facts": 10, "calculators": []}
    assert playable(facts, {"kinds": {"definition": 5, "ordering": 9}, "calculators": {}}) == 0.5
    assert playable(facts, {"kinds": {"definition": 30}, "calculators": {}}) == 1.0
    calc = {"fact_kinds": [], "min_facts": 0, "calculators": ["codominance"]}
    assert playable(calc, {"kinds": {"definition": 30}, "calculators": {"codominance": 1.0, "x_linked": 1.0}}) == 0.5
    assert playable(calc, {"kinds": {"definition": 30}, "calculators": {}}) == 0.0


def test_every_engine_manifest_declares_its_content(library):
    punnett = next(e for e in library.list("engines") if e.id == "punnett-duel")
    assert library.read(punnett)["content"] == PUNNETT["content"]
    for manifest in (SPRINT, PUNNETT):
        assert set(manifest["content"]) == {"fact_kinds", "min_facts", "calculators"} and manifest["genre"]
        assert set(manifest["content"]["fact_kinds"]) <= set(KINDS) and set(manifest["content"]["calculators"]) <= set(ADAPTERS)


# --------------------------------------------------------------------------- Claude


IDEA = {"name": "Blood Bank", "description": "Match donors by predicting blood types."}


def test_claude_judges_fit_and_explains_but_keeps_the_scores(library):
    scope = resolve_scope("2", TINY)
    result = rank_engines(scope, library)
    model, client = llm({"ranking": [{"engine_id": "duel", "reason": "Fast.", "fits": True}, {"engine_id": "punnett-duel", "reason": "Deep.", "fits": False}], "new_game": IDEA})
    ranked = claude_ranking(model, scope, result)
    assert [e["id"] for e in ranked["engines"]] == ["duel", "punnett-duel"] and [e["claude_fits"] for e in ranked["engines"]] == [True, False]
    assert ranked["engines"][0]["claude_reason"] == "Fast." and ranked["engines"][0]["score"] == result["engines"][1]["score"]
    assert ranked["fits"] and not ranked["engines"][0]["fits"]  # Claude's judgment decides; the pre-score stays
    assert ranked["claude"]["new_game"] == IDEA and ranked["claude"]["usage"]["output_tokens"] == 50
    prompt, system = client.requests[0]["messages"][0]["content"], client.requests[0]["system"]
    assert "Chapter 2: Heredity" in prompt and "Claim crosses before the rival does." in prompt and '"pre_score": 70' in prompt
    assert "textbook" in str(system) and "inheritance" not in str(system)
    model, _ = llm({"ranking": [{"engine_id": "duel", "reason": "a", "fits": False}, {"engine_id": "punnett-duel", "reason": "b", "fits": False}]})
    assert claude_ranking(model, scope, result)["fits"] is False


def test_claude_must_rank_every_known_engine_once(library):
    scope = resolve_scope("2", TINY)
    result = rank_engines(scope, library)
    bad = {"ranking": [{"engine_id": "duel", "reason": "x", "fits": True}, {"engine_id": "duel", "reason": "y", "fits": True}, {"engine_id": "ghost", "reason": "z", "fits": True}]}
    good = {"ranking": [{"engine_id": "punnett-duel", "reason": "a", "fits": True}, {"engine_id": "duel", "reason": "b", "fits": False}]}
    model, client = llm(bad, good)
    assert [e["id"] for e in claude_ranking(model, scope, result)["engines"]] == ["punnett-duel", "duel"]
    feedback = client.requests[1]["messages"][-1]["content"]
    assert "ghost" in feedback and "more than once" in feedback and "punnett-duel" in feedback
    model, _ = llm(bad, bad)
    with pytest.raises(GenerationError):
        claude_ranking(model, scope, result)


def test_claude_cant_fit_an_engine_the_scope_cant_supply(library):
    library.put_engine(SPRINT)
    scope = resolve_scope("10", INDEX)
    result = rank_engines(scope, library)
    wrong = {"ranking": [{"engine_id": "punnett-duel", "reason": "a", "fits": True}, {"engine_id": "duel", "reason": "b", "fits": False}, {"engine_id": "cycle-sprint", "reason": "c", "fits": True}]}
    right = {"ranking": [{"engine_id": "cycle-sprint", "reason": "c", "fits": True}, {"engine_id": "punnett-duel", "reason": "a", "fits": False}, {"engine_id": "duel", "reason": "b", "fits": False}]}
    model, client = llm(wrong, right)
    assert claude_ranking(model, scope, result)["engines"][0]["id"] == "cycle-sprint"
    assert "'punnett-duel' has a pre-score of 0" in client.requests[1]["messages"][-1]["content"]


# --------------------------------------------------------------------------- API


def make_client(tmp_path, *steps, pipeline=True):
    """The app with a fake Claude (or none), its library holding Punnett Duel."""
    fake = FakeClient(*steps)
    seed_example_game(open_library(tmp_path / "library", tmp_path / "db.sqlite"))
    app = create_app(db_path=tmp_path / "db.sqlite", library_root=tmp_path / "library", web_dist=tmp_path / "x", pipeline_llm=StructuredLLM(fake) if pipeline else None)
    return TestClient(app), fake


def test_suggest_needs_no_claude(tmp_path):
    client, _ = make_client(tmp_path, pipeline=False)
    body = client.post("/api/instructor/suggest-engines", json={"query": "chapter 12"}).json()
    assert body["scope"]["kind"] == "chapter" and [s["number"] for s in body["scope"]["sections"]] == ["12.1", "12.2", "12.3"]
    assert body["engines"][0]["id"] == "punnett-duel" and body["claude"] is None
    refused = client.post("/api/instructor/suggest-engines", json={"query": "12.2", "claude": True})
    assert refused.status_code == 503


def test_suggest_asks_claude_by_default_and_refuses_bad_queries(tmp_path):
    client, fake = make_client(tmp_path, {"ranking": [{"engine_id": "punnett-duel", "reason": "Every pattern.", "fits": True}]})
    body = client.post("/api/instructor/suggest-engines", json={"query": "12.2"}).json()
    assert body["engines"][0]["claude_reason"] == "Every pattern." and body["engines"][0]["claude_fits"] and body["claude"]["new_game"] is None
    skipped = client.post("/api/instructor/suggest-engines", json={"query": "12.2", "claude": False}).json()
    assert skipped["claude"] is None and len(fake.requests) == 1
    bad = client.post("/api/instructor/suggest-engines", json={"query": "quantum"})
    assert bad.status_code == 400 and "quantum" in bad.json()["detail"]["message"]


# --------------------------------------------------------------------------- research when nothing fits


FOUND = ["https://example.edu/genetics-games-study", "https://example.org/deckbuilders"]


def searching(document, urls=FOUND, stop="end_turn", searches=2):
    """A response that ran web searches (returning `urls`) and then wrote `document`."""
    text = document if isinstance(document, str) else json.dumps(document)
    results = NS(type="web_search_tool_result", tool_use_id="s1", content=[NS(type="web_search_result", url=u, title="t") for u in urls])
    usage = NS(input_tokens=1000, output_tokens=500, cache_read_input_tokens=0, cache_creation_input_tokens=0, server_tool_use=NS(web_search_requests=searches))
    blocks = [NS(type="server_tool_use", id="s1", name="web_search", input={"query": "genetics games"}), results]
    if text:
        blocks.append(NS(type="text", text=text, citations=None))
    return NS(content=blocks, stop_reason=stop, usage=usage)


OBJECTIVE = "Explain sex linkage"  # TINY's 2.1 objective


SCREEN = {
    "layout": "The table fills the left; a side panel on the right holds the chosen card and its choices.",
    "board": "A card table with the student's hand, the market row, and both decks.",
    "pieces": "Cards with the term on top; a card still to be answered is faded, a bought one is crossed.",
    "interaction": "Click a card in the hand to choose it; the answer choices and Pass are buttons.",
    "focus": "Only the chosen card and its choices show in the side panel.",
    "encoding": "One color per concept, each with its label in the legend; right is green, wrong is red.",
}


def design(genre="deck-building card game", calculators=("codominance",), sources=(FOUND[0],), kinds=("definition",), objectives=(OBJECTIVE,), **extra):
    return {
        "genre": genre,
        "name": f"{genre.title()} Genes",
        "description": "Each round the student draws three cards and must answer one before playing it: a term's meaning or a cross's outcome; "
        "correct answers add the card to their deck. The rival buys the cards the student misses and explains them by quoting the textbook. "
        "Points come from completed sets; after 10 rounds the higher score wins.",
        "content": {"fact_kinds": list(kinds), "calculators": list(calculators)},
        "answers": "Each card names a fact; the answer is the fact's meaning field and the wrong choices are other facts' meanings.",
        "objectives": list(objectives),
        "ui": "A hand of three cards, the four answer choices of the chosen card, and both scores.",
        "screen": dict(SCREEN),
        "why": "Deck-building rewards repeated retrieval, which practices the vocabulary.",
        "inspirations": ["Dominion"],
        "sources": [{"title": "Study", "url": u} for u in sources],
        **extra,
    }


def test_scores_say_whether_any_engine_fits(library):
    blood = rank_engines(resolve_scope("2", TINY), library)
    assert blood["fits"] and blood["fit_score"] == FIT_SCORE and [e["fits"] for e in blood["engines"]] == [True, False]
    bare = Library(library.root.parent / "bare", library.root.parent / "bare.sqlite")
    bare.put_engine({"engine_id": "lonely", "name": "Lonely"})
    assert rank_engines(resolve_scope("2", TINY), bare)["fits"] is False


def test_paused_turns_are_resumed_and_searches_counted():
    model, client = llm(searching("", stop="pause_turn"), searching({"proposals": [design()]}))
    collected = []
    done = model.generate(system="s", prompt="p", schema={"type": "object"}, check=lambda d: [], tools=[{"type": "web_search_20260209", "name": "web_search"}], structured=False, on_response=collected.append)
    assert done.data["proposals"][0]["genre"] == "deck-building card game" and len(collected) == 2
    assert done.usage["web_search_requests"] == 4 and done.usage["input_tokens"] == 2000
    second = client.requests[1]
    assert second["tools"][0]["type"] == "web_search_20260209" and "output_config" in second and "format" not in second["output_config"]
    assert second["messages"][-1]["role"] == "assistant" and len(second["messages"]) == 2  # resumed as is, no "continue" message


def test_research_returns_checked_briefs(library):
    scope = resolve_scope("2", TINY)
    ranking = rank_engines(scope, library)
    good = {"proposals": [design(objectives=("explain  sex linkage.",)), design("worker-placement board game", ("x_linked", "multiple_alleles"), (FOUND[1],), kinds=())]}
    model, client = llm(searching(good))
    found = research_new_game(model, scope, ranking)
    assert [p["genre"] for p in found.proposals] == ["deck-building card game", "worker-placement board game"]
    assert found.proposals[0]["objectives"] == [OBJECTIVE]  # the book's exact wording
    assert found.to_dict()["searches"] == 2 and set(found.searched) == set(FOUND)
    request = client.requests[0]
    assert request["tools"] == [{"type": "web_search_20260209", "name": "web_search", "max_uses": 8}]
    assert "Chapter 2: Heredity" in request["messages"][0]["content"] and "Claim crosses before the rival does." in request["messages"][0]["content"]
    system = request["system"][0]["text"]
    assert "x_linked" in system and "test_cross" not in system and "cause_effect: cause, effect" in system  # the scope's calculators and every fact kind


def test_research_rejects_invented_sources_and_unbuildable_briefs(library):
    scope = resolve_scope("2", TINY)
    ranking = rank_engines(scope, library)
    bad = {"proposals": [design(sources=("https://made-up.example/paper",)), design(calculators=("test_cross", "epistasis"), objectives=("Win the game",)), design("puzzle", calculators=(), kinds=())]}
    model, client = llm(searching(bad), searching({"proposals": [design()]}))
    assert len(research_new_game(model, scope, ranking).proposals) == 1
    feedback = client.requests[1]["messages"][-1]["content"]
    assert "made-up.example" in feedback and "epistasis" in feedback and "doesn't need: ['test_cross']" in feedback and "different genre" in feedback
    assert "'Win the game'" in feedback and "names no fact kinds and no calculators" in feedback
    model, _ = llm(searching(bad), searching(bad))
    with pytest.raises(GenerationError):
        research_new_game(model, scope, ranking)


def test_research_for_a_chapter_with_no_calculator(library):
    scope = resolve_scope("10.2", INDEX)
    ranking = rank_engines(scope, library)
    objective = scope.sections[0]["learning_objectives"][1]
    model, client = llm(searching({"proposals": [design(calculators=("codominance",), objectives=(objective,))]}), searching({"proposals": [design(calculators=(), kinds=("ordering", "definition"), objectives=(objective,))]}))
    found = research_new_game(model, scope, ranking)
    assert found.proposals[0]["content"] == {"fact_kinds": ["ordering", "definition"], "calculators": []}
    assert "use facts only" in client.requests[0]["system"][0]["text"] and "it needs none" in client.requests[1]["messages"][-1]["content"]


def test_brief_fact_kinds_match_the_facts_module():
    assert BRIEF_SCHEMA["properties"]["proposals"]["items"]["properties"]["content"]["properties"]["fact_kinds"]["items"]["enum"] == sorted(KINDS)
    request_schema = json.loads((ROOT / "core/schema/generation-request.schema.json").read_text(encoding="utf-8"))
    assert sorted(request_schema["$defs"]["brief"]["properties"]["content"]["properties"]["fact_kinds"]["items"]["enum"]) == sorted(KINDS)


def test_searched_urls_ignore_the_models_own_text():
    response = NS(content=[NS(type="text", text="see https://invented.example", citations=[NS(type="web_search_result_location", url="https://cited.example", title="c")]),
                           NS(type="code_execution_tool_result", content=NS(stdout="1. https://filtered.example/page, 2."))])
    assert searched_urls(response) == ["https://cited.example", "https://filtered.example/page"]


def test_research_endpoint(tmp_path):
    objective = next(s for s in INDEX["sections"] if s["number"] == "12.3")["learning_objectives"][0]
    client, fake = make_client(tmp_path, searching({"proposals": [design("tile-laying puzzle game", (), objectives=(objective,))]}))
    job = research_job(client, "12.3")
    assert job["status"] == "done" and job["label"].startswith("§12.3") and job["error"] is None
    body = job["research"]
    assert body["scope"]["label"].startswith("§12.3") and body["proposals"][0]["genre"] == "tile-laying puzzle game" and body["searches"] == 2
    assert body["proposals"][0]["content"]["fact_kinds"] == ["definition"] and body["proposals"][0]["ui"]
    offline, _ = make_client(tmp_path / "off", pipeline=False)
    assert offline.post("/api/instructor/research-game", json={"query": "12.3"}).status_code == 503
    assert offline.get(f"/api/instructor/research-game/{job['id']}").status_code == 503
    missing = client.get("/api/instructor/research-game/nope")
    assert missing.status_code == 404 and "restarts" in missing.json()["detail"]["message"]
    assert client.post("/api/instructor/research-game", json={"query": "99.9"}).status_code == 400


def poll(client, path, timeout=20.0):
    """GET a job until it's no longer working."""
    deadline = time.monotonic() + timeout
    while (job := client.get(path).json())["status"] == "working":
        assert time.monotonic() < deadline, f"{path} still working after {timeout}s"
        time.sleep(0.02)
    return job


def research_job(client, query, timeout=20.0):
    """Start research and poll it, as the Generate page does, until it's done or failed."""
    job = client.post("/api/instructor/research-game", json={"query": query}).json()
    deadline = time.monotonic() + timeout
    while job["status"] == "working":
        assert time.monotonic() < deadline, f"research for {query} still working after {timeout}s"
        time.sleep(0.02)
        job = client.get(f"/api/instructor/research-game/{job['id']}").json()
    return job


def test_research_that_fails_its_checks_fails_the_job(tmp_path):
    bad = searching({"proposals": []})
    client, fake = make_client(tmp_path, bad, bad)
    job = research_job(client, "12.3")
    assert job["status"] == "failed" and job["research"] is None
    assert job["error"]["message"] and job["error"]["issues"] and len(fake.requests) == 2


def test_research_already_running_for_the_same_sections_is_joined(tmp_path, monkeypatch):
    from server import instructor
    from test_pipeline_api import SlowClient

    monkeypatch.setattr(instructor, "RESEARCH_WAIT", 0.05)
    objective = next(s for s in INDEX["sections"] if s["number"] == "12.3")["learning_objectives"][0]
    fake = SlowClient(searching({"proposals": [design("tile-laying puzzle game", (), objectives=(objective,))]}))
    client = TestClient(create_app(db_path=tmp_path / "db.sqlite", web_dist=tmp_path / "x", pipeline_llm=StructuredLLM(fake)))
    first = client.post("/api/instructor/research-game", json={"query": "12.3"}).json()
    assert first["status"] == "working" and first["research"] is None
    assert client.post("/api/instructor/research-game", json={"query": "section 12.3"}).json()["id"] == first["id"]
    fake.release.set()
    done = poll(client, f"/api/instructor/research-game/{first['id']}")
    assert done["status"] == "done" and len(fake.requests) == 1


def test_ranking_and_research_read_a_previewed_section_s_concept_map(tmp_path):
    concepts = json.loads(Path("packs/concepts/bio2e-10-2.concepts.json").read_text(encoding="utf-8"))
    objective = concepts["learning_objectives"][0]
    client, fake = make_client(tmp_path, concepts, searching({"proposals": [design("tile-laying puzzle game", (), objectives=(objective,))]}))
    rank = lambda: client.post("/api/instructor/suggest-engines", json={"query": "10.2", "claude": False}).json()["scope"]["sections"][0]
    before = rank()
    from test_pipeline_api import preview

    assert preview(client, "10.2")["status"] == "done"
    after = rank()
    assert after["source"] == "concept map" and after["facts"] == len(concepts["facts"])
    assert before["source"] != "concept map" or before["facts"] == after["facts"]
    job = research_job(client, "10.2")
    assert job["research"]["scope"]["sections"][0]["source"] == "concept map"
    assert "exact (concept map)" in json.dumps(fake.requests[-1]["messages"])


def test_a_researched_design_must_decide_its_screen():
    from jsonschema import Draft202012Validator

    from core.pipeline.game_research import SCHEMA, SCREEN_FIELDS

    assert list(Draft202012Validator(SCHEMA).iter_errors({"proposals": [design()]})) == []
    missing = design()
    del missing["screen"]
    assert any("screen" in e.message for e in Draft202012Validator(SCHEMA).iter_errors({"proposals": [missing]}))
    thin = design(screen={**SCREEN, "pieces": "Cards."})
    assert list(Draft202012Validator(SCHEMA).iter_errors({"proposals": [thin]}))
    assert set(SCREEN) == set(SCREEN_FIELDS)

