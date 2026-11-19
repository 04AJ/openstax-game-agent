"""Engine generation and the generated-engine pack builder, with a fake Anthropic client."""

import copy
import json
from pathlib import Path

import pytest

from core.pipeline import GenerationError, StructuredLLM
from core.pipeline.builders import BuildError, get_builder
from core.pipeline.engine_gen import generate_engine, slugify

from test_sandbox import CONCEPTS, EXAMPLE, EXTRACT, PACK  # tests/sandbox is on sys.path (rootdir-relative)

ROOT = Path(__file__).resolve().parents[2]
sys_path_fake = ROOT / "tests/pipeline"


def fake_client(*steps):
    import sys

    sys.path.insert(0, str(sys_path_fake))
    from test_pipeline import FakeClient  # the shared fake from the pipeline tests

    return FakeClient(*steps)


ENGINE_PY = (EXAMPLE / "engine.py").read_text(encoding="utf-8")
SCHEMA = json.loads((EXAMPLE / "pack.schema.json").read_text(encoding="utf-8"))
UI = "export default function Game({ view }: { view: any }) {\n  return <pre>{JSON.stringify(view.state, null, 2)}</pre>;\n}\n" + "// " + "x" * 80 + "\n"


MANIFEST = json.loads((EXAMPLE / "manifest.json").read_text(encoding="utf-8"))


def document(**changes):
    doc = {
        "score_field": "score",
        "engine_py": ENGINE_PY,
        "pack_schema": SCHEMA,
        "example_pack": copy.deepcopy(PACK),
        "ui_game_tsx": UI,
        "how_to_play": copy.deepcopy(MANIFEST["how_to_play"]),
        "tips": dict(MANIFEST["tips"]),
        "move_names": dict(MANIFEST["move_names"]),
        "gameplay_loop": MANIFEST["gameplay_loop"],
        "win_condition": MANIFEST["win_condition"],
    }
    doc.update(changes)
    return doc


def request(**extra):
    return {
        "schema_version": "0.1",
        "section": "12.2",
        "engine": {"new": {"name": "Cross Duel", "description": "Pick a cross and predict a phenotype's probability."}},
        "game_id": "cross-duel-12-2",
        "title": "Cross Duel",
        **extra,
    }


def generate(*steps, ui_builder=None, **request_extra):
    client = fake_client(*steps)
    result = generate_engine(StructuredLLM(client), request(**request_extra), CONCEPTS, EXTRACT, "cross-duel", ui_builder=ui_builder)
    return result, client


# --------------------------------------------------------------------------- generate_engine


def test_generated_engine_passes_the_gates_and_returns_its_files():
    result, client = generate(document())
    assert result.engine_id == "cross-duel" and result.report.passed and len(result.attempts) == 1
    assert set(result.files) == {"engine.py", "pack.schema.json", "example-pack.json", "ui/Game.tsx"}
    assert result.manifest["engine_id"] == "cross-duel" and result.manifest["name"] == "Cross Duel" and not result.manifest["builtin"]
    pack = result.pack
    assert pack["game"] == "cross-duel" and pack["pack_id"] == "cross-duel/cross-duel-12-2" and pack["title"] == "Cross Duel"
    assert json.loads(result.files["example-pack.json"])["game"] == "cross-duel"
    sent = client.requests[0]
    assert "class Game(BaseGame)" in sent["system"][1]["text"]  # the reference engine
    assert "Pick a cross and predict" in sent["messages"][0]["content"]


def test_a_broken_engine_is_sent_back_with_the_gate_problems():
    broken = document(engine_py=ENGINE_PY.replace("class Game(BaseGame):", "class Game(BaseGame)"))
    result, client = generate(broken, document())
    assert len(result.attempts) == 2 and "could not be loaded" in result.attempts[0].issues[0]
    assert "SyntaxError" in client.requests[1]["messages"][-1]["content"]


def test_engines_must_use_core_genetics_and_no_network():
    lazy = document(engine_py=ENGINE_PY.replace("from core.genetics import ADAPTERS, GeneticsError, load_gene, run", "ADAPTERS = {}"))
    sneaky = document(engine_py="import socket\n" + ENGINE_PY)
    with pytest.raises(GenerationError) as err:
        generate(lazy, sneaky, lazy)
    issues = [i for a in err.value.attempts for i in a.issues]
    assert any("core.genetics" in i for i in issues) and any("must not use socket" in i for i in issues)


def test_example_pack_must_use_selected_concepts():
    with pytest.raises(GenerationError) as err:
        generate(document(), document(), document(), concepts=["monohybrid-cross", "codominance"])
    assert any("not selected" in i and "incomplete-dominance" in i for i in err.value.attempts[0].issues)


def test_missing_fields_are_reported():
    model_reply = {k: v for k, v in document().items() if k != "ui_game_tsx"}
    result, _ = generate(model_reply, document())
    assert any("ui_game_tsx" in i for i in result.attempts[0].issues)


def test_ui_build_problems_are_sent_back():
    calls = []

    def ui_builder(engine_dir):
        calls.append((engine_dir / "ui/Game.tsx").read_text(encoding="utf-8"))
        return ["Expected ')' at line 2"] if len(calls) == 1 else []

    result, client = generate(document(), document(), ui_builder=ui_builder)
    assert len(calls) == 2 and len(result.attempts) == 2
    assert "ui/Game.tsx: Expected ')'" in client.requests[1]["messages"][-1]["content"]


def test_slugify():
    assert slugify("Gene Poker!") == "gene-poker" and slugify("  ") == "engine"


# --------------------------------------------------------------------------- generated-engine pack builder


def pack_request(**extra):
    return {"schema_version": "0.1", "section": "12.2", "engine": {"existing": "punnett-duel"}, "game_id": "duel-two", "title": "Duel Two", **extra}


def test_generated_builder_writes_a_validated_pack_for_the_engine():
    client = fake_client(copy.deepcopy(PACK))
    built = get_builder("punnett-duel", generated=True)(StructuredLLM(client), CONCEPTS, EXTRACT, pack_request(), engine_dir=EXAMPLE)
    assert built.pack["pack_id"] == "punnett-duel/duel-two" and built.pack["title"] == "Duel Two"
    assert "def validate_pack" in client.requests[0]["system"][1]["text"]


def test_generated_builder_retries_engine_validation_failures():
    bad = copy.deepcopy(PACK)
    bad["challenges"][0]["gene"] = "nope"
    client = fake_client(bad, copy.deepcopy(PACK))
    built = get_builder("punnett-duel", generated=True)(StructuredLLM(client), CONCEPTS, EXTRACT, pack_request(), engine_dir=EXAMPLE)
    assert len(built.attempts) == 2 and any("unknown gene 'nope'" in i for i in built.attempts[0].issues)


def test_generated_builder_needs_teachable_concepts_and_an_engine():
    builder = get_builder("punnett-duel", generated=True)
    bare = {**CONCEPTS, "facts": [f for f in CONCEPTS["facts"] if f["concept"] != "pedigree-analysis"]}  # no facts, no calculator
    with pytest.raises(BuildError, match="none of the selected concepts has textbook facts or a calculator"):
        builder(StructuredLLM(fake_client()), bare, EXTRACT, pack_request(concepts=["pedigree-analysis"]), engine_dir=EXAMPLE)
    with pytest.raises(BuildError, match="needs the engine's directory"):
        builder(StructuredLLM(fake_client()), CONCEPTS, EXTRACT, pack_request())
