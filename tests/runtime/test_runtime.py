"""Generated adapters: scanned, run in a separate process with a time limit, hidden until approved,
and served through core.calculators only where unapproved ones are allowed."""

import pytest

from core import calculators
from core.adapters import AdapterError
from core.calculators import CalculatorError, allow_unapproved
from core.calculators.generated import GENERATED
from core.runtime import RuntimeProvider, scan_source

DIHYBRID = {
    "parent1": "RrYy",
    "parent2": "RrYy",
    "phenotypes": {"R_Y_": "round yellow", "R_yy": "round green", "rrY_": "wrinkled yellow", "rryy": "wrinkled green"},
}


def test_the_worked_example_passes_the_scan(adapters):
    assert scan_source(adapters.file.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    "source, problem",
    [
        ("import os\ndef run(inputs):\n    return {}", "import 'os' is not allowed"),
        ("from subprocess import run as r\ndef run(inputs):\n    return {}", "import 'subprocess' is not allowed"),
        ("import socket\ndef run(inputs):\n    return {}", "import 'socket' is not allowed"),
        ("def run(inputs):\n    return {'x': open('secret').read()}", "'open' is not allowed"),
        ("def run(inputs):\n    return {'x': ().__class__}", "dunder attribute '__class__'"),
        ("def run(inputs):\n    return eval('1')", "'eval' is not allowed"),
        ("def run(inputs):\n    return getattr(inputs, 'x')", "'getattr' is not allowed"),
        ("from . import x\ndef run(inputs):\n    return {}", "(relative import)"),
        ("def compute(inputs):\n    return {}", "no top-level `def run(inputs)`"),
        ("def run(a, b):\n    return {}", "exactly one argument"),
        ("def run(inputs)\n    return {}", "syntax error"),
    ],
)
def test_unsafe_or_malformed_code_is_rejected(source, problem):
    assert any(problem in p for p in scan_source(source))


def test_numpy_and_scipy_are_allowed():
    assert scan_source("import numpy as np\nfrom scipy import stats\ndef run(inputs):\n    return {}") == []


def test_unapproved_adapters_are_hidden_by_default(adapters):
    assert RuntimeProvider(adapters.folder).list() == {}
    assert set(RuntimeProvider(adapters.folder, include_unapproved=True).list()) == {"two_gene_cross"}


def test_run_returns_the_adapter_result(adapters):
    result = RuntimeProvider(adapters.folder, include_unapproved=True).run("two_gene_cross", DIHYBRID)
    assert result["phenotypes"]["round yellow"] == "9/16"
    assert result["phenotype_ratio"] == [["round yellow", 9], ["round green", 3], ["wrinkled yellow", 3], ["wrinkled green", 1]]


def test_adapter_errors_become_adapter_errors(adapters):
    provider = RuntimeProvider(adapters.folder, include_unapproved=True)
    with pytest.raises(AdapterError, match="phenotypes needs exactly the classes"):
        provider.run("two_gene_cross", {**DIHYBRID, "phenotypes": {}})
    with pytest.raises(AdapterError, match="unknown adapter"):
        provider.run("blending", DIHYBRID)


def test_unsafe_adapter_is_refused_before_it_runs(adapters):
    adapters.file.write_text("import os\ndef run(inputs):\n    os.remove('x')\n    return {}\n", encoding="utf-8")
    with pytest.raises(AdapterError, match="refused to run"):
        RuntimeProvider(adapters.folder, include_unapproved=True).run("two_gene_cross", DIHYBRID)


def test_runaway_adapter_times_out(adapters):
    adapters.file.write_text("def run(inputs):\n    while True:\n        pass\n", encoding="utf-8")
    provider = RuntimeProvider(adapters.folder, include_unapproved=True, timeout=1)
    with pytest.raises(AdapterError, match="timed out"):
        provider.run("two_gene_cross", DIHYBRID)


def test_result_must_be_a_json_dict(adapters):
    adapters.file.write_text("def run(inputs):\n    return [1, 2]\n", encoding="utf-8")
    with pytest.raises(AdapterError, match="must return a dict"):
        RuntimeProvider(adapters.folder, include_unapproved=True).run("two_gene_cross", DIHYBRID)


# --------------------------------------------------------------------------- as a calculator


def test_a_registered_adapter_is_a_calculator_operation(adapters):
    calculator, op = calculators.operation("two_gene_cross")
    assert (calculator.name, op.label) == ("generated", "two gene cross")
    assert "two_gene_cross" in calculators.operations() and "monohybrid_cross" in calculators.operations()
    described = next(c for c in calculators.describe() if c["calculator"] == "generated")["operations"]
    assert described[0]["name"] == "two_gene_cross" and described[0]["approved"] is False


def test_students_never_get_an_unapproved_adapter(adapters):
    with pytest.raises(CalculatorError, match="not approved yet"):
        calculators.run("two_gene_cross", DIHYBRID)
    with allow_unapproved():  # validation, the pipeline and previews
        assert calculators.run("two_gene_cross", DIHYBRID)["phenotypes"]["wrinkled green"] == "1/16"
    adapters.approve()
    assert calculators.run("two_gene_cross", DIHYBRID)["phenotypes"]["wrinkled green"] == "1/16"


def test_results_are_cached_by_code_and_inputs(adapters, monkeypatch):
    import core.calculators.generated as generated

    adapters.approve()
    calls = []
    real = generated.run_file
    monkeypatch.setattr(generated, "run_file", lambda path, inputs: calls.append(1) or real(path, inputs))
    fresh = {**DIHYBRID, "parent1": "RrYY"}  # inputs no other test has asked about
    first = calculators.run("two_gene_cross", fresh)
    first["phenotypes"].clear()  # callers get a copy
    assert calculators.run("two_gene_cross", fresh)["phenotypes"]["round yellow"] == "3/4"
    assert len(calls) == 1
    adapters.file.write_text(adapters.file.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
    calculators.run("two_gene_cross", fresh)
    assert len(calls) == 2  # new code, new answers


def test_a_hand_written_calculator_wins_a_name_clash(adapters):
    data = adapters.read()
    data["adapters"][0]["name"] = "monohybrid_cross"
    adapters.write(data)
    assert "monohybrid_cross" not in GENERATED.operations
    assert calculators.operation("monohybrid_cross")[0].name == "genetics"


def test_no_registry_means_no_generated_operations():
    assert GENERATED.operations == {}
