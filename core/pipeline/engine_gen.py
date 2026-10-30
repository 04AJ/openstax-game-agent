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
genetics calculator), plus the BaseGame, EnginePack, facts, and grounding contracts. An engine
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
from core.sandbox.gates import GateReport, run_gates

from .builders.base import pack_envelope, selection_problems, used_facts
from .concept_map import teachable_concepts
from .engine_content import pack_content
from .llm import Attempt, StructuredLLM

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = {  # reference engines: answers from textbook facts, and from a calculator
    "cycle-sprint": ROOT / "games/examples/cycle_sprint",
    "punnett-duel": ROOT / "games/examples/punnett_duel",
}
CONTRACTS = ("core/engine_base.py", "core/engine_pack.py", "core/facts.py", "core/grounding.py")

DOCUMENT_SCHEMA = {
    "type": "object",
    "required": ["score_field", "engine_py", "pack_schema", "example_pack", "ui_game_tsx", "how_to_play", "move_names", "gameplay_loop", "win_condition"],
    "properties": {
        "score_field": {"type": "string", "description": "The opponent_moves field the scripted rival maximizes."},
        "engine_py": {"type": "string", "minLength": 200, "description": "The complete engine.py source."},
        "pack_schema": {"type": "object", "description": "JSON Schema for the engine-specific part of a pack."},
        "example_pack": {"type": "object", "description": "A complete pack for the requested section."},
        "ui_game_tsx": {"type": "string", "minLength": 100, "description": "The complete ui/Game.tsx source."},
        "how_to_play": {
            "type": "array",
            "minItems": 3,
            "maxItems": 6,
            "description": "Instructions for students, step by step: the goal, a turn, scoring, the rival, how the game ends.",
            "items": {
                "type": "object",
                "required": ["title", "body"],
                "properties": {"title": {"type": "string"}, "body": {"type": "string"}},
                "additionalProperties": False,
            },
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
apply_opponent_move, scores, view_state (end_round is optional; if the rules can end the game before the last round or decide the winner other than by score, also write finished() -> bool and winner() -> "student" | "opponent" | "tie" | None instead of padding the game with forced passes), and a module-level \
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
- how_to_play: 3 to 6 steps ({title, body}) that teach a student who has never seen the game: the goal, what they do on a turn (every kind of move, by the name its button has on your screen), how points are scored, what the rival does, and how the game ends and who wins. Short sentences in plain words. Every number that is a RULES value is a placeholder: "{rounds}", "+{correct_points}", never the number itself. Describe rules, never content: no textbook answer, quote, term meaning, or stage order, and no example taken from the section. Don't add a claim-evidence-reasoning step; the play page adds it when the settings turn it on. move_names maps every student move type in student_moves() to that button's name, for example {"answer": "Answer", "pass": "Pass this round"}. gameplay_loop (two or three sentences: what the student does each round, what the rival does, how points are scored) and win_condition (one sentence: how the game ends and who wins, including any early end from finished()/winner()) describe the game for the instructor, under the same rules: placeholders for RULES numbers, no content. Both reference manifests show the style.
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
        )
        engine_dir = passed["dir"]
        files = {str(p.relative_to(engine_dir)).replace("\\", "/"): p.read_bytes() for p in engine_dir.rglob("*") if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts}
        return EngineResult(engine_id, passed["manifest"], files, generated.data["example_pack"], passed["report"], generated.attempts, generated.usage)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _manifest_part(doc: dict[str, Any]) -> dict[str, Any]:
    """What the document adds to the manifest: the rival's score field and the instructions."""
    return {k: doc[k] for k in ("score_field", "how_to_play", "move_names", "gameplay_loop", "win_condition")}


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
    """Stable reference material (cached): the calculators, the contracts, and both reference engines."""
    parts = ["<calculators>\n" + json.dumps(calculators.describe(), indent=1) + "\n</calculators>"]
    for rel in CONTRACTS:
        parts.append(f'<contract file="{rel}">\n' + (ROOT / rel).read_text(encoding="utf-8") + "\n</contract>")
    for name, folder in EXAMPLES.items():
        for rel in ("manifest.json", "engine.py", "pack.schema.json", "example-pack.json", "ui/Game.tsx"):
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
        lines += ["", "The instructor approved this design brief from game research. Build to it:", *brief_lines(spec["brief"]), ""]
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
        "Reply with one JSON object with the keys score_field, engine_py, pack_schema, example_pack, ui_game_tsx, how_to_play, move_names, gameplay_loop, win_condition.",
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
    if brief.get("why"):
        lines.append(f"- Why it fits: {brief['why']}")
    if brief.get("inspirations"):
        lines.append(f"- Inspired by: {', '.join(brief['inspirations'])}")
    return lines
