"""Adapter registries, game designs, and games validate, and each kind of mistake is caught."""

from pathlib import Path

from core.validation import errors, validate_file
from core.validation.cli import main

ROOT = Path(__file__).resolve().parents[2]


def messages(issues):
    return "\n".join(str(i) for i in errors(issues))


def check(world, path):
    return validate_file(path, world.root)


# --------------------------------------------------------------------------- the skills' examples pass


def test_every_example_file_validates(world):
    for path in (world.concepts, world.registry, world.design, world.game):
        assert not errors(check(world, path)), (path, messages(check(world, path)))


def test_example_registry_passes_the_gate_against_the_full_golden_map():
    issues = validate_file(ROOT / "skills/adapter-writer/examples/registry.json", ROOT)
    assert not errors(issues), messages(issues)
    assert any("not yet approved" in i.message for i in issues)


def test_cli_validates_all_four_kinds(world, capsys):
    paths = [str(p) for p in (world.concepts, world.registry, world.design, world.game)]
    assert main([*paths, "--root", str(world.root)]) == 0
    assert capsys.readouterr().out.count(": ok (") == 4


# --------------------------------------------------------------------------- adapter gate


def test_concept_map_checks_run_through_registered_adapters(world):
    issues = check(world, world.concepts)
    assert not any("were not run" in i.message for i in issues)
    data = world.read(world.concepts)
    data["concepts"][0]["textbook_checks"][1]["expect"]["phenotype_ratio"] = [["red", 3], ["white", 1]]
    world.write(world.concepts, data)
    assert "adapter computes" in messages(check(world, world.concepts))


def test_adapter_that_disagrees_with_the_book_fails_the_gate(world):
    source = world.adapter.read_text(encoding="utf-8")
    world.adapter.write_text(source.replace('"CR/CW": "pink"', '"CR/CW": "red"'), encoding="utf-8")  # complete dominance
    assert "textbook says" in messages(check(world, world.registry))


def test_unsafe_adapter_fails_the_gate(world):
    world.adapter.write_text("import os\n" + world.adapter.read_text(encoding="utf-8"), encoding="utf-8")
    assert "import 'os' is not allowed" in messages(check(world, world.registry))


def test_adapter_with_no_textbook_checks_fails_the_gate(world):
    registry = world.read(world.registry)
    registry["adapters"][0]["used_by"] = [{"concept_map": "packs/concepts/bio2e-12-2.concepts.json", "concept": "haploid-inheritance"}]
    world.write(world.registry, registry)
    issues = messages(check(world, world.registry))
    assert "neither uses nor needs" in issues and "no textbook checks" in issues


def test_adapter_for_a_needs_adapter_concept_is_gated_before_the_concept_switches(world):
    data = world.read(world.concepts)
    concept = data["concepts"][0]
    concept.update(answer_source="facts", needs_adapter="incomplete_dominance", problem_templates=[])
    del concept["adapter"]
    concept["facts"] = [
        {"id": "pink-snapdragons", "claim": "Red and white snapdragons give pink offspring.", "passage": "fs-id1871522",
         "quote": "a cross between a homozygous parent with white flowers"}
    ]
    data["misconceptions"] = [m for m in data["misconceptions"] if "signature" not in m]
    world.write(world.concepts, data)
    assert not errors(check(world, world.concepts)), messages(check(world, world.concepts))
    assert not errors(check(world, world.registry)), messages(check(world, world.registry))


# --------------------------------------------------------------------------- designs


def test_design_below_the_selection_rule_is_caught(world):
    design = world.read(world.design)
    design["scores"]["reasoning_necessity"] = 1
    world.write(world.design, design)
    assert "both 2" in messages(check(world, world.design))


def test_design_level_with_another_concepts_fact_is_caught(world):
    design = world.read(world.design)
    design["levels"][2]["answer"]["facts"] = ["birds-females-heterogametic"]
    world.write(world.design, design)
    assert "is not a fact of concept 'haploid-inheritance'" in messages(check(world, world.design))


def test_design_level_with_the_wrong_adapter_is_caught(world):
    design = world.read(world.design)
    design["levels"][0]["answer"]["adapter"] = "codominance"
    world.write(world.design, design)
    assert "is not answered by adapter 'codominance'" in messages(check(world, world.design))


def test_design_level_asking_what_the_adapter_cannot_answer_is_caught(world):
    design = world.read(world.design)
    design["levels"][0]["answer"]["asks"] = ["phenotype_ratio_by_sex"]
    world.write(world.design, design)
    assert "cannot answer 'phenotype_ratio_by_sex'" in messages(check(world, world.design))


def test_design_prerequisite_must_be_an_earlier_level(world):
    design = world.read(world.design)
    design["levels"][0]["prerequisites"] = ["red-by-white"]
    world.write(world.design, design)
    assert "is not an earlier level" in messages(check(world, world.design))


def test_design_misconception_from_another_concept_is_caught(world):
    design = world.read(world.design)
    design["levels"][2]["misconception"] = "heterozygote-blends-permanently"
    world.write(world.design, design)
    assert "belongs to concept 'incomplete-dominance'" in messages(check(world, world.design))


# --------------------------------------------------------------------------- games


def test_game_using_math_random_is_caught(world):
    js = world.game.parent / "game.js"
    js.write_text(js.read_text(encoding="utf-8") + "\nconst roll = Math.random();\n", encoding="utf-8")
    assert "Math.random" in messages(check(world, world.game))


def test_game_calling_the_network_directly_is_caught(world):
    js = world.game.parent / "game.js"
    js.write_text(js.read_text(encoding="utf-8") + "\nfetch('/api/answers');\n", encoding="utf-8")
    assert "fetch()" in messages(check(world, world.game))


def test_game_must_load_the_sdk(world):
    html = world.game.parent / "index.html"
    html.write_text(html.read_text(encoding="utf-8").replace("/sdk/game-sdk.js", "/sdk/other.js"), encoding="utf-8")
    assert "must load the game SDK" in messages(check(world, world.game))


def test_game_using_a_fact_outside_its_design_is_caught(world):
    game = world.read(world.game)
    game["uses"]["facts"].append("birds-females-heterogametic")
    world.write(world.game, game)
    assert "'birds-females-heterogametic' is not in the design" in messages(check(world, world.game))


def test_game_citing_another_concepts_passage_is_caught(world):
    game = world.read(world.game)
    game["uses"]["passages"].append("fs-id1967538")
    world.write(world.game, game)
    assert "is not a passage of the concepts this game uses" in messages(check(world, world.game))


def test_game_with_a_missing_file_is_caught(world):
    (world.game.parent / "style.css").unlink()
    assert "style.css is missing" in messages(check(world, world.game))


def test_game_text_out_of_scope_is_caught(world):
    js = world.game.parent / "game.js"
    js.write_text(js.read_text(encoding="utf-8") + "\n// next: a dihybrid level\n", encoding="utf-8")
    assert "out of scope" in messages(check(world, world.game))


def test_game_id_must_match_its_folder(world):
    game = world.read(world.game)
    game["id"] = "other-game"
    world.write(world.game, game)
    assert "does not match the folder name" in messages(check(world, world.game))
