"""Pipeline stages with a fake Anthropic client: schemas, retries, the concept map, the pack builder, and runs."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from core.pipeline import BuildError, GenerationError, RequestError, Runner, StructuredLLM, api_schema, build_concept_map, build_generated_pack
from core.pipeline.extract import ExtractStageError, extract_section
from core.schema import load_schema
from games.builtins import open_library
from conftest import SCREEN_DESIGN, seed_example_game  # tests/ is on sys.path (its conftest.py)

ROOT = Path(__file__).resolve().parents[2]
GOLD_CONCEPTS = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))
GOLD_CELL_CYCLE = json.loads((ROOT / "packs/concepts/bio2e-10-2.concepts.json").read_text(encoding="utf-8"))
EXTRACT = extract_section("12.2", fetch=False)
DUEL = ROOT / "games/examples/punnett_duel"  # a reference engine for §12.2: its answers come from the genetics calculator
DUEL_PACK = json.loads((DUEL / "example-pack.json").read_text(encoding="utf-8"))


class Stream:
    def __init__(self, message):
        self.message = message

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return self.message


class FakeClient:
    """Stands in for anthropic.Anthropic. Each step is a document (dict or str), a prebuilt
    response, or an exception. client.beta.messages.stream(**kwargs) returns the next one."""

    def __init__(self, *steps):
        self.steps = list(steps)
        self.requests = []
        self.beta = NS(messages=NS(stream=self.stream))

    def stream(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        if not hasattr(step, "content"):
            step = reply(step)
        return Stream(step)


def reply(document, stop_reason="end_turn"):
    text = document if isinstance(document, str) else json.dumps(document)
    usage = NS(input_tokens=100, output_tokens=50, cache_read_input_tokens=80, cache_creation_input_tokens=0)
    return NS(content=[NS(type="thinking", thinking=""), NS(type="text", text=text)], stop_reason=stop_reason, usage=usage)


def llm(*steps):
    client = FakeClient(*steps)
    return StructuredLLM(client), client


def request(**extra):
    return {"schema_version": "0.1", "section": "12.2", "engine": {"existing": "punnett-duel"}, "game_id": "demo", "title": "Demo", **extra}


# --------------------------------------------------------------------------- structured-output schemas


# The same shapes the concept map schema uses: a $defs object extended through allOf, a
# nullable string, and keywords the API rejects. Each rule below came from a live 400.
EXTENDED = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "x",
    "type": "object",
    "required": ["check"],
    "properties": {
        "check": {"$ref": "#/$defs/check"},
        "adapter": {"type": ["string", "null"], "description": "nullable"},
        "ids": {"type": "array", "minItems": 1, "uniqueItems": True, "items": {"type": "string", "pattern": "^[a-z]+$"}},
    },
    "$defs": {
        "inputs": {"type": "object", "additionalProperties": False, "required": ["gene"], "properties": {"gene": {"type": "string", "minLength": 1}}},
        "check": {
            "allOf": [{"$ref": "#/$defs/inputs"}],
            "type": "object",
            "unevaluatedProperties": False,
            "required": ["passage"],
            "properties": {"passage": {"type": "string"}},
        },
    },
}


def nodes(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from nodes(value)
    elif isinstance(node, list):
        for value in node:
            yield from nodes(value)


def test_unsupported_keywords_are_left_out():
    text = json.dumps(api_schema(EXTENDED))
    for keyword in ("minItems", "uniqueItems", "pattern", "minLength", "title", "$schema", "unevaluatedProperties", "allOf"):
        assert f'"{keyword}"' not in text


def test_refs_never_sit_beside_other_keys():
    reduced = api_schema(EXTENDED)
    assert all(set(n) == {"$ref"} for n in nodes(reduced) if "$ref" in n)
    check = reduced["$defs"]["check"]
    assert set(check["properties"]) == {"gene", "passage"} and set(check["required"]) == {"gene", "passage"}


def test_union_types_become_any_of():
    assert api_schema(EXTENDED)["properties"]["adapter"] == {"description": "nullable", "anyOf": [{"type": "string"}, {"type": "null"}]}


@pytest.mark.parametrize(
    "free_form",
    [
        {},  # any value
        {"type": "object", "minProperties": 1},  # any object
        {"type": "object", "additionalProperties": {"type": "string"}},  # a map
    ],
)
def test_free_form_values_cannot_be_expressed(free_form):
    assert api_schema({"type": "object", "properties": {"x": free_form}}) is None


def test_real_schemas_fall_back_to_json_in_text():
    assert api_schema(load_schema("concepts")) is None  # textbook checks and signatures hold adapter outputs
    duel_schema = json.loads((DUEL / "pack.schema.json").read_text(encoding="utf-8"))
    assert api_schema(duel_schema) is None  # genes and phenotypes are maps


def test_api_errors_become_generation_errors():
    model, _ = llm(RuntimeError("400 bad request"))
    with pytest.raises(GenerationError, match="Claude API request failed: RuntimeError: 400 bad request"):
        model.generate(system="sys", prompt="go", schema=SCHEMA, check=positive)


def test_every_object_gets_additional_properties_false():
    reduced = api_schema({"type": "object", "properties": {"a": {"type": "object", "properties": {"b": {"type": "string"}}}}})
    assert reduced["additionalProperties"] is False and reduced["properties"]["a"]["additionalProperties"] is False
    assert api_schema({"oneOf": [{"type": "string"}]}) == {"anyOf": [{"type": "string"}]}


# --------------------------------------------------------------------------- generate


SCHEMA = {"type": "object", "required": ["n"], "properties": {"n": {"type": "integer"}}}


def positive(data):
    return [] if data.get("n", 0) > 0 else ["n must be positive"]


def test_generate_sends_structured_output_and_effort():
    model, client = llm({"n": 1})
    result = model.generate(system="sys", prompt="go", schema=SCHEMA, check=positive)
    sent = client.requests[0]
    assert result.data == {"n": 1} and result.structured and len(result.attempts) == 1
    assert sent["model"] == "claude-opus-5-5" and sent["output_config"]["effort"] == "high"
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["fallbacks"] == "default" and sent["betas"] == ["server-side-fallback-2026-07-01"]
    assert sent["system"][-1]["cache_control"] == {"type": "ephemeral"}
    assert result.usage["output_tokens"] == 50


def test_generate_retries_with_the_problems():
    model, client = llm({"n": -1}, "not json at all", {"n": 2})
    result = model.generate(system="sys", prompt="go", schema=SCHEMA, check=positive)
    assert result.data == {"n": 2} and [a.issues for a in result.attempts][:2] == [["n must be positive"], ["the response did not contain a JSON object"]]
    feedback = client.requests[1]["messages"][-1]["content"]
    assert "n must be positive" in feedback and client.requests[1]["messages"][-2]["role"] == "assistant"
    assert len(client.requests[2]["messages"]) == 5  # prompt + two rounds of (answer, feedback)


def test_generate_gives_up_after_the_last_retry():
    model, _ = llm({"n": -1}, {"n": -2}, {"n": -3})
    with pytest.raises(GenerationError, match="n must be positive") as err:
        model.generate(system="sys", prompt="go", schema=SCHEMA, check=positive)
    assert len(err.value.attempts) == 3


def test_refusal_stops_at_once():
    model, client = llm(reply({"n": 1}, stop_reason="refusal"), {"n": 1})
    with pytest.raises(GenerationError, match="declined"):
        model.generate(system="sys", prompt="go", schema=SCHEMA, check=positive)
    assert len(client.requests) == 1


def test_truncated_output_is_retried():
    model, _ = llm(reply('{"n": 1', stop_reason="max_tokens"), {"n": 3})
    result = model.generate(system="sys", prompt="go", schema=SCHEMA, check=positive)
    assert "token limit" in result.attempts[0].issues[0] and result.data == {"n": 3}


def test_unexpressible_schema_asks_for_json_in_text():
    model, client = llm("```json\n{\"m\": {\"x\": 1}}\n```")
    schema = {"type": "object", "properties": {"m": {"type": "object", "additionalProperties": {"type": "integer"}}}}
    result = model.generate(system="sys", prompt="go", schema=schema, check=lambda d: [])
    assert result.data == {"m": {"x": 1}} and not result.structured
    assert "format" not in client.requests[0]["output_config"]
    assert "only the JSON document" in client.requests[0]["system"][-1]["text"]


# --------------------------------------------------------------------------- extract stage


def test_cached_extract_needs_no_network():
    assert EXTRACT["section"]["number"] == "12.2" and len(EXTRACT["passages"]) == 81
    assert extract_section("12.2", ref=EXTRACT["source"]["commit"], fetch=False) == EXTRACT


def test_extract_errors():
    with pytest.raises(ExtractStageError, match="must look like"):
        extract_section("twelve")
    with pytest.raises(ExtractStageError, match="no cached extract"):
        extract_section("12.2", ref="0" * 40, fetch=False)


# --------------------------------------------------------------------------- concept map stage


def test_concept_map_fills_extract_facts_and_validates():
    from_model = copy.deepcopy(GOLD_CONCEPTS)
    from_model["section"] = {"number": "99.9", "title": "wrong"}  # overwritten from the extract
    model, client = llm(from_model)
    result = build_concept_map(model, EXTRACT)
    assert result.concepts["section"] == {"number": "12.2", "title": "Characteristics and Traits"}
    assert result.concepts["source"] == {"extract": "extract.json", "commit": EXTRACT["source"]["commit"]}
    assert result.concepts["license"] == GOLD_CONCEPTS["license"]
    assert result.concepts["schema_version"] == "0.3" and len(result.concepts["facts"]) == len(GOLD_CONCEPTS["facts"])
    assert [w for w in result.warnings if not w.startswith("WARNING facts:")] == []  # every concept has a fact or an adapter, every body paragraph is cited
    prompt = client.requests[0]["messages"][0]["content"]
    assert 'id="fs-id1871522"' in prompt and "monohybrid_cross" in client.requests[0]["system"][1]["text"]


def test_concept_map_for_a_section_with_no_calculator():
    """§10.2 (the cell cycle) maps through facts alone, with both golden maps as examples."""
    extract = extract_section("10.2", fetch=False)
    model, client = llm(GOLD_CELL_CYCLE)
    result = build_concept_map(model, extract)
    assert result.concepts["section"] == {"number": "10.2", "title": "The Cell Cycle"}
    assert [w for w in result.warnings if not w.startswith("WARNING facts:")] == []
    assert not any(c.get("adapter") for c in result.concepts["concepts"]) and len(result.concepts["facts"]) == 49
    system = client.requests[0]["system"]
    assert "The textbook is the ground truth" in system[0]["text"] and "ordering" in system[0]["text"]
    assert '<example_concept_map section="10.2">' in system[1]["text"] and '<example_concept_map section="12.2">' in system[1]["text"]
    assert "<calculators>" in system[1]["text"]


def test_concept_map_with_a_bad_passage_id_is_retried():
    bad = copy.deepcopy(GOLD_CONCEPTS)
    bad["concepts"][0]["passages"] = ["fs-made-up"]
    model, client = llm(bad, GOLD_CONCEPTS)
    result = build_concept_map(model, EXTRACT)
    assert "fs-made-up" in " ".join(result.attempts[0].issues) and len(result.attempts) == 2
    assert "fs-made-up" in client.requests[1]["messages"][-1]["content"]


def test_concept_map_with_a_wrong_textbook_claim_fails():
    wrong = copy.deepcopy(GOLD_CONCEPTS)
    check = next(c for c in wrong["concepts"] if c.get("textbook_checks"))["textbook_checks"][0]
    check["expect"] = {"genotypes": {"Y/y": "1/2"}}  # Y/Y x y/y gives all Y/y; the adapter reruns it
    model, _ = llm(wrong, wrong, wrong)
    with pytest.raises(GenerationError) as err:
        build_concept_map(model, EXTRACT)
    issues = " ".join(err.value.attempts[-1].issues)
    assert "schema" not in issues and "textbook_checks" in issues


# --------------------------------------------------------------------------- pack builders


def concepts_for_run():
    data = copy.deepcopy(GOLD_CONCEPTS)
    data["source"]["extract"] = "extract.json"
    return data


def test_builder_fills_the_envelope_and_runs_the_engine_s_gates():
    model, client = llm(copy.deepcopy(DUEL_PACK))
    theme = {"species_name": "reefling", "species_description": "A fictional reef fish."}
    built = build_generated_pack(model, concepts_for_run(), EXTRACT, request(theme=theme), engine_dir=DUEL)
    pack = built.pack
    assert pack["pack_id"] == "punnett-duel/demo" and pack["game"] == "punnett-duel" and pack["title"] == "Demo" and pack["concepts"] == "concepts.json"
    assert pack["source"]["extract"] == "extract.json" and "this pack" in pack["license"]["attribution"]
    assert len(built.attempts) == 1 and built.attempts[0].issues == []
    assert "reefling" in client.requests[0]["messages"][0]["content"]


def test_builder_rejects_unselected_concepts():
    selected = ["incomplete-dominance", "codominance"]  # the example pack also uses monohybrid-cross
    model, client = llm(DUEL_PACK, DUEL_PACK, DUEL_PACK)
    with pytest.raises(GenerationError) as err:
        build_generated_pack(model, concepts_for_run(), EXTRACT, request(concepts=selected), engine_dir=DUEL)
    assert any("not selected" in i for i in err.value.attempts[0].issues)
    assert str(selected) in client.requests[0]["messages"][0]["content"]


def test_builder_needs_teachable_concepts_and_the_engine():
    model, client = llm()
    with pytest.raises(BuildError, match="none of the selected concepts"):
        build_generated_pack(model, concepts_for_run(), EXTRACT, request(concepts=["nope"]), engine_dir=DUEL)
    with pytest.raises(BuildError, match="needs the engine's directory"):
        build_generated_pack(model, concepts_for_run(), EXTRACT, request())
    assert client.requests == []  # no model call is wasted


# --------------------------------------------------------------------------- runner


@pytest.fixture
def make_runner(tmp_path):
    def make(*steps):
        library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
        seed_example_game(library)  # Punnett Duel, the engine the requests build for
        model, client = llm(*steps)
        runner = Runner(library, model, tmp_path / "runs", tmp_path / "db.sqlite", extract=lambda s, r=None: extract_section(s, r, fetch=False))
        return runner, library, client

    return make


def test_run_saves_drafts_and_a_report(make_runner, tmp_path):
    runner, library, _ = make_runner(GOLD_CONCEPTS, DUEL_PACK)
    run = runner.submit(request())
    assert run["status"] == "succeeded" and run["error"] is None
    assert [s["name"] for s in run["report"]["stages"]] == ["extract", "concepts", "pack", "save"]
    assert run["report"]["outputs"] == {"pack": {"id": "demo", "version": 1}, "game": {"id": "demo", "version": 1}}
    assert library.get("games", "demo").status == "draft" and library.get("packs", "demo").status == "draft"
    parts = library.resolve_game("demo")
    assert parts["settings"].id == "default" and parts["engine"].id == "punnett-duel"
    folder = tmp_path / "runs" / run["id"]
    assert {p.name for p in folder.iterdir()} == {"request.json", "extract.json", "concepts.json", "pack.json", "report.json"}
    assert runner.list()[0]["id"] == run["id"]
    concepts = run["report"]["stages"][1]["detail"]
    assert concepts["facts"] == 40 and len(concepts["teachable"]) == 12 and len(concepts["computed"]) == 9


def test_failed_run_reports_the_stage_and_issues(make_runner):
    bad = copy.deepcopy(GOLD_CONCEPTS)
    bad["concepts"][0]["passages"] = ["fs-made-up"]
    runner, library, _ = make_runner(bad, bad, bad)
    run = runner.submit(request())
    assert run["status"] == "failed" and run["stage"] == "concepts" and "no valid document" in run["error"]
    failed = run["report"]["stages"][-1]
    assert failed["name"] == "concepts" and any("fs-made-up" in i for i in failed["issues"]) and len(failed["attempts"]) == 3
    assert failed["usage"]["output_tokens"] == 3 * 50  # failed attempts are billed, so they are counted
    assert not library.exists("packs", "demo")


def test_concept_map_is_cached_per_section(make_runner):
    runner, _, client = make_runner(GOLD_CONCEPTS, DUEL_PACK, DUEL_PACK)
    runner.submit(request())
    second = runner.submit(request(game_id="demo-two"))
    assert second["status"] == "succeeded"
    assert len(client.requests) == 3  # one concept map, two packs
    concepts = next(s for s in second["report"]["stages"] if s["name"] == "concepts")
    assert concepts["attempts"] == [] and concepts["usage"] == {} and concepts["detail"]["reused"] is True  # counted once, in the first run


def test_new_engine_that_never_passes_fails_at_the_engine_stage(make_runner, design_doc):
    steps = [{"title": "Goal", "body": "Win."}] * 2
    not_an_engine = {"score_field": "score", "engine_py": "x" * 300, "pack_schema": {}, "example_pack": {}, "ui_game_tsx": "y" * 200, "how_to_play": steps, "tips": {"pass": "Pass skips."}, "move_names": {"pass": "Pass"}, "gameplay_loop": "Pass.", "win_condition": "Win."}
    runner, library, _ = make_runner(GOLD_CONCEPTS, design_doc("12.2"), SCREEN_DESIGN, not_an_engine, not_an_engine, not_an_engine)
    run = runner.submit(request(engine={"new": {"name": "Gene Poker", "description": "Bet on offspring ratios."}}))
    assert run["status"] == "failed" and run["stage"] == "engine" and "no valid document" in run["error"]
    assert any("core.genetics" in i for i in run["report"]["stages"][-1]["issues"])
    assert not library.exists("engines", "gene-poker")


def test_bad_requests_create_no_run(make_runner):
    runner, _, _ = make_runner()
    with pytest.raises(RequestError):
        runner.submit({"section": "12.2"})
    with pytest.raises(RequestError):
        runner.submit(request(game_id="Not A Slug"))
    assert runner.list() == []


def test_a_run_for_an_engine_the_library_lacks_fails(make_runner):
    runner, library, _ = make_runner(GOLD_CONCEPTS)
    run = runner.submit(request(engine={"existing": "chess"}))
    assert run["status"] == "failed" and "chess" in run["error"]
    assert not library.exists("packs", "demo") and not library.exists("games", "demo")


def test_pairing_problems_fail_the_save_stage(make_runner):
    runner, _, _ = make_runner(GOLD_CONCEPTS, DUEL_PACK)
    run = runner.submit(request(settings={"id": "missing"}))
    assert run["status"] == "failed" and run["stage"] == "save"
