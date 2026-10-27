"""Generate a new engine from an instructor's description (development plan step 9).

Claude writes one JSON document: engine.py (a core.engine_base.BaseGame subclass plus
validate_pack), the engine's pack schema, an example pack for the requested section, and
ui/Game.tsx (the engine's React component). Bookkeeping is filled in here: the engine id,
the manifest, and the example pack's envelope (game, pack id, title, section, source,
license). The files are written to a scratch engine directory and must pass
core.sandbox.gates (conformance, the example pack, simulated games) and, when a UI builder
is given, the UI build. Every problem goes back to Claude for the next attempt.

Claude follows two complete reference engines written the same way: games/examples/cycle_sprint
(answers from the section's textbook facts) and games/examples/punnett_duel (answers from the
genetics calculator), plus the BaseGame, EnginePack, facts, and grounding contracts. An engine
takes its answers from the pack's facts, from a calculator, or both; the concept map shows which
the section offers.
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
from core.sandbox.gates import GateReport, run_gates

from .builders.base import pack_envelope, selection_problems
from .concept_map import teachable_concepts
from .llm import Attempt, StructuredLLM

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = {  # reference engines: answers from textbook facts, and from a calculator
    "cycle-sprint": ROOT / "games/examples/cycle_sprint",
    "punnett-duel": ROOT / "games/examples/punnett_duel",
}
CONTRACTS = ("core/engine_base.py", "core/engine_pack.py", "core/facts.py", "core/grounding.py")

DOCUMENT_SCHEMA = {
    "type": "object",
    "required": ["score_field", "engine_py", "pack_schema", "example_pack", "ui_game_tsx"],
    "properties": {
        "score_field": {"type": "string", "description": "The opponent_moves field the scripted rival maximizes."},
        "engine_py": {"type": "string", "minLength": 200, "description": "The complete engine.py source."},
        "pack_schema": {"type": "object", "description": "JSON Schema for the engine-specific part of a pack."},
        "example_pack": {"type": "object", "description": "A complete pack for the requested section."},
        "ui_game_tsx": {"type": "string", "minLength": 100, "description": "The complete ui/Game.tsx source."},
    },
    "additionalProperties": {"type": "string"},  # free text the model may add (notes) is ignored
}

SYSTEM = """\
You write game engines for an educational framework built on OpenStax Biology 2e. An engine \
is the rules of one kind of turn-based game a student plays against a rival; packs supply its \
content from one textbook section. You will get an instructor's description of the gameplay, \
the section's concept map, and two complete reference engines written the same way: Cycle Sprint \
(answers from textbook facts) and Punnett Duel (answers from the genetics calculator). Write a new \
engine for the described gameplay, plus a pack for the given section.

Hard rules (automatic checks enforce them; failures come back to you):
- engine.py defines `class Game(BaseGame)` from core.engine_base, with RULES (including \
"rounds") and the hooks setup, student_moves, apply_student, opponent_moves, \
apply_opponent_move, scores, view_state (end_round is optional), and a module-level \
`validate_pack(pack) -> list[str]`. Only import from the standard library and core.*.
- The textbook is the ground truth. Every answer comes from the section's textbook facts \
(self.pack.facts, a core.facts.FactBook: get, value, order, sequence, for_concept, of_kind) or, \
for concepts with an adapter, from a calculator (core.calculators, or core.genetics as in Punnett \
Duel). Never write answers, names, or numbers into the code or the pack: pack items name facts \
("fact": fact id) or calculator inputs, and the engine reads the answer from them. Most sections \
have no calculator; build on facts unless the gameplay needs computed outcomes.
- student_moves() lists every legal student action as a complete action dict, always \
including a way to continue (for example {"type": "pass"}). apply_student raises ValueError \
for anything illegal, including unknown action types, before changing any state. Call \
self.reasoning_bonus(action) first in actions that carry a prediction.
- Every student action that has a right answer returns an ExplanationRequest. For a fact-based \
answer use core.grounding.fact_request(self.pack, element_id, [fact ids], lead=..., \
misconception=...): its template quotes the textbook and passes the grounding check. For a \
calculator answer, build the ExplanationRequest as Punnett Duel does: the template cites passage ids \
from `allowed`, claims only fields of `facts` (the calculator output), and states no ratio or \
probability that is not in `facts` or a cited passage. Its "habitat" names request.habitat.id.
- opponent_moves() returns dicts with an "id" (include {"id": "pass"}) and a numeric score \
field named by score_field; a generic scripted rival picks the highest score.
- The game ends after RULES["rounds"] student actions (BaseGame handles this).
- The pack: an engine-specific schema in pack_schema; the example pack follows it. Every \
"passage", "passages", and "citations" value is a passage id from the concept map, every \
"concept", "misconception", and "fact" an id from it. Use only the selected concepts and their \
facts. Never use the concept map's out_of_scope terms. Any organism you invent is fictional, \
never human.
- ui/Game.tsx default-exports a React component `Game({ view, act, busy, error, passage })`: \
`view` is Game.view() (state is view.state, legal moves are view.student_moves), `act(action)` \
sends one action, `passage(id)` resolves a citation to its text. Use plain React and inline \
styles; import nothing except "react" and "./bridge" types.
- Keep it small and clear, like the reference."""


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
        files = _engine_files(manifest | {"score_field": doc["score_field"]}, doc)
        _write(engine_dir, files)
        problems = _static_problems(doc["engine_py"])
        problems += [f"example pack: {p}" for p in selection_problems(doc["example_pack"], selected, concepts)]
        if problems:
            return problems
        report = run_gates(engine_dir, doc["example_pack"], concepts, extract)
        if not report.passed:
            return report.issues
        if ui_builder is not None:
            ui_problems = ui_builder(engine_dir)
            if ui_problems:
                return [f"ui/Game.tsx: {p}" for p in ui_problems]
        passed.update(dir=engine_dir, report=report, manifest=manifest | {"score_field": doc["score_field"]})
        return []

    try:
        generated = llm.generate(
            system=[{"type": "text", "text": SYSTEM}, {"type": "text", "text": _reference_block()}],
            prompt=_prompt(request, concepts, extract, selected, envelope),
            schema=DOCUMENT_SCHEMA,
            check=check,
            max_retries=max_retries,
        )
        engine_dir = passed["dir"]
        files = {str(p.relative_to(engine_dir)).replace("\\", "/"): p.read_bytes() for p in engine_dir.rglob("*") if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}
        return EngineResult(engine_id, passed["manifest"], files, generated.data["example_pack"], passed["report"], generated.attempts, generated.usage)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _doc_problems(doc: dict[str, Any]) -> list[str]:
    from jsonschema import Draft202012Validator

    return [f"document: {'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in Draft202012Validator(DOCUMENT_SCHEMA).iter_errors(doc)]


def _static_problems(source: str) -> list[str]:
    problems = []
    uses_facts = re.search(r"\bpack\.facts\b|^\s*from core\.grounding import[^\n]*\bfact_request\b", source, re.MULTILINE)
    uses_calculator = re.search(r"^\s*(from core\.(calculators|genetics)\b|import core\.(calculators|genetics)\b)", source, re.MULTILINE)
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
    """Stable reference material (cached): the calculators, the contracts, and both reference engines."""
    parts = ["<calculators>\n" + json.dumps(calculators.describe(), indent=1) + "\n</calculators>"]
    for rel in CONTRACTS:
        parts.append(f'<contract file="{rel}">\n' + (ROOT / rel).read_text(encoding="utf-8") + "\n</contract>")
    for name, folder in EXAMPLES.items():
        for rel in ("engine.py", "pack.schema.json", "example-pack.json", "ui/Game.tsx"):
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
        "Reply with one JSON object with the keys score_field, engine_py, pack_schema, example_pack, ui_game_tsx.",
        "",
        "<concept_map>\n" + json.dumps(concepts, indent=1) + "\n</concept_map>",
        "",
        f"<passages section=\"{concepts['section']['number']}\">\n{passages}\n</passages>",
    ]
    return "\n".join(lines)
