"""Generate a new engine from an instructor's description (development plan step 9).

Claude writes one JSON document: engine.py (a core.engine_base.BaseGame subclass plus
validate_pack), the engine's pack schema, an example pack for the requested section,
ui/Game.tsx (the engine's React component), and the instructions on how to play
(how_to_play steps and move_names, checked by core.instructions and kept in the manifest). Bookkeeping is filled in here: the engine id,
the manifest, and the example pack's envelope (game, pack id, title, section, source,
license). The files are written to a scratch engine directory and must pass
core.sandbox.gates (conformance, the example pack, simulated games) and, when a UI builder
is given, the UI build. Every problem goes back to Claude for the next attempt.

Claude follows two complete reference engines written the same way: games/examples/cycle_sprint
(answers from the section's textbook facts) and games/examples/punnett_duel (answers from the
genetics calculator), plus the BaseGame, EnginePack, facts, and grounding contracts. Screens are
built with the screen kit (web/engine-host/kit.tsx and kit.css, Founders' look), and both
reference screens are sent: Cycle Sprint's race along a path with its kinds of question, and Punnett
Duel's card table with its Punnett square. An engine
takes its answers from the pack's facts, from a calculator, or both; the concept map shows which
the section offers.

When the request carries an engine brief from game research (`engine.new.brief`), Claude builds
to it: its genre, content model, answer derivation, learning objectives, and UI. The example
pack may use only the fact kinds the brief names. The engine's manifest records the genre, the
brief, and the content manifest its example pack demonstrates (engine_content.pack_content),
which is how engine ranking later knows what the engine can play.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from core import calculators
from core.instructions import MAX_STEPS, MIN_STEPS, MOMENTS
from core.sandbox.gates import GateReport, run_gates

from .builders.base import pack_envelope, selection_problems, used_facts
from .concept_map import teachable_concepts
from .engine_content import pack_content
from .llm import Attempt, StructuredLLM
from .prompts import skill_prompt

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = {  # reference engines: answers from textbook facts, and from a calculator
    "cycle-sprint": ROOT / "games/examples/cycle_sprint",
    "punnett-duel": ROOT / "games/examples/punnett_duel",
}
CONTRACTS = ("core/engine_base.py", "core/engine_pack.py", "core/facts.py", "core/grounding.py")
SCREEN_KIT = "web/engine-host/kit.tsx"  # what every generated screen is built with (kit.css styles it)
SCREEN_REFERENCES = ("cycle-sprint", "punnett-duel")  # reference screens: a race along a path (facts) and a card table (a calculator)

DOCUMENT_SCHEMA = {
    "type": "object",
    "required": ["score_field", "engine_py", "pack_schema", "example_pack", "ui_game_tsx", "how_to_play", "tips", "move_names", "gameplay_loop", "win_condition"],
    "properties": {
        "score_field": {"type": "string", "description": "The opponent_moves field the scripted rival maximizes."},
        "engine_py": {"type": "string", "minLength": 200, "description": "The complete engine.py source."},
        "pack_schema": {"type": "object", "description": "JSON Schema for the engine-specific part of a pack."},
        "example_pack": {"type": "object", "description": "A complete pack for the requested section."},
        "ui_game_tsx": {"type": "string", "minLength": 100, "description": "The complete ui/Game.tsx source."},
        "how_to_play": {
            "type": "array",
            "minItems": MIN_STEPS,
            "maxItems": MAX_STEPS,
            "description": "The startup tutorial: the goal in one sentence, then the basic controls.",
            "items": {
                "type": "object",
                "required": ["title", "body"],
                "properties": {"title": {"type": "string"}, "body": {"type": "string"}},
                "additionalProperties": False,
            },
        },
        "tips": {
            "type": "object",
            "description": "One short tip per student move type (keyed by the type), shown the first time the student makes it; optional moments: " + ", ".join(MOMENTS) + ".",
            "additionalProperties": {"type": "string"},
        },
        "move_names": {
            "type": "object",
            "description": "Each student move type (the action dict's type) -> the name the screen gives it.",
            "additionalProperties": {"type": "string"},
        },
        "gameplay_loop": {"type": "string", "description": "For instructors, two or three sentences: what the student does each round, what the rival does, how points are scored."},
        "win_condition": {"type": "string", "description": "For instructors, one sentence: how the game ends and who wins, including any early end."},
    },
    "additionalProperties": {"type": "string"},  # free text the model may add (notes) is ignored
}

SYSTEM = skill_prompt("engine-generator")  # the agent's instructions: skills/engine-generator/prompt.md


@dataclass
class EngineResult:
    engine_id: str
    manifest: dict[str, Any]
    files: dict[str, bytes]  # paths relative to the engine dir, ready for Library.put_engine
    pack: dict[str, Any]  # the example pack: a validated pack for the requested section
    report: GateReport
    attempts: list[Attempt]
    usage: dict[str, int]


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "engine"


def generate_engine(
    llm: StructuredLLM,
    request: dict[str, Any],
    concepts: dict[str, Any],
    extract: dict[str, Any],
    engine_id: str,
    ui_builder: Callable[[Path], list[str]] | None = None,
    max_retries: int = 2,
) -> EngineResult:
    """A new engine that passed every gate, with its files and a pack for the request's section."""
    spec = request["engine"]["new"]
    selected = request.get("concepts") or teachable_concepts(concepts)
    manifest = {
        "engine_id": engine_id,
        "name": spec["name"],
        "description": spec["description"],
        "builtin": False,
        "entry": "engine.py",
        "pack_schema": "pack.schema.json",
        "example_pack": "example-pack.json",
        "score_field": "score",
        "ui": "ui",
    }
    brief = spec.get("brief") or {}
    if brief.get("genre"):
        manifest["genre"] = brief["genre"]
    if brief:
        manifest["brief"] = brief
    envelope = pack_envelope(concepts, request, engine_id)
    work = Path(tempfile.mkdtemp(prefix="engine-gen-"))
    passed: dict[str, Any] = {}
    attempt = [0]

    def check(doc: dict[str, Any]) -> list[str]:
        problems = _doc_problems(doc)
        if problems:
            return problems
        doc["example_pack"].update(envelope)
        attempt[0] += 1
        engine_dir = work / f"attempt-{attempt[0]}"
        files = _engine_files(manifest | _manifest_part(doc), doc)
        _write(engine_dir, files)
        problems = _static_problems(doc["engine_py"])
        problems += [f"example pack: {p}" for p in selection_problems(doc["example_pack"], selected, concepts)]
        problems += brief_problems(doc["example_pack"], concepts, brief)
        if problems:
            return problems
        report = run_gates(engine_dir, doc["example_pack"], concepts, extract)
        if not report.passed:
            return report.issues
        if ui_builder is not None:
            ui_problems = ui_builder(engine_dir)
            if ui_problems:
                return [f"ui/Game.tsx: {p}" for p in ui_problems]
        content = pack_content(doc["example_pack"], concepts, uses_calculator=bool(CALCULATOR_IMPORT.search(doc["engine_py"])))
        final = manifest | _manifest_part(doc) | {"content": content}
        passed.update(dir=engine_dir, report=report, manifest=final)
        return []

    try:
        generated = llm.generate(
            system=[{"type": "text", "text": SYSTEM}, {"type": "text", "text": _reference_block()}],
            prompt=_prompt(request, concepts, extract, selected, envelope),
            schema=DOCUMENT_SCHEMA,
            check=check,
            max_retries=max_retries,
            task="engine",
        )
        engine_dir = passed["dir"]
        files = {str(p.relative_to(engine_dir)).replace("\\", "/"): p.read_bytes() for p in engine_dir.rglob("*") if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}
        return EngineResult(engine_id, passed["manifest"], files, generated.data["example_pack"], passed["report"], generated.attempts, generated.usage)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _manifest_part(doc: dict[str, Any]) -> dict[str, Any]:
    """What the document adds to the manifest: the rival's score field and the instructions."""
    return {k: doc[k] for k in ("score_field", "how_to_play", "tips", "move_names", "gameplay_loop", "win_condition")}


def _doc_problems(doc: dict[str, Any]) -> list[str]:
    from jsonschema import Draft202012Validator

    return [f"document: {'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in Draft202012Validator(DOCUMENT_SCHEMA).iter_errors(doc)]


CALCULATOR_IMPORT = re.compile(r"^\s*(from core\.(calculators|genetics)\b|import core\.(calculators|genetics)\b)", re.MULTILINE)


def brief_problems(pack: dict[str, Any], concepts: dict[str, Any], brief: dict[str, Any]) -> list[str]:
    """The example pack must be made of the content the approved brief names."""
    kinds = (brief.get("content") or {}).get("fact_kinds")
    if not kinds:
        return []
    kind_of = {f["id"]: f["kind"] for f in concepts.get("facts", [])}
    other = sorted({kind_of[f] for f in used_facts(pack) if f in kind_of} - set(kinds))
    return [f"example pack: the approved brief's content is {sorted(kinds)} facts, but the pack also uses {other} facts"] if other else []


def _static_problems(source: str) -> list[str]:
    problems = []
    uses_facts = re.search(r"\bpack\.facts\b|^\s*from core\.grounding import[^\n]*\bfact_request\b", source, re.MULTILINE)
    uses_calculator = CALCULATOR_IMPORT.search(source)
    if not (uses_facts or uses_calculator):
        problems.append(
            "engine.py must take its answers from the textbook: the pack's facts (self.pack.facts, explained with "
            "core.grounding.fact_request) or a calculator (core.calculators or core.genetics)"
        )
    if not re.search(r"^\s*(from core\.engine_base import|import core\.engine_base)", source, re.MULTILINE):
        problems.append("engine.py must subclass core.engine_base.BaseGame")
    for banned in ("import anthropic", "import requests", "import urllib", "import socket", "import subprocess", "from anthropic"):
        if banned in source:
            problems.append(f"engine.py must not use {banned.split()[-1]}: engines only compute game rules")
    return problems


def _engine_files(manifest: dict[str, Any], doc: dict[str, Any]) -> dict[str, bytes]:
    def js(value: Any) -> bytes:
        return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    return {
        "manifest.json": js(manifest),
        "engine.py": doc["engine_py"].encode("utf-8"),
        "pack.schema.json": js(doc["pack_schema"]),
        "example-pack.json": js(doc["example_pack"]),
        "ui/Game.tsx": doc["ui_game_tsx"].encode("utf-8"),
    }


def _write(folder: Path, files: dict[str, bytes]) -> None:
    for rel, data in files.items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def _reference_block() -> str:
    """Stable reference material (cached): the calculators, the contracts, the screen kit, and both
    reference engines with their screens, built with the kit."""
    parts = ["<calculators>\n" + json.dumps(calculators.describe(), indent=1) + "\n</calculators>"]
    for rel in CONTRACTS:
        parts.append(f'<contract file="{rel}">\n' + (ROOT / rel).read_text(encoding="utf-8") + "\n</contract>")
    parts.append(f'<screen_kit file="{SCREEN_KIT}">\n' + (ROOT / SCREEN_KIT).read_text(encoding="utf-8") + "\n</screen_kit>")
    for name, folder in EXAMPLES.items():
        for rel in ("manifest.json", "engine.py", "pack.schema.json", "example-pack.json", "ui/Game.tsx"):
            if rel == "ui/Game.tsx" and name not in SCREEN_REFERENCES:
                continue
            path = folder / rel
            if path.is_file():
                parts.append(f'<reference_engine name="{name}" file="{rel}">\n' + path.read_text(encoding="utf-8") + "\n</reference_engine>")
    return "\n\n".join(parts)


def _prompt(request: dict[str, Any], concepts: dict[str, Any], extract: dict[str, Any], selected: list[str], envelope: dict[str, Any]) -> str:
    spec = request["engine"]["new"]
    theme = request.get("theme") or {}
    used_passages = {p for c in concepts["concepts"] if c["id"] in selected for p in c["passages"]}
    passages = "\n".join(
        f'<passage id="{p["id"]}">\n{p["text"]}\n</passage>' for p in extract["passages"] if p["id"] in used_passages
    )
    lines = [
        f"Write a new engine called {spec['name']!r}.",
        f"Gameplay, in the instructor's words: {spec['description']}",
        f"Build its example pack for section {concepts['section']['number']} ({concepts['section']['title']}), titled {request['title']!r}, using only these concepts: {selected}.",
    ]
    if theme.get("species_name"):
        lines.append(f"If the game has an organism, it is the {theme['species_name']}: {theme.get('species_description', '')}")
    if spec.get("brief"):
        origin = "the game design made for this section" if spec["brief"].get("levels") else "game research, approved by the instructor"
        lines += ["", f"Build to this design brief, from {origin}:", *brief_lines(spec["brief"]), ""]
    if request.get("notes"):
        lines.append(f"Instructor notes: {request['notes']}")
    with_adapter = [c["id"] for c in concepts["concepts"] if c["id"] in selected and c.get("adapter")]
    lines.append(
        f"Selected concepts a calculator computes: {with_adapter}. Use their calculator only if the gameplay needs computed outcomes."
        if with_adapter
        else "No selected concept has a calculator: take every answer from the textbook facts."
    )
    lines += [
        "",
        f"The example pack's envelope is filled in for you; copy it as given:\n{json.dumps(envelope, indent=1)}",
        "",
        "Reply with one JSON object with the keys score_field, engine_py, pack_schema, example_pack, ui_game_tsx, how_to_play, tips, move_names, gameplay_loop, win_condition.",
        "",
        "<concept_map>\n" + json.dumps(concepts, indent=1) + "\n</concept_map>",
        "",
        f"<passages section=\"{concepts['section']['number']}\">\n{passages}\n</passages>",
    ]
    return "\n".join(lines)


def brief_lines(brief: dict[str, Any]) -> list[str]:
    """An engine brief as prompt lines."""
    content = brief.get("content") or {}
    lines = []
    if brief.get("genre"):
        lines.append(f"- Genre: {brief['genre']}")
    if content.get("fact_kinds"):
        lines.append(f"- Content: each pack is made of these kinds of textbook facts: {', '.join(content['fact_kinds'])}. The example pack uses only these kinds.")
    if content.get("calculators"):
        lines.append(f"- Calculators for computed questions: {', '.join(content['calculators'])}")
    if brief.get("answers"):
        lines.append(f"- How answers are derived: {brief['answers']}")
    if brief.get("objectives"):
        lines.append("- Learning objectives it teaches: " + "; ".join(brief["objectives"]))
    if brief.get("ui"):
        lines.append(f"- The screen: {brief['ui']}")
    for field, text in (brief.get("screen") or {}).items():
        lines.append(f"- Screen {field}: {text}")
    if brief.get("why"):
        lines.append(f"- Why it fits: {brief['why']}")
    if brief.get("inspirations"):
        lines.append(f"- Inspired by: {', '.join(brief['inspirations'])}")
    if brief.get("objective"):
        lines.append(f"- The one objective: {brief['objective']}")
    if brief.get("levels"):
        lines.append(
            "- Levels, in order. Implement each one: its task, its answers from exactly the named facts or calculator, "
            "and its retry feedback. Unlock the next level only when the student shows the level's mastery evidence on a "
            "fresh case (a correct answer to a case they haven't seen, never a lucky sample); they may keep practising "
            "after a mistake. Ask for claim-evidence-reasoning as each level says (reasoning_asked(action) and reasoning_prompt() in "
            "core.engine_base): none, once at the level's end (a look back at the level), or on each question:"
        )
        for n, level in enumerate(brief["levels"], 1):
            lines.append(
                f"  {n}. {level['title']} ({level['id']}, concept {level['concept']}): {level['task']} "
                f"Answers from {json.dumps(level['answer'], ensure_ascii=False)}. Mastery evidence: {level['mastery_evidence']} "
                f"Retry feedback: {level['retry_feedback']} Transfer variant: {level['transfer_variant']}"
                + f" Reasoning (CER): {level.get('reasoning', 'each')}."
                + (f" Chance: {level['randomness']}" if level.get("randomness") else "")
            )
    if brief.get("transfer_task"):
        lines.append(f"- The transfer task at the end: {brief['transfer_task']}")
    if brief.get("bypass_audit"):
        lines.append("- Shortcuts the rules must close: " + "; ".join(f"{b['shortcut']} (repair: {b['repair']})" for b in brief["bypass_audit"]))
    if brief.get("limits"):
        lines.append(f"- What the model leaves out: {brief['limits']}")
    return lines
