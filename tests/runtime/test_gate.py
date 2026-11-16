"""The gate: a generated adapter is kept only if it reproduces every textbook check it serves,
the same way twice, without the answers written into its code."""

import json
from pathlib import Path

from core.validation import errors, validate_file
from core.validation.cli import main
from core.validation.registry import gate_problems, lookup_problems

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "skills/adapter-writer/examples"


def messages(issues):
    return "\n".join(str(i) for i in errors(issues))


def gate(adapters):
    return validate_file(adapters.registry, ROOT)


def concepts():
    return json.loads((EXAMPLE / "bio2e-12-3.concepts.json").read_text(encoding="utf-8"))


def test_the_worked_example_passes_the_gate():
    issues = validate_file(EXAMPLE / "registry.json", ROOT)
    assert not errors(issues), messages(issues)
    assert any("not yet approved" in i.message for i in issues)


def test_the_cli_runs_the_gate(capsys):
    assert main([str(EXAMPLE / "registry.json"), str(EXAMPLE / "bio2e-12-3.concepts.json"), "--root", str(ROOT)]) == 0
    assert capsys.readouterr().out.count(": ok (") == 2


def test_an_adapter_that_disagrees_with_the_book_fails(adapters):
    source = adapters.file.read_text(encoding="utf-8")
    adapters.file.write_text(source.replace("return list(product(*pairs))", "return [p for p in product(*pairs)][:2]"), encoding="utf-8")
    assert "textbook says" in messages(gate(adapters))


def test_a_lookup_table_fails_even_when_it_gets_the_answers_right(adapters):
    adapters.file.write_text(
        "RATIOS = {'AaCc': [['agouti', 9], ['solid color', 3], ['albino', 4]]}\n"
        "def run(inputs):\n    return {'phenotype_ratio': RATIOS[inputs['parent1']]}\n",
        encoding="utf-8",
    )
    assert "the code contains the textbook's answer" in messages(gate(adapters))


def test_lookup_detection_ignores_labels_and_small_numbers():
    source = "LABELS = {'R_Y_': 'round yellow'}\nCOUNTS = [9, 3]\ndef run(inputs):\n    return {}\n"
    assert lookup_problems(source, ["9/16", [["round yellow", 9]], {"round yellow": "9/16"}]) == []
    assert lookup_problems("X = '9/16'\ndef run(inputs):\n    return {}\n", ["9/16"])
    assert lookup_problems("X = [['b', 1], ['a', 3]]\ndef run(inputs):\n    return {}\n", [[["a", 3], ["b", 1]]])  # any order


def test_an_unseeded_simulation_fails(adapters):
    source = adapters.file.read_text(encoding="utf-8")
    source = source.replace('"gametes": {', '"draw": random.random(), "gametes": {').replace("from collections import Counter", "import random\nfrom collections import Counter")
    adapters.file.write_text(source, encoding="utf-8")
    assert "two runs on the same inputs gave different results" in messages(gate(adapters))


def test_unsafe_code_fails(adapters):
    adapters.file.write_text("import os\n" + adapters.file.read_text(encoding="utf-8"), encoding="utf-8")
    assert "import 'os' is not allowed" in messages(gate(adapters))


def test_an_adapter_with_no_textbook_checks_fails(adapters):
    data = adapters.read()
    data["adapters"][0]["used_by"] = [{"concept_map": str(EXAMPLE / "bio2e-12-3.concepts.json"), "concept": "linkage"}]
    adapters.write(data)
    found = messages(gate(adapters))
    assert "neither uses nor needs" in found and "no textbook checks" in found


def test_a_used_by_that_points_nowhere_fails(adapters):
    data = adapters.read()
    data["adapters"][0]["used_by"].append({"concept_map": "packs/concepts/missing.json", "concept": "x"})
    data["adapters"][0]["used_by"].append({"concept_map": str(EXAMPLE / "bio2e-12-3.concepts.json"), "concept": "nope"})
    adapters.write(data)
    found = messages(gate(adapters))
    assert "concept map not found" in found and "no concept 'nope'" in found


def test_a_name_a_hand_written_calculator_has_fails(tmp_path):
    code = tmp_path / "monohybrid_cross.py"
    code.write_text((EXAMPLE / "two_gene_cross.py").read_text(encoding="utf-8"), encoding="utf-8")
    concept = {**concepts()["concepts"][0], "needs_adapter": "monohybrid_cross"}
    assert any("already an operation of the genetics calculator" in p for p in gate_problems(code, "monohybrid_cross", [("c", concept)]))


def test_an_approved_adapter_should_say_who_approved_it(adapters):
    data = adapters.read()
    data["adapters"][0]["approved"] = True
    adapters.write(data)
    assert any("approved_by" in i.message for i in gate(adapters))
