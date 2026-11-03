"""Pipeline stage 2: the concept map for a section (what the concept-mapper skill does by hand).

The model reads every passage of the extract, the calculators core/calculators offers, and two
worked examples (§10.2, taught through facts alone, and §12.2, facts plus the genetics
calculator), and writes a concept map following core/schema/concepts.schema.json (v0.2). Fields that come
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
EXAMPLES = {  # two worked examples: facts alone, and facts plus a calculator
    "10.2": ROOT / "packs/concepts/bio2e-10-2.concepts.json",
    "12.2": ROOT / "packs/concepts/bio2e-12-2.concepts.json",
}

SYSTEM = """\
You build concept maps for an educational game framework that turns any section of OpenStax \
Biology 2e into games. A concept map says what one section teaches, game-agnostically: its \
concepts, the facts the textbook states about each one, and common misconceptions. The textbook \
is the ground truth: games answer only from these facts (or, for the few concepts a calculator \
computes, from the calculator), so the facts must be the textbook's own words.

Facts:
- List what the section teaches in `facts`, thoroughly: definitions, the order of stages or \
steps, what happens in each, structures and their functions, causes and effects, comparisons, \
classifications, quantities, and examples. Games are built from them, so a concept with few facts \
gives a game little to ask.
- Each fact names its concept and its kind, copies `quote` word for word from one of that \
concept's passages (a sentence or a clause; keep the passage's symbols, such as G₁), and fills \
exactly the `fields` its kind needs (see the schema's fact kinds). Every field value must appear \
in the quote: take values from the textbook's words, never paraphrase them. A number may appear as \
digits or a word ("three"; "first" is position 1).
- Use `sequence` only when the quote states the position ("the first stage"). Use `ordering` when \
the quote lists a sequence's items in order ("prophase, prometaphase, metaphase, anaphase, and \
telophase"); the items must appear in the quote in that order.
- `statement` restates the fact in one plain sentence for students.

Concepts and misconceptions:
- Use only the passages given; never invent passage ids. Cite every body paragraph in some \
concept or misconception. Pick each concept's primary_passage from its own passages, and cite each \
fact's passage in its concept's passages.
- Every learning objective needs a concept that lists it and has at least one fact.
- Each misconception lists corrected_by: facts of the same concept that show the idea is wrong.

Calculators (only for content they compute):
- Set a concept's adapter to a calculator operation from the list only when that operation \
computes the concept (for example, a genetics cross). Otherwise leave adapter null and teach the \
concept through facts. For a calculator concept, textbook_checks record results the passages \
themselves state, with the passage id, in the calculator's input and output format; they are re-run, \
so they must be exact. A misconception on such a concept may give a signature instead of \
corrected_by: the wrong answer for a specific input, which is re-run and must really be wrong.

Scope:
- List topics from other sections, even closely related ones, in out_of_scope (topics, and the \
terms that would reveal them), and never use those terms anywhere else in the map.
- Keep text fields short and plain."""


@dataclass
class ConceptMapResult:
    concepts: dict[str, Any]
    warnings: list[str]
    attempts: list[Attempt]
    usage: dict[str, int]
    origin: str = "claude"  # "claude" (mapped now), "committed" (packs/concepts/), or "saved" (an earlier mapping)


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


def stored_path(folder: Path, section: str, commit: str | None = None) -> Path:
    """Where a section's concept map is stored: packs/concepts/ names it by section only (the
    committed maps); the saved maps in data/concepts/ also carry the extract's commit."""
    stem = f"bio2e-{section.replace('.', '-')}"
    return folder / (f"{stem}@{commit[:12]}.concepts.json" if commit else f"{stem}.concepts.json")


def load_stored(path: Path, extract: dict[str, Any], origin: str) -> ConceptMapResult | None:
    """A concept map stored earlier, if it was made from this extract (same section and commit)
    and still passes validate_concepts against it; otherwise None, and the section is mapped again."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if data.get("section", {}).get("number") != extract["section"]["number"] or data.get("source", {}).get("commit") != extract["source"].get("commit"):
        return None
    data["source"] = {**data["source"], "extract": "extract.json"}  # committed maps point at content/extracted/
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "extract.json").write_text(json.dumps(extract), encoding="utf-8")
        issues = validate_concepts(data, Path(tmp))
    if any(i.level == "error" for i in issues):
        return None
    return ConceptMapResult(data, [str(i) for i in issues if i.level == "warning"], [], {}, origin)


def save(folder: Path, result: ConceptMapResult) -> Path:
    """Keep a new concept map, so the section is never mapped by Claude again."""
    concepts = result.concepts
    path = stored_path(folder, concepts["section"]["number"], concepts["source"].get("commit") or "none")
    folder.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(concepts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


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
    """Concepts a calculator computes."""
    return [c["id"] for c in concepts["concepts"] if c.get("adapter")]


def teachable_concepts(concepts: dict[str, Any]) -> list[str]:
    """Concepts a game can ask about: they have facts or a calculator."""
    with_facts = {f["concept"] for f in concepts.get("facts", [])}
    return [c["id"] for c in concepts["concepts"] if c.get("adapter") or c["id"] in with_facts]


def _reference_block() -> str:
    """Stable reference material (cached across sections): the calculators and two worked examples,
    §10.2 (facts only) and §12.2 (facts plus the genetics calculator). A concept's `adapter` names
    a calculator operation from the list."""
    examples = "\n\n".join(
        f'<example_concept_map section="{number}">\n' + path.read_text(encoding="utf-8") + "\n</example_concept_map>"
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
