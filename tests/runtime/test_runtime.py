"""Generated adapters are scanned, run in a separate process, and hidden until approved."""

import pytest

from core.adapters import AdapterError
from core.runtime import RuntimeProvider, scan_source

PINK_X_PINK = {"gene": "snapdragon_flower_color", "parent1": "CR/CW", "parent2": "CR/CW"}


def test_example_adapter_passes_the_scan(world):
    assert scan_source(world.adapter.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    "source, problem",
    [
        ("import os\ndef run(inputs):\n    return {}", "import 'os' is not allowed"),
        ("from subprocess import run as r\ndef run(inputs):\n    return {}", "import 'subprocess' is not allowed"),
        ("def run(inputs):\n    return {'x': open('secret').read()}", "'open' is not allowed"),
        ("def run(inputs):\n    return {'x': ().__class__}", "dunder attribute '__class__'"),
        ("def run(inputs):\n    return eval('1')", "'eval' is not allowed"),
        ("def compute(inputs):\n    return {}", "no top-level `def run(inputs)`"),
        ("def run(a, b):\n    return {}", "exactly one argument"),
        ("def run(inputs)\n    return {}", "syntax error"),
    ],
)
def test_unsafe_or_malformed_code_is_rejected(source, problem):
    assert any(problem in p for p in scan_source(source))


def test_unapproved_adapters_are_hidden_by_default(world):
    assert RuntimeProvider(world.registry.parent).list() == {}
    assert set(RuntimeProvider(world.registry.parent, include_unapproved=True).list()) == {"incomplete_dominance"}


def test_run_returns_the_adapter_result(world):
    result = RuntimeProvider(world.registry.parent, include_unapproved=True).run("incomplete_dominance", PINK_X_PINK)
    assert result["phenotypes"] == {"pink": "1/2", "red": "1/4", "white": "1/4"}
    assert sorted(map(tuple, result["genotype_ratio"])) == [("CR/CR", 1), ("CR/CW", 2), ("CW/CW", 1)]


def test_adapter_errors_become_adapter_errors(world):
    provider = RuntimeProvider(world.registry.parent, include_unapproved=True)
    with pytest.raises(AdapterError, match="unknown gene"):
        provider.run("incomplete_dominance", {**PINK_X_PINK, "gene": "no_such_gene"})
    with pytest.raises(AdapterError, match="unknown adapter"):
        provider.run("blending", PINK_X_PINK)


def test_unsafe_adapter_is_refused_before_it_runs(world):
    world.adapter.write_text("import os\ndef run(inputs):\n    os.remove('x')\n    return {}\n", encoding="utf-8")
    with pytest.raises(AdapterError, match="refused to run"):
        RuntimeProvider(world.registry.parent, include_unapproved=True).run("incomplete_dominance", PINK_X_PINK)


def test_runaway_adapter_times_out(world):
    world.adapter.write_text("def run(inputs):\n    while True:\n        pass\n", encoding="utf-8")
    provider = RuntimeProvider(world.registry.parent, include_unapproved=True, timeout=1)
    with pytest.raises(AdapterError, match="timed out"):
        provider.run("incomplete_dominance", PINK_X_PINK)


def test_result_must_be_a_json_dict(world):
    world.adapter.write_text("def run(inputs):\n    return [1, 2]\n", encoding="utf-8")
    with pytest.raises(AdapterError, match="must return a dict"):
        RuntimeProvider(world.registry.parent, include_unapproved=True).run("incomplete_dominance", PINK_X_PINK)
