"""The genetics calculator: §12.2's inheritance patterns, computed by core/genetics.

Operations are core/genetics adapters. Inputs name a textbook example gene (a key in
core.genetics.TEXTBOOK_EXAMPLES) plus two parents for a cross, or the unknown parent's
phenotype for a test cross; the result is core.genetics.run's JSON.
"""

from __future__ import annotations

import re
from typing import Any, Iterator

from core.genetics import ADAPTERS, TEXTBOOK_EXAMPLES, GeneticsError, list_adapters
from core.genetics import run as run_adapter

from . import CalculatorError, Operation, register

LABELS = {
    "monohybrid_cross": "dominant and recessive alleles (monohybrid crosses)",
    "test_cross": "test crosses",
    "incomplete_dominance": "incomplete dominance",
    "codominance": "codominance",
    "multiple_alleles": "multiple alleles",
    "x_linked": "X-linked traits",
    "recessive_lethal": "recessive lethal alleles",
    "dominant_lethal": "dominant lethal alleles",
}
SIGNALS = {
    "monohybrid_cross": r"monohybrid|punnett square|heterozygo|homozygo",
    "test_cross": r"test ?cross",
    "incomplete_dominance": r"incomplete dominance|incompletely dominant",
    "codominance": r"codominan",
    "multiple_alleles": r"multiple alleles|ABO blood",
    "x_linked": r"x-linked|sex-linked|hemizygous",
    "recessive_lethal": r"recessive lethal|lethal alleles?\b",
    "dominant_lethal": r"dominant lethal",
}
PLACEHOLDERS = {"gene", "parent1", "parent2", "phenotype", "sex"}
ASK_RULES = {
    # problem template ask -> what the adapter must be able to compute
    "genotype_ratio": lambda a: a.operation == "cross",
    "phenotype_ratio": lambda a: a.operation == "cross",
    "phenotype_probability": lambda a: a.operation == "cross",
    "phenotype_ratio_by_sex": lambda a: a.name == "x_linked",
    "test_cross_inference": lambda a: a.operation == "test_cross",
    "lethal_fraction": lambda a: a.name in ("recessive_lethal", "dominant_lethal"),
}


class Genetics:
    name = "genetics"
    description = "Mendelian inheritance for one gene: Punnett-square crosses, test crosses, and the §12.2 extensions (core/genetics)."

    def __init__(self) -> None:
        self.operations = {
            name: Operation(name, self.name, LABELS[name], adapter.description, SIGNALS[name]) for name, adapter in ADAPTERS.items()
        }

    def run(self, operation: str, inputs: dict[str, Any]) -> dict[str, Any]:
        if "gene" not in inputs:
            raise CalculatorError("genetics needs the textbook example gene to run")
        gene = TEXTBOOK_EXAMPLES.get(inputs["gene"])
        if gene is None:
            raise CalculatorError(f"unknown textbook example {inputs['gene']!r}")
        try:
            return run_adapter(operation, gene, parent1=inputs.get("parent1"), parent2=inputs.get("parent2"), phenotype=inputs.get("phenotype"))
        except GeneticsError as e:
            raise CalculatorError(f"adapter {operation!r} failed: {e}") from None

    def concept_issues(self, operation: str, concept: dict[str, Any]) -> Iterator[tuple[str, str]]:
        adapter = ADAPTERS[operation]
        for key in ("example_gene", "problem_templates"):
            if key not in concept:
                yield key, f"a genetics concept needs {key}"
        example = TEXTBOOK_EXAMPLES.get(concept.get("example_gene", ""))
        if "example_gene" in concept and example is None:
            yield "example_gene", f"unknown textbook example {concept['example_gene']!r}"
        elif example is not None and example.pattern not in adapter.patterns:
            yield "example_gene", f"{example.pattern} gene does not fit adapter {adapter.name!r}"
        for j, template in enumerate(concept.get("problem_templates", [])):
            if template["ask"] not in ASK_RULES:
                yield f"problem_templates[{j}].ask", f"unknown ask {template['ask']!r}; genetics answers {sorted(ASK_RULES)}"
            elif not ASK_RULES[template["ask"]](adapter):
                yield f"problem_templates[{j}].ask", f"{template['ask']!r} cannot be answered by adapter {adapter.name!r}"
            unknown = set(re.findall(r"\{(\w+)\}", template["prompt"])) - PLACEHOLDERS
            if unknown:
                yield f"problem_templates[{j}].prompt", f"unknown placeholders {sorted(unknown)}"

    def describe(self) -> list[dict[str, Any]]:
        return [{**a, "label": LABELS[a["name"]]} for a in list_adapters()]


GENETICS = register(Genetics())
