"""The calculator registry: genetics is one plugin, and any plugin's checks run through concept-map validation."""

import copy
import json
from pathlib import Path

import pytest

from core import calculators
from core.calculators import REGISTRY, CalculatorError, Operation
from core.genetics import ADAPTERS, TEXTBOOK_EXAMPLES
from core.genetics import run as run_adapter
from core.pipeline.book_index import signals
from core.validation import errors, validate_concepts

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))


def test_genetics_is_a_registered_plugin():
    assert set(REGISTRY) >= {"genetics"} and set(calculators.operations()) >= set(ADAPTERS)
    assert set(calculators.labels()) >= set(ADAPTERS) and set(calculators.signals()) >= set(ADAPTERS)
    described = next(d for d in calculators.describe() if d["calculator"] == "genetics")
    assert {op["name"] for op in described["operations"]} == set(ADAPTERS) and all(op["label"] for op in described["operations"])


def test_operations_by_bare_or_qualified_name():
    plugin, op = calculators.operation("codominance")
    assert plugin.name == "genetics" and op.label == "codominance"
    assert calculators.operation("genetics.codominance")[1] is op
    for bad in ("epistasis", "chemistry.codominance"):
        with pytest.raises(CalculatorError, match="unknown calculator operation"):
            calculators.operation(bad)


def test_running_through_the_registry_matches_core_genetics():
    inputs = {"gene": "mn_blood_group", "parent1": "LM/LN", "parent2": "LM/LN"}
    expected = run_adapter("codominance", TEXTBOOK_EXAMPLES["mn_blood_group"], parent1="LM/LN", parent2="LM/LN")
    assert calculators.run("codominance", inputs) == expected
    with pytest.raises(CalculatorError, match="unknown textbook example"):
        calculators.run("codominance", {**inputs, "gene": "unicorn_horn"})
    with pytest.raises(CalculatorError, match="needs the textbook example gene"):
        calculators.run("codominance", {"parent1": "LM/LN"})


class Squares:
    """A toy plugin: proves nothing in validation or the book index assumes genetics."""

    name = "toy"
    description = "Counts combinations."

    def __init__(self):
        self.operations = {"square_combinations": Operation("square_combinations", "toy", "combination counting", "n options squared", r"combinations?")}

    def run(self, operation, inputs):
        if "n" not in inputs:
            raise CalculatorError("toy needs n")
        return {"combinations": inputs["n"] ** 2}

    def concept_issues(self, operation, concept):
        if "unit" not in concept.get("summary", ""):
            yield "summary", "toy concepts mention a unit"

    def describe(self):
        return [{"name": "square_combinations", "inputs": ["n"]}]


@pytest.fixture
def toy():
    calculators.register(Squares())
    yield REGISTRY["toy"]
    del REGISTRY["toy"]


def test_registering_a_clashing_operation_is_refused():
    class Clash(Squares):
        name = "clash"

        def __init__(self):
            self.operations = {"codominance": Operation("codominance", "clash", "x", "x", "x")}

    with pytest.raises(CalculatorError, match="already belong"):
        calculators.register(Clash())


def test_any_plugin_is_checked_against_the_textbook(toy):
    concepts = copy.deepcopy(GOLDEN)
    c = next(c for c in concepts["concepts"] if c["id"] == "pedigree-analysis")
    c.update(adapter="square_combinations", summary="Counts in a unit of offspring.", problem_templates=[],
             textbook_checks=[{"passage": "fs-id2072227", "n": 2, "expect": {"combinations": 4}}])
    c.pop("unsupported_reason")
    assert not errors(validate_concepts(concepts, ROOT))
    c["textbook_checks"][0]["expect"] = {"combinations": 5}
    assert "textbook says 5, adapter computes 4" in "\n".join(str(i) for i in validate_concepts(concepts, ROOT))
    c["summary"] = "No measure."
    assert "toy concepts mention a unit" in "\n".join(str(i) for i in validate_concepts(concepts, ROOT))
    c["textbook_checks"][0].pop("n")
    assert "toy needs n" in "\n".join(str(i) for i in validate_concepts(concepts, ROOT))


def test_the_book_index_counts_every_plugins_signals(toy):
    assert signals("Four combinations, one combination, and a test cross.") == {"square_combinations": 2, "test_cross": 1}
