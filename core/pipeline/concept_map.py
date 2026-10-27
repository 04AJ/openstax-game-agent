"""Pipeline stage 2: the concept map for a section (what the concept-mapper skill does by hand).

The model reads every passage of the extract plus the calculators core/calculators offers,
and writes a concept map following core/schema/concepts.schema.json (v0.2). Fields that come
straight from the extract (section, source, license, learning objectives) are filled in here,
not by the model. The map is accepted only when core/validation finds no errors: every passage
id exists, every fact's quote is word for word in its passage with its field values inside the
quote, every textbook claim and misconception signature reruns correctly through the adapters,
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

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "packs/concepts/bio2e-12-2.concepts.json"

SYSTEM = """\
You build concept maps for an educational game framework. A concept map says what one section \
of OpenStax Biology 2e teaches, game-agnostically: its concepts, the facts the section states \
about each one, the adapter that computes a concept when one exists, problem templates, numbers \
the textbook itself states, and common misconceptions.

Rules:
- Use only the passages given. Every concept and misconception cites passage ids that appear in \
the extract; never invent ids. Pick each concept's primary_passage from its own passages.
- Facts are the ground truth games answer from. List what the section teaches in `facts`: each \
fact names its concept and kind, copies `quote` word for word from one of that concept's \
passages, and fills the `fields` its kind needs (see the schema). Every field value must appear \
in the quote, so take field values from the textbook's own words. Every learning objective needs \
a concept with at least one fact (or an adapter).
- Set a concept's adapter to a name from the adapter list only when that adapter computes it; \
otherwise set it to null. Never write answer keys: textbook_checks \
record only ratios or outcomes the passages themselves state, with the passage id that states them, \
in the adapter's input and output format. They are re-run through the adapter, so they must be exact.
- Misconception signatures are the wrong answers a student holding that misconception would give \
for a specific cross. They are re-run too and must really be wrong. A misconception without a \
signature lists corrected_by: facts of its concept that show the idea is wrong.
- Cover the section's learning objectives. List topics from other sections, even closely related \
ones, in out_of_scope, and never use those terms anywhere else in the map.
- Keep text fields short and plain."""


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
        "schema_version": "0.2",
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
        )
    return ConceptMapResult(generated.data, warnings, generated.attempts, generated.usage)


def _names(authors: list[str]) -> str:
    if len(authors) <= 2:
        return " and ".join(authors) or "OpenStax"
    return ", ".join(authors[:-1]) + ", and " + authors[-1]


def adapter_concepts(concepts: dict[str, Any]) -> list[str]:
    return [c["id"] for c in concepts["concepts"] if c.get("adapter")]


def _reference_block() -> str:
    """Stable reference material (cached across sections): the calculators and a worked example.
    A concept's `adapter` names a calculator operation from this list."""
    return (
        "<adapters>\n" + json.dumps(calculators.describe(), indent=1) + "\n</adapters>\n\n"
        "<example_concept_map section=\"12.2\">\n" + EXAMPLE.read_text(encoding="utf-8") + "\n</example_concept_map>"
    )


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


__all__ = ["ConceptMapResult", "adapter_concepts", "build_concept_map", "deterministic_fields"]
