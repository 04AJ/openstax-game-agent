"""Add instructions on how to play to an engine that has none (engines generated before they were required).
Claude reads the engine (its manifest, engine.py, and ui/Game.tsx) and writes only the
how_to_play steps, move_names, gameplay_loop, and win_condition, in the style of the reference engines. A copy of the engine
with those instructions must pass every sandbox gate, including the instructions gate, on a
pack the engine already has; problems go back to Claude for another try. The result is the
engine's manifest with the instructions added, saved by the caller as the engine's next draft
version. This is a small call compared with generating the engine again.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.instructions import BODY_MAX, MAX_STEPS, MIN_STEPS, TITLE_MAX
from core.sandbox.gates import run_gates

from .engine_gen import DOCUMENT_SCHEMA, EXAMPLES
from .llm import Attempt, StructuredLLM

INSTRUCTION_KEYS = ("how_to_play", "move_names", "gameplay_loop", "win_condition")

SCHEMA = {
    "type": "object",
    "required": list(INSTRUCTION_KEYS),
    "properties": {k: DOCUMENT_SCHEMA["properties"][k] for k in INSTRUCTION_KEYS},
    "additionalProperties": False,
}

SYSTEM = f"""\
You write the instructions on how to play for an educational game engine built on OpenStax \
Biology 2e: a turn-based game a student plays against a rival. You get the engine's code and \
screen. Reply with how_to_play, move_names, gameplay_loop, and win_condition only.

- how_to_play: {MIN_STEPS} to {MAX_STEPS} steps ({{title, body}}; titles up to {TITLE_MAX} \
characters, bodies up to {BODY_MAX}) that teach a student who has never seen the game: the goal, \
what they do on a turn (every kind of move, by the name its button has on the screen), how points \
are scored, what the rival does, and how the game ends and who wins. Short sentences in plain \
words, true to what the code does.
- Every number that is a RULES value is a placeholder: "{{rounds}}", "+{{correct_points}}", never \
the number itself.
- Describe rules, never content: no textbook answer, quote, term meaning, or stage order, and no \
example taken from the section.
- Don't add a claim-evidence-reasoning step; the play page adds it when the settings turn it on.
- move_names maps every student move type in student_moves() (the action's "type") to its \
button's name on the screen.
- gameplay_loop: two or three sentences for the instructor: what the student does each round, \
what the rival does, and how points are scored. win_condition: one sentence on how the game ends \
and who wins, including any early end. The same rules apply to both.

Automatic checks enforce these rules; problems come back to you."""


@dataclass
class InstructionsResult:
    manifest: dict[str, Any]  # the engine's manifest with the instructions added
    attempts: list[Attempt]
    usage: dict[str, int]


def write_instructions(
    llm: StructuredLLM,
    engine_dir: Path,
    pack: dict[str, Any],
    concepts: dict[str, Any],
    extract: dict[str, Any],
    max_retries: int = 2,
) -> InstructionsResult:
    """The engine's manifest with checked instructions added. Raises GenerationError if Claude
    doesn't produce instructions that pass."""
    manifest = json.loads((engine_dir / "manifest.json").read_text(encoding="utf-8"))
    work = Path(tempfile.mkdtemp(prefix="instructions-"))
    copy = work / "engine"
    shutil.copytree(engine_dir, copy, ignore=shutil.ignore_patterns("__pycache__", "dist", "node_modules"))

    def check(doc: dict[str, Any]) -> list[str]:
        (copy / "manifest.json").write_text(json.dumps(manifest | doc, ensure_ascii=False, indent=2), encoding="utf-8")
        return run_gates(copy, pack, concepts, extract, seeds=2).issues

    try:
        generated = llm.generate(system=SYSTEM, prompt=_prompt(engine_dir, manifest), schema=SCHEMA, check=check, max_retries=max_retries)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return InstructionsResult(manifest | generated.data, generated.attempts, generated.usage)


def _prompt(engine_dir: Path, manifest: dict[str, Any]) -> str:
    about = {k: manifest[k] for k in ("name", "description", "genre", "brief") if manifest.get(k)}
    parts = [f"Write the instructions for this engine:\n{json.dumps(about, ensure_ascii=False, indent=1)}"]
    for rel in ("engine.py", "ui/Game.tsx"):
        path = engine_dir / rel
        if path.is_file():
            parts.append(f'<engine_file name="{rel}">\n{path.read_text(encoding="utf-8")}\n</engine_file>')
    for name, folder in EXAMPLES.items():
        ref = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        style = {k: ref[k] for k in INSTRUCTION_KEYS}
        parts.append(f'<reference_instructions engine="{name}">\n{json.dumps(style, ensure_ascii=False, indent=1)}\n</reference_instructions>')
    return "\n\n".join(parts)
