"""When no existing engine fits part of the book, research a kind of game that would.

    proposals = research_new_game(llm, scope, ranking)

A research agent (Claude with the server-side web search tool) looks up game genres and
gameplay that suit what the scope teaches: game-based learning research, classroom games for
the topic, and mechanics from well-known turn-based games. It returns two or three designs,
best first. Each is an engine brief that engine generation reads (engine_gen.py):

    genre, name, description   the gameplay: each turn, the rival, scoring, the end
    content                    the textbook fact kinds and any calculators a pack is made of
    answers                    how the engine derives every answer from that content
    objectives                 the scope's learning objectives it teaches, word for word
    ui                         what the screen shows and what the student clicks
    why, inspirations, sources why it fits, and the pages it learned from

Checks keep it honest and buildable: every source must be a page its own searches returned,
every objective one the scope states, every calculator one the scope needs, and the content
must name fact kinds or a calculator. The instructor approves a design before anything is
generated; approval starts an ordinary `{"engine": {"new": {name, description, brief}}}` run.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from core import calculators
from core.facts import KINDS

from .engine_fit import KIND_LABELS, PATTERN_LABELS, Scope, scope_sections
from .llm import Attempt, StructuredLLM

MAX_SEARCHES = 8  # web searches per attempt ($10 per 1,000 searches)
WEB_SEARCH = {"type": "web_search_20260209", "name": "web_search", "max_uses": MAX_SEARCHES}

SYSTEM = """You are a game designer and learning scientist helping a biology instructor. None of their existing games fits part of OpenStax Biology 2e well, so you research and propose a new kind of game for it.

Use web search first. Look for evidence about what helps students learn this material (game-based learning studies, classroom games for these topics) and for game genres and mechanics that fit it (well-known turn-based board, card, puzzle, and strategy games). Then propose 2 or 3 designs, best first, each from a different genre.

Every design must be buildable in this framework:
- Turn-based, one student against an AI rival, played in a browser. No real-time action, physics, or dexterity.
- The textbook is the ground truth. Every answer comes from facts the textbook states, each stored with a word-for-word quote and typed by kind: {kinds}. A turn's science is a question whose answer is one of those facts (a term's meaning, a stage's position in an ordering, an item's category, a structure's function, a cause's effect, ...). {calculators}
- After each turn the rival explains the answer by quoting the textbook.
- One game covers one textbook section, finishes in about 6 to 16 rounds, and declares a winner.
- Fictional organisms only, never humans.

For each design give:
- genre: the genre or game family, e.g. "deck-building card game".
- name: a short title for the game.
- description: the gameplay as a designer's brief, 60 to 200 words: what the student does each turn, what the rival does, how points are scored, and how the game ends.
- content: {{"fact_kinds": [...], "calculators": [...]}}, what one pack of the game is made of. Pick fact kinds the sections state (their counts are listed), and calculators only from those offered.
- answers: how the engine derives each turn's correct answer and the wrong choices from that content, never from text the game writes itself (40 to 600 characters).
- objectives: the learning objectives it teaches, copied word for word from the sections.
- ui: what the screen shows and what the student clicks each turn (40 to 600 characters).
- why: 1 to 3 sentences tying it to the learning objectives and to what you found.
- inspirations: existing games or studies it borrows from.
- sources: the pages you relied on, as {{"title", "url"}}, using only URLs your searches returned.

A code generator builds the engine from your brief alone, so be concrete.

Answer with one JSON object: {{"proposals": [...]}}."""

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["proposals"],
    "properties": {
        "proposals": {
            "type": "array",
            "minItems": 1,
            "maxItems": 3,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["genre", "name", "description", "content", "answers", "objectives", "ui", "why", "sources"],
                "properties": {
                    "genre": {"type": "string", "minLength": 3},
                    "name": {"type": "string", "minLength": 2},
                    "description": {"type": "string", "minLength": 200, "maxLength": 1800},
                    "content": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["fact_kinds", "calculators"],
                        "properties": {
                            "fact_kinds": {"type": "array", "uniqueItems": True, "items": {"enum": sorted(KINDS)}},
                            "calculators": {"type": "array", "uniqueItems": True, "items": {"type": "string"}},
                        },
                    },
                    "answers": {"type": "string", "minLength": 40, "maxLength": 600},
                    "objectives": {"type": "array", "minItems": 1, "items": {"type": "string"}},
                    "ui": {"type": "string", "minLength": 40, "maxLength": 600},
                    "why": {"type": "string", "minLength": 20},
                    "inspirations": {"type": "array", "items": {"type": "string"}},
                    "sources": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["title", "url"],
                            "properties": {"title": {"type": "string"}, "url": {"type": "string"}},
                        },
                    },
                },
            },
        }
    },
}


@dataclass
class Research:
    proposals: list[dict[str, Any]]
    attempts: list[Attempt]
    usage: dict[str, int]
    searched: list[str]  # every URL the searches returned

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposals": self.proposals,
            "usage": self.usage,
            "attempts": len(self.attempts),
            "searches": self.usage.get("web_search_requests", 0),
        }


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().rstrip(".").lower()


def research_new_game(llm: StructuredLLM, scope: Scope, ranking: dict[str, Any], max_retries: int = 1) -> Research:
    """Two or three checked engine briefs for `scope` (filled by rank_engines). Raises
    GenerationError if Claude doesn't produce valid ones."""
    from jsonschema import Draft202012Validator

    needs = set(scope.needs)
    objectives = {_norm(o): o for s in scope.sections for o in s.get("learning_objectives", [])}
    searched: list[str] = []

    def collect(response: Any) -> None:
        searched.extend(searched_urls(response))

    def check(data: dict[str, Any]) -> list[str]:
        problems = [e.message for e in Draft202012Validator(SCHEMA).iter_errors(data)]
        if problems:
            return problems
        seen = {u.rstrip("/") for u in searched}
        known = set(calculators.operations())
        for i, p in enumerate(data["proposals"], start=1):
            content = p["content"]
            if not content["fact_kinds"] and not content["calculators"]:
                problems.append(f"design {i}'s content names no fact kinds and no calculators; every answer must come from one of them")
            unknown = sorted(set(content["calculators"]) - known)
            if unknown:
                problems.append(f"design {i} uses unknown calculators {unknown}")
            outside = sorted(set(content["calculators"]) & known - needs)
            if outside:
                problems.append(
                    f"design {i} uses calculators this part of the book doesn't need: {outside}"
                    + (f"; it needs only {sorted(needs)}" if needs else "; it needs none, so take every answer from facts")
                )
            stray = [o for o in p["objectives"] if _norm(o) not in objectives]
            if stray:
                problems.append(f"design {i} lists objectives the sections don't state: {stray}; copy them word for word from the sections")
            invented = [s["url"] for s in p["sources"] if s["url"].rstrip("/") not in seen]
            if invented:
                problems.append(f"design {i} cites URLs your searches did not return: {invented}; cite only pages from your search results")
        if len({p["genre"].strip().lower() for p in data["proposals"]}) < len(data["proposals"]):
            problems.append("give each design a different genre")
        return problems

    generated = llm.generate(
        system=SYSTEM.format(kinds=_kinds_text(), calculators=_calculators_text(needs)),
        prompt=_prompt(scope, ranking),
        schema=SCHEMA,
        check=check,
        max_retries=max_retries,
        tools=[WEB_SEARCH],
        structured=False,
        on_response=collect,
    )
    proposals = [
        {
            **p,
            "inspirations": p.get("inspirations", []),
            "description": p["description"].strip(),
            "objectives": [objectives[_norm(o)] for o in p["objectives"]],  # the book's exact wording
        }
        for p in generated.data["proposals"]
    ]
    return Research(proposals, generated.attempts, generated.usage, sorted(set(searched)))


def _kinds_text() -> str:
    return "; ".join(f"{KIND_LABELS[k]} ({k}: {', '.join(fields)})" for k, fields in KINDS.items())


def _calculators_text(needs: set[str]) -> str:
    if not needs:
        return "No calculator applies to this part of the book: use facts only, with an empty calculators list."
    listed = ", ".join(f"{PATTERN_LABELS.get(a, a)} ({a})" for a in sorted(needs))
    return f"This part of the book also has calculators that compute outcomes, which a design may use for computed questions: {listed}. Use no others."


URL = re.compile(r"https?://[^\s\"'<>)\]]+")


def searched_urls(response: Any) -> list[str]:
    """Every URL that search results brought into a response: web search result blocks, the
    output of dynamic filtering's code, and the citations on text blocks (but not the text
    itself, which is where the model writes its own claims)."""
    found: list[str] = []

    def walk(value: Any, in_text: bool) -> None:
        if hasattr(value, "model_dump"):
            value = value.model_dump()
        elif not isinstance(value, (dict, list, str)) and hasattr(value, "__dict__"):
            value = vars(value)
        if isinstance(value, dict):
            for k, v in value.items():
                if in_text and k == "text":
                    continue
                if k == "url" and isinstance(v, str):
                    found.append(v)
                else:
                    walk(v, in_text)
        elif isinstance(value, list):
            for v in value:
                walk(v, in_text)
        elif isinstance(value, str) and not in_text:
            found.extend(u.rstrip(".,;") for u in URL.findall(value))

    for block in getattr(response, "content", []):
        kind = block.get("type") if isinstance(block, dict) else getattr(block, "type", None)
        if kind == "text":
            walk(block, in_text=True)  # citations only
        elif kind not in ("thinking", "redacted_thinking"):
            walk(block, in_text=False)
    return found


def _prompt(scope: Scope, ranking: dict[str, Any]) -> str:
    engines = [{"name": e["name"], "gameplay": e["description"], "pre_score": e["score"]} for e in ranking["engines"]]
    return (
        f"Part of the book: {scope.label}.\n\n"
        f"Sections (fact counts are estimates unless taken from a concept map):\n{json.dumps(scope_sections(scope), ensure_ascii=False, indent=1)}\n\n"
        f"Existing games, none of which fits well (propose something different from these):\n{json.dumps(engines, ensure_ascii=False, indent=1)}"
    )
