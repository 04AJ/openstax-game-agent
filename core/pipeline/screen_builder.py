"""The screen builder: a screen design for a new kind of game the instructor described themself.

Game research decides a design's screen (its `screen`: layout, board, pieces, interaction,
focus, encoding; see game_research.SCREEN_FIELDS). When the instructor writes their own game
idea instead, nothing has, so this agent does, after the design stage and before engine
generation: from the instructor's gameplay and notes, the design brief, and the selected
concepts (their names and the kinds of facts and calculators they offer, never the facts
themselves). The engine generator then builds the screen to it (brief_lines' "Screen" lines).

The check is deterministic: the schema, no textbook answer or quote (the instructions'
answer check), no out-of-scope term, and no hex colors or image files (the kit draws
everything). The agent's instructions are skills/screen-builder/prompt.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from jsonschema import Draft202012Validator

from core.facts import FactBook
from core.instructions import _answer_problems

from .engine_gen import brief_lines
from .game_research import SCREEN_FIELDS
from .llm import Attempt, StructuredLLM
from .prompts import skill_prompt

SYSTEM = skill_prompt("screen-builder")  # the agent's instructions: skills/screen-builder/prompt.md
SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": list(SCREEN_FIELDS),
    "properties": {name: {"type": "string", "minLength": 20, "maxLength": 400} for name in SCREEN_FIELDS},
}
HEX = re.compile(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?\b")
FILES = re.compile(r"\b[\w-]+\.(?:png|jpe?g|gif|svg|webp|ttf|woff2?)\b", re.IGNORECASE)


@dataclass
class ScreenResult:
    screen: dict[str, str]
    attempts: list[Attempt] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)


def needs_screen(brief: dict[str, Any] | None) -> bool:
    """A brief without a researched screen design (the instructor described the game themself)."""
    return not (brief or {}).get("screen")


def build_screen(llm: StructuredLLM, request: dict[str, Any], concepts: dict[str, Any], brief: dict[str, Any] | None = None, max_retries: int = 2) -> ScreenResult:
    """A checked screen design for the request's new kind of game. Raises GenerationError when
    no valid design comes back."""

    def check(data: dict[str, Any]) -> list[str]:
        problems = [e.message for e in Draft202012Validator(SCHEMA).iter_errors(data)]
        return problems or screen_problems(data, concepts)

    generated = llm.generate(system=SYSTEM, prompt=_prompt(request, concepts, brief or {}), schema=SCHEMA, check=check, max_retries=max_retries, task="screen-design")
    return ScreenResult({name: generated.data[name] for name in SCREEN_FIELDS}, generated.attempts, generated.usage)


def screen_problems(screen: dict[str, str], concepts: dict[str, Any]) -> list[str]:
    """What a screen design may not say: answers, out-of-scope terms, colors, or files."""
    from core.validation.validate import scope_pattern

    text = " ".join(screen.get(name, "") for name in SCREEN_FIELDS)
    lowered = text.lower()
    problems = [p.replace("the instructions", "the screen design") for p in _answer_problems(lowered, concepts, None)]
    problems += [f"the screen design mentions {term!r}, which is outside this section" for term in sorted({m.group(0) for m in scope_pattern(concepts).finditer(lowered)})]
    if HEX.search(text):
        problems.append("the screen design names a hex color: name what a color stands for, and the kit picks it")
    if FILES.search(text):
        problems.append("the screen design names a file: the kit draws everything with shapes, color, and text")
    return list(dict.fromkeys(problems))


def _prompt(request: dict[str, Any], concepts: dict[str, Any], brief: dict[str, Any]) -> str:
    new = request["engine"]["new"]
    selected = request.get("concepts") or [c["id"] for c in concepts["concepts"]]
    facts = FactBook(concepts)
    lines = [
        f"Section {concepts['section']['number']}: {concepts['section']['title']}",
        "",
        f"The instructor's game: {new['name']}",
        new["description"],
    ]
    if request.get("notes"):
        lines += ["", f"The instructor's notes: {request['notes']}"]
    if brief:
        lines += ["", "The design brief the engine will be built to:", *brief_lines(brief)]
    lines += ["", "The selected concepts (what the game teaches; never put their answers on the screen design):"]
    for concept in concepts["concepts"]:
        if concept["id"] not in selected:
            continue
        kinds = sorted({f["kind"] for f in facts.for_concept(concept["id"])})
        source = f"computed by the {concept['adapter']} calculator" if concept.get("adapter") else f"facts of kinds: {', '.join(kinds) or 'none'}"
        lines.append(f"- {concept['name']} ({source})")
    lines += ["", f"Answer with one JSON object with {', '.join(SCREEN_FIELDS)}."]
    return "\n".join(lines)
