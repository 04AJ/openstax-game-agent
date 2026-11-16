"""Pipeline stage 3: generated adapters for concepts no calculator computes (the adapter-writer agent).

The concept mapper marks a concept `needs_adapter: <name>` when its answers are a calculation
that no calculator offers, and records the results the book states as textbook checks, with
every input spelled out. For each such adapter this stage:

    1. reuses it if packs/adapters/<book>/ already has it, a person has approved it, and it
       passes the gate for these concepts (no Claude call). To have an approved adapter
       rewritten, a person withdraws its approval first;
    2. otherwise has Claude write it (an unapproved one too: identical code changes nothing) (task `adapter-<name>`, instructions in
       skills/adapter-writer/prompt.md): Python code plus its registry entry and problem
       templates. The check is the gate (core/validation/registry.py): the code scan, every
       textbook check reproduced twice, no answers copied in as literals;
    3. saves it to packs/adapters/<book>/ with `"generated": true, "approved": false`, and a copy
       of the concept map the checks came from under concepts/ (the registry's `used_by`);
    4. switches each concept it serves to `adapter: <name>` (with the problem templates).

A concept without textbook checks stays facts-only: nothing the book states could verify an
adapter. A failed adapter is not a failed run either: its concepts stay facts-only and the
report says why. Approval keeps only while the adapter's code is unchanged: rewritten code goes
back to `"approved": false`. Only a person approves an adapter, in registry.json.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.calculators.generated import adapters_dir, allow_unapproved
from core.runtime import REGISTRY, code_hash, empty_registry
from core.validation import scope_pattern, validate_concepts
from core.validation.registry import gate_problems

from .llm import Attempt, GenerationError, StructuredLLM
from .prompts import skill_prompt

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "skills/adapter-writer/examples"
NAME = r"^[a-z][a-z0-9_]*$"

SYSTEM = skill_prompt("adapter-writer")  # the agent's instructions: skills/adapter-writer/prompt.md

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["name", "description", "asks", "inputs", "code", "problem_templates"],
    "properties": {
        "name": {"type": "string", "pattern": NAME},
        "description": {"type": "string", "minLength": 1, "description": "What it computes, in one or two sentences."},
        "asks": {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": NAME}, "description": "Kinds of question it answers, e.g. phenotype_ratio."},
        "inputs": {"type": "array", "items": {"type": "string"}, "description": "Input names run() reads: the keys of the textbook checks other than passage, expect and tolerance."},
        "sample_field": {"type": "string", "description": "Optional: dotted path to an outcome -> probability map a game may sample from."},
        "code": {"type": "string", "minLength": 1, "description": "The adapter's Python source: a docstring, then def run(inputs) -> dict."},
        "problem_templates": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["concept", "id", "ask", "prompt"],
                "properties": {
                    "concept": {"type": "string"},
                    "id": {"type": "string", "pattern": "^[a-z0-9]+(-[a-z0-9]+)*$"},
                    "ask": {"type": "string"},
                    "prompt": {"type": "string", "description": "Student-facing question; {input} placeholders name the adapter's inputs."},
                },
            },
        },
    },
}


@dataclass
class AdapterOutcome:
    name: str
    concepts: list[str]
    status: str  # "accepted" (written now), "reused" (already registered), "rejected", "skipped" (no textbook checks)
    reason: str = ""
    approved: bool = False


@dataclass
class AdaptersResult:
    concepts: dict[str, Any]  # the concept map, with each accepted adapter's concepts switched over
    outcomes: list[AdapterOutcome]
    warnings: list[str]
    attempts: list[Attempt] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)

    @property
    def switched(self) -> list[str]:
        return [c for o in self.outcomes if o.status in ("accepted", "reused") for c in o.concepts]


def needed_adapters(concepts: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Adapter name -> the facts concepts that need it."""
    needed: dict[str, list[dict[str, Any]]] = {}
    for concept in concepts["concepts"]:
        if concept.get("needs_adapter") and not concept.get("adapter"):
            needed.setdefault(concept["needs_adapter"], []).append(concept)
    return needed


def write_adapters(
    llm: StructuredLLM,
    concepts: dict[str, Any],
    extract: dict[str, Any],
    *,
    root: Path = ROOT,
    max_retries: int = 2,
) -> AdaptersResult:
    """Every adapter the concept map needs, gated, saved to adapters_dir() (where core.calculators
    finds them) and switched in. Raises only while Claude Code's handoff awaits a document; a
    rejected adapter is an outcome, not an error."""
    from .handoff import AwaitingDocument, DocumentRejected  # waiting for Claude Code is not a rejection

    directory = adapters_dir()
    result = AdaptersResult(copy.deepcopy(concepts), [], [])
    evidence = None
    for name, group in needed_adapters(concepts).items():
        ids = [c["id"] for c in group]
        checked = [c for c in group if c.get("textbook_checks")]
        for concept in group:
            if concept not in checked:
                result.warnings.append(f"{concept['id']}: no textbook checks, so no adapter can be verified; it stays facts-only")
        if not checked:
            result.outcomes.append(AdapterOutcome(name, ids, "skipped", "no textbook checks"))
            continue
        evidence = evidence or _save_evidence(concepts, directory, root)
        uses = [(f"concept {c['id']}", c) for c in checked]
        templates: list[dict[str, Any]] = []
        existing = _entries(directory).get(name)
        if existing is not None and existing.get("approved"):  # a person reviewed it: reuse it if it fits
            with allow_unapproved():
                problems = gate_problems(directory / existing["file"], name, uses)
            if problems:
                reason = f"adapter {name!r} is already registered but doesn't reproduce these concepts' textbook checks: " + "; ".join(problems[:5])
                result.outcomes.append(AdapterOutcome(name, ids, "rejected", reason, bool(existing.get("approved"))))
                result.warnings.append(reason + ". They stay facts-only.")
                continue
            _register(directory, name, None, existing, [(evidence, c["id"]) for c in checked])
            status = "reused"
        else:
            try:
                doc, attempts, usage = _generate(llm, name, checked, concepts, extract, directory, max_retries)
            except (AwaitingDocument, DocumentRejected):
                raise
            except GenerationError as err:
                reason = str(err).splitlines()[0]
                result.attempts += err.attempts
                result.outcomes.append(AdapterOutcome(name, ids, "rejected", reason))
                result.warnings.append(f"adapter {name!r} was not accepted ({reason}); {', '.join(ids)} stay facts-only")
                continue
            result.attempts += attempts
            for key, value in usage.items():
                result.usage[key] = result.usage.get(key, 0) + value
            fields = {k: doc[k] for k in ("description", "asks", "inputs", "sample_field") if k in doc}
            _register(directory, name, doc["code"], fields, [(evidence, c["id"]) for c in checked])
            templates = doc["problem_templates"]
            status = "accepted"
        approved = bool(_entries(directory)[name].get("approved"))
        result.outcomes.append(AdapterOutcome(name, [c["id"] for c in checked], status, "", approved))
        if not approved:
            result.warnings.append(f"adapter {name!r} awaits a person's approval in {_shown(directory / REGISTRY, root)}; students can't play a game that uses it until then")
        for concept in result.concepts["concepts"]:
            if concept["id"] in {c["id"] for c in checked}:
                _switch(concept, name, [t for t in templates if t["concept"] == concept["id"]])

    if result.switched:
        with tempfile.TemporaryDirectory(prefix="adapters-") as tmp:  # the map's extract is "extract.json"
            (Path(tmp) / "extract.json").write_text(json.dumps(extract), encoding="utf-8")
            issues = validate_concepts(result.concepts, Path(tmp))
        problems = [str(i) for i in issues if i.level == "error"]
        if problems:  # the gate passed, so this is a bug or an edited registry: report it, don't hide it
            raise GenerationError("the concept map fails validation once its adapters are switched in", [Attempt(1, problems, None)])
    return result


# --------------------------------------------------------------------------- Claude


def _generate(llm, name, checked, concepts, extract, directory, max_retries):
    scope = scope_pattern(concepts)
    concept_ids = {c["id"] for c in checked}

    def check(doc: dict[str, Any]) -> list[str]:
        problems = []
        if doc["name"] != name:
            problems.append(f"name must be {name!r}, the concept map's needs_adapter")
        with tempfile.TemporaryDirectory(prefix="adapter-") as tmp:
            code_path = Path(tmp) / f"{name}.py"
            code_path.write_text(doc["code"], encoding="utf-8")
            with allow_unapproved():
                problems += gate_problems(code_path, name, [(f"concept {c['id']}", c) for c in checked])
        seen: set[tuple[str, str]] = set()
        for j, t in enumerate(doc["problem_templates"]):
            where = f"problem_templates[{j}]"
            if t["concept"] not in concept_ids:
                problems.append(f"{where}.concept: {t['concept']!r} is not one of the concepts this adapter serves {sorted(concept_ids)}")
            if (t["concept"], t["id"]) in seen:
                problems.append(f"{where}.id: duplicate id {t['id']!r}")
            seen.add((t["concept"], t["id"]))
            if t["ask"] not in doc["asks"]:
                problems.append(f"{where}.ask: {t['ask']!r} is not in asks {doc['asks']}")
            unknown = set(re.findall(r"\{(\w+)\}", t["prompt"])) - set(doc["inputs"])
            if unknown:
                problems.append(f"{where}.prompt: placeholders {sorted(unknown)} are not inputs {doc['inputs']}")
        for cid in sorted(concept_ids - {t["concept"] for t in doc["problem_templates"]}):
            problems.append(f"problem_templates: give concept {cid!r} at least one")
        for where, text in [("description", doc["description"]), *((f"problem_templates[{j}].prompt", t["prompt"]) for j, t in enumerate(doc["problem_templates"]))]:
            match = scope.search(text)
            if match:
                problems.append(f"{where}: out of scope for this section: {match.group(0)!r}")
        return problems

    generated = llm.generate(
        system=SYSTEM,
        prompt=_prompt(name, checked, extract, directory),
        schema=RESPONSE_SCHEMA,
        check=check,
        max_retries=max_retries,
        task=f"adapter-{name}",
    )
    return generated.data, generated.attempts, generated.usage


def _prompt(name: str, checked: list[dict[str, Any]], extract: dict[str, Any], directory: Path) -> str:
    passages = {p["id"]: p for p in extract["passages"]}
    cited = list(dict.fromkeys(pid for c in checked for pid in c["passages"]))
    shown = "\n".join(f'<passage id="{pid}">\n{passages[pid]["text"]}\n</passage>' for pid in cited if pid in passages)
    concepts = [{k: c[k] for k in ("id", "name", "summary", "passages", "textbook_checks") if k in c} for c in checked]
    registered = sorted(_entries(directory))
    example = {
        "registry entry": json.loads((EXAMPLE / "registry.json").read_text(encoding="utf-8"))["adapters"][0],
        "code": (EXAMPLE / "two_gene_cross.py").read_text(encoding="utf-8"),
    }
    return (
        f"Write the adapter {name!r} for section {extract['section']['number']} ({extract['section']['title']}).\n\n"
        f"The concepts it serves, with the textbook checks it must reproduce (keys other than passage, expect and tolerance are its inputs):\n"
        f"{json.dumps(concepts, ensure_ascii=False, indent=1)}\n\n"
        f"Adapters already registered (don't reuse these names): {registered or 'none'}\n\n"
        f"<passages>\n{shown}\n</passages>\n\n"
        f"<worked_example section=\"12.3\">\n{json.dumps(example, ensure_ascii=False, indent=1)}\n</worked_example>"
    )


# --------------------------------------------------------------------------- saving


def _entries(directory: Path) -> dict[str, dict[str, Any]]:
    path = directory / REGISTRY
    if not path.is_file():
        return {}
    return {e["name"]: e for e in json.loads(path.read_text(encoding="utf-8")).get("adapters", [])}


def _register(directory: Path, name: str, code: str | None, fields: dict[str, Any], uses: list[tuple[str, str]]) -> None:
    """Write the adapter's code (if given) and its registry entry, keeping a person's approval only
    while the code is unchanged. Writes nothing when nothing changed."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / REGISTRY
    registry = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else empty_registry(directory.name)
    entries = registry["adapters"]
    entry = next((e for e in entries if e["name"] == name), None)
    file = directory / f"{name}.py"
    if code is not None:
        changed = not file.is_file() or code_hash(file.read_bytes()) != code_hash(code)
        if changed:
            file.write_text(code if code.endswith("\n") else code + "\n", encoding="utf-8", newline="\n")
    else:
        changed = False
    before = json.dumps(registry, sort_keys=True)
    if entry is None:
        entry = {"name": name, "file": file.name, "description": "", "asks": [], "inputs": [], "used_by": [], "generated": True, "approved": False}
        entries.append(entry)
    for key in ("description", "asks", "inputs", "sample_field"):
        if key in fields:
            entry[key] = fields[key]
    for concept_map, concept in uses:
        use = {"concept_map": concept_map, "concept": concept}
        if use not in entry["used_by"]:
            entry["used_by"].append(use)
    if changed:  # new code needs a new review
        entry["approved"] = False
        entry.pop("approved_by", None)
    if json.dumps(registry, sort_keys=True) != before:
        path.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def _save_evidence(concepts: dict[str, Any], directory: Path, root: Path) -> str:
    """A copy of the concept map whose textbook checks gate the adapters, named by its content so
    the same map is saved once and an older entry's evidence is never overwritten."""
    text = json.dumps(concepts, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
    digest = hashlib.sha256(json.dumps(concepts, sort_keys=True).encode("utf-8")).hexdigest()[:10]
    section = concepts["section"]["number"].replace(".", "-")
    path = directory / "concepts" / f"{directory.name}-{section}-{digest}.concepts.json"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    return _shown(path, root)


def _shown(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return Path(os.path.abspath(path)).as_posix()


def _switch(concept: dict[str, Any], name: str, templates: list[dict[str, Any]]) -> None:
    concept["adapter"] = name
    concept.pop("needs_adapter", None)
    concept.pop("no_adapter_reason", None)
    if templates:
        concept["problem_templates"] = [{k: t[k] for k in ("id", "ask", "prompt")} for t in templates]



__all__ = ["AdapterOutcome", "AdaptersResult", "RESPONSE_SCHEMA", "needed_adapters", "write_adapters"]
