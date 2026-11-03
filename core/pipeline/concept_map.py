"""Pipeline stage 2: the concept map for a section (what the concept-mapper skill does by hand).

The model reads every passage of the extract, the calculators core/calculators offers, and three
worked examples (§10.2, taught through facts alone; §12.2, facts plus the genetics calculator;
and an excerpt of §12.3 whose calculations need a generated adapter, `needs_adapter`), and writes
a concept map following core/schema/concepts.schema.json (v0.3). Fields that come
straight from the extract (section, source, license, learning objectives) are filled in here,
not by the model. The map is accepted only when core/validation finds no errors: every passage
id exists, every fact's quote is word for word in its passage with its field values inside the
quote, every textbook claim reruns correctly through the adapters,
every learning objective has a concept with a fact or an adapter, and the section's scope holds.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core import calculators
from core.schema import load_schema
from core.validation import validate_concepts

from .llm import Attempt, Generated, StructuredLLM
from .prompts import skill_prompt

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = {  # worked examples: facts alone, facts plus a calculator, and concepts that need an adapter
    "10.2": ROOT / "packs/concepts/bio2e-10-2.concepts.json",
    "12.2": ROOT / "packs/concepts/bio2e-12-2.concepts.json",
    "12.3": ROOT / "skills/adapter-writer/examples/bio2e-12-3.concepts.json",
}
EXAMPLE_NOTES = {"12.3": "an excerpt: three of the section's concepts, two of them needs_adapter with their textbook checks"}

SYSTEM = skill_prompt("concept-mapper")  # the agent's instructions: skills/concept-mapper/prompt.md


@dataclass
class ConceptMapResult:
    concepts: dict[str, Any]
    warnings: list[str]
    attempts: list[Attempt]
    usage: dict[str, int]


def deterministic_fields(extract: dict[str, Any]) -> dict[str, Any]:
    """The concept map fields that come straight from the extract (paths relative to a run or pack dir)."""
    source = extract["source"]
    return {
        "schema_version": "0.3",
        "section": {"number": extract["section"]["number"], "title": extract["section"]["title"]},
        "source": {"extract": "extract.json", "commit": source.get("commit")},
        "license": {
            "name": source.get("license", "CC BY-NC-SA 4.0"),
            "url": source.get("license_url", "https://creativecommons.org/licenses/by-nc-sa/4.0/"),
            "attribution": (
                f"Derived from {source.get('book', 'Biology 2e')} by {_names(source.get('authors', []))}, OpenStax. "
                "Access for free at https://openstax.org/books/biology-2e. Licensed under CC BY-NC-SA 4.0; "
                "this concept map is non-commercial and shared under the same license."
            ),
        },
        "learning_objectives": list(extract["learning_objectives"]),
    }


def build_concept_map(llm: StructuredLLM, extract: dict[str, Any], max_retries: int = 2) -> ConceptMapResult:
    fixed = deterministic_fields(extract)
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        (workdir / "extract.json").write_text(json.dumps(extract), encoding="utf-8")
        warnings: list[str] = []

        def check(data: dict[str, Any]) -> list[str]:
            data.update(fixed)
            issues = validate_concepts(data, workdir)
            warnings[:] = [str(i) for i in issues if i.level == "warning"]
            return [str(i) for i in issues if i.level == "error"]

        generated: Generated = llm.generate(
            system=[{"type": "text", "text": SYSTEM}, {"type": "text", "text": _reference_block()}],
            prompt=_prompt(extract, fixed),
            schema=load_schema("concepts"),
            check=check,
            max_retries=max_retries,
            task="concepts",
        )
    return ConceptMapResult(generated.data, warnings, generated.attempts, generated.usage)


def _names(authors: list[str]) -> str:
    if len(authors) <= 2:
        return " and ".join(authors) or "OpenStax"
    return ", ".join(authors[:-1]) + ", and " + authors[-1]


def adapter_concepts(concepts: dict[str, Any]) -> list[str]:
    """Concepts a calculator computes."""
    return [c["id"] for c in concepts["concepts"] if c.get("adapter")]


def teachable_concepts(concepts: dict[str, Any]) -> list[str]:
    """Concepts a game can ask about: they have facts or a calculator."""
    with_facts = {f["concept"] for f in concepts.get("facts", [])}
    return [c["id"] for c in concepts["concepts"] if c.get("adapter") or c["id"] in with_facts]


def _reference_block() -> str:
    """Stable reference material (cached across sections): the calculators (with any generated
    adapters) and three worked examples, §10.2 (facts only), §12.2 (facts plus the genetics
    calculator), and an excerpt of §12.3 (concepts that need an adapter). A concept's `adapter`
    names a calculator operation from the list."""
    examples = "\n\n".join(
        f'<example_concept_map section="{number}"' + (f' note="{EXAMPLE_NOTES[number]}"' if number in EXAMPLE_NOTES else "") + ">\n"
        + path.read_text(encoding="utf-8") + "\n</example_concept_map>"
        for number, path in EXAMPLES.items()
    )
    return "<calculators>\n" + json.dumps(calculators.describe(), indent=1) + "\n</calculators>\n\n" + examples


def _prompt(extract: dict[str, Any], fixed: dict[str, Any]) -> str:
    passages = "\n".join(
        f'<passage id="{p["id"]}" kind="{p["kind"]}" heading="{" > ".join(p["heading_path"]) or "Introduction"}">\n{p["text"]}\n</passage>'
        for p in extract["passages"]
    )
    objectives = "\n".join(f"{i}. {o}" for i, o in enumerate(extract["learning_objectives"]))
    return (
        f"Build the concept map for section {fixed['section']['number']} ({fixed['section']['title']}).\n\n"
        f"Learning objectives (concepts refer to them by index):\n{objectives}\n\n"
        f"These fields are filled in for you; copy them as given:\n{json.dumps(fixed, indent=1)}\n\n"
        f"<extract section=\"{fixed['section']['number']}\">\n{passages}\n</extract>"
    )


__all__ = ["ConceptMapResult", "adapter_concepts", "build_concept_map", "deterministic_fields", "teachable_concepts"]
