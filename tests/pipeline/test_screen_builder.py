"""The screen builder: a screen design for a game the instructor described themself, checked
for answers, scope, colors, and files; a researched brief's screen design is kept instead."""

import copy

from core.pipeline import GenerationError
from core.pipeline.engine_gen import brief_lines
from core.pipeline.game_research import SCREEN_FIELDS
from core.pipeline.runner import with_design
from core.pipeline.screen_builder import SYSTEM, build_screen, needs_screen, screen_problems

from conftest import SCREEN_DESIGN  # tests/ is on sys.path (its conftest.py)
from test_pipeline import GOLD_CONCEPTS, llm

REQUEST = {
    "schema_version": "0.1",
    "section": "12.2",
    "engine": {"new": {"name": "Pen Breeder", "description": "Each round the student opens a breeding pen and predicts the offspring."}},
    "concepts": ["genotype-phenotype", "test-cross"],
    "notes": "Keep it calm for first-years.",
    "game_id": "pen-breeder",
    "title": "Pen Breeder",
}


def test_a_good_design_passes_and_reaches_the_brief():
    model, client = llm(SCREEN_DESIGN)
    built = build_screen(model, REQUEST, GOLD_CONCEPTS, {"genre": "breeding puzzle"})
    assert built.screen == SCREEN_DESIGN and len(built.attempts) == 1 and built.usage
    prompt = client.requests[0]["messages"][0]["content"]
    assert "Pen Breeder" in prompt and "Keep it calm" in prompt and "- Genre: breeding puzzle" in prompt
    assert "- Test cross (computed by the" in prompt and "Codominance" not in prompt  # only the selected concepts
    assert all(f["quote"] not in prompt for f in GOLD_CONCEPTS["facts"])  # the concepts' kinds, never their facts
    assert "draw organisms only when" in SYSTEM.lower()
    lines = brief_lines({"screen": built.screen})
    assert [line.split(":")[0] for line in lines] == [f"- Screen {field}" for field in SCREEN_FIELDS]


def test_answers_scope_colors_and_files_are_sent_back():
    quote = next(f for f in GOLD_CONCEPTS["facts"] if f["id"] == "phenotype-definition")["quote"]
    bad = {**SCREEN_DESIGN, "pieces": f"Cards that say: {quote}.", "board": "A dihybrid grid on a #ff0000 background, drawn from board.png."}
    problems = screen_problems(bad, GOLD_CONCEPTS)
    assert any("repeat the textbook's words" in p and "screen design" in p for p in problems)
    assert any("'dihybrid'" in p and "outside this section" in p for p in problems)
    assert any("hex color" in p for p in problems) and any("names a file" in p for p in problems)
    assert screen_problems(SCREEN_DESIGN, GOLD_CONCEPTS) == []

    model, client = llm(bad, SCREEN_DESIGN)
    built = build_screen(model, REQUEST, GOLD_CONCEPTS)
    assert built.screen == SCREEN_DESIGN and len(built.attempts) == 2
    assert "hex color" in client.requests[1]["messages"][-1]["content"]  # the problems went back to the model


def test_a_design_that_never_passes_fails_the_stage():
    thin = {**SCREEN_DESIGN, "focus": "One."}
    model, _ = llm(thin, thin, thin)
    try:
        build_screen(model, REQUEST, GOLD_CONCEPTS)
    except GenerationError as err:
        assert len(err.attempts) == 3
    else:
        raise AssertionError("a design that never passed was accepted")


def test_only_a_brief_without_a_researched_screen_needs_one():
    assert needs_screen(None) and needs_screen({"genre": "card game"}) and not needs_screen({"screen": SCREEN_DESIGN})


def test_the_design_stage_keeps_a_researched_screen():
    researched = {"genre": "card game", "screen": copy.deepcopy(SCREEN_DESIGN), "sources": [{"title": "A", "url": "https://a.example"}]}
    designed = {"genre": "breeding puzzle", "levels": [], "sources": []}
    merged = with_design(researched, designed)
    assert merged["screen"] == SCREEN_DESIGN and merged["genre"] == "breeding puzzle"  # the design's gameplay, research's screen
    assert "screen" not in with_design(None, designed)
