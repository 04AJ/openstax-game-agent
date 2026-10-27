"""When no existing engine fits part of the book, research a kind of game that would.

    proposals = research_new_game(llm, scope, ranking)

A research agent (Claude with the server-side web search tool) looks up game genres and
gameplay that suit what the scope teaches: game-based learning research, genetics games that
work in classrooms, and mechanics from well-known turn-based games. It returns two or three
designs, best first, each written as the gameplay description a new-engine run takes, plus
why it fits and the pages it learned from.

Checks keep it honest and buildable: every source must be a page its own searches returned,
every pattern it plans to use must be one the scope teaches and an adapter computes, and each
design must be turn-based, student against a rival. The instructor approves a design before
anything is generated; approval starts an ordinary `{"engine": {"new": ...}}` run.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from core import calculators

from .engine_fit import PATTERN_LABELS, Scope
from .llm import Attempt, StructuredLLM

MAX_SEARCHES = 8  # web searches per attempt ($10 per 1,000 searches)
WEB_SEARCH = {"type": "web_search_20260209", "name": "web_search", "max_uses": MAX_SEARCHES}

SYSTEM = """You are a game designer and learning scientist helping a biology instructor. None of their existing games fits part of OpenStax Biology 2e well, so you research and propose a new kind of game for it.

Use web search first. Look for evidence about what helps students learn these inheritance patterns (game-based learning studies, genetics games used in classrooms) and for game genres and mechanics that fit them (well-known turn-based board, card, puzzle, and strategy games). Then propose 2 or 3 designs, best first, each from a different genre.

Every design must be buildable in this framework:
- Turn-based, one student against an AI rival, played in a browser. No real-time action, physics, or dexterity.
- Every answer comes from genetics calculators for these patterns only: {patterns}. A turn's science is a cross or test cross whose outcome (phenotype ratios, probabilities) the student predicts or uses. Never rely on anything else (no dihybrid crosses, linkage, epistasis, pedigrees, or population genetics).
- The rival can explain each cross and cite the textbook.
- One game covers one textbook section, finishes in about 6 to 16 rounds, and declares a winner.
- Fictional species only, never humans.

For each design give:
- genre: the genre or game family, e.g. "deck-building card game".
- name: a short title for the game.
- description: the gameplay as a designer's brief, 60 to 200 words: what the student does each turn (including where they predict a cross), what the rival does, how points are scored, and how the game ends. A code generator will build the engine from this text alone.
- patterns: the adapter names it uses, from: {adapters}.
- why: 1 to 3 sentences tying it to the sections' learning objectives and to what you found.
- inspirations: existing games or studies it borrows from.
- sources: the pages you relied on, as {{"title", "url"}}, using only URLs your searches returned.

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
                "required": ["genre", "name", "description", "patterns", "why", "sources"],
                "properties": {
                    "genre": {"type": "string", "minLength": 3},
                    "name": {"type": "string", "minLength": 2},
                    "description": {"type": "string", "minLength": 200, "maxLength": 1800},
                    "patterns": {"type": "array", "minItems": 1, "items": {"type": "string"}},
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


def research_new_game(llm: StructuredLLM, scope: Scope, ranking: dict[str, Any], max_retries: int = 1) -> Research:
    """Two or three checked game designs for `scope` (filled by rank_engines). Raises
    GenerationError if Claude doesn't produce valid ones."""
    from jsonschema import Draft202012Validator

    needs = set(scope.needs)
    if not needs:
        raise ValueError("this scope teaches no pattern an adapter can compute, so no game can be built for it")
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
            unknown = sorted(set(p["patterns"]) - known)
            if unknown:
                problems.append(f"design {i} uses unknown adapters {unknown}; use only {sorted(known)}")
            outside = sorted(set(p["patterns"]) & known - needs)
            if outside:
                problems.append(f"design {i} uses patterns this part of the book doesn't teach: {outside}; it teaches {sorted(needs)}")
            invented = [s["url"] for s in p["sources"] if s["url"].rstrip("/") not in seen]
            if invented:
                problems.append(f"design {i} cites URLs your searches did not return: {invented}; cite only pages from your search results")
        if len({p["genre"].strip().lower() for p in data["proposals"]}) < len(data["proposals"]):
            problems.append("give each design a different genre")
        return problems

    patterns = ", ".join(f"{PATTERN_LABELS[a]} ({a})" for a in sorted(needs))
    generated = llm.generate(
        system=SYSTEM.format(patterns=patterns, adapters=", ".join(sorted(needs))),
        prompt=_prompt(scope, ranking),
        schema=SCHEMA,
        check=check,
        max_retries=max_retries,
        tools=[WEB_SEARCH],
        structured=False,
        on_response=collect,
    )
    proposals = [{**p, "inspirations": p.get("inspirations", []), "description": p["description"].strip()} for p in generated.data["proposals"]]
    return Research(proposals, generated.attempts, generated.usage, sorted(set(searched)))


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
    sections = [
        {
            "section": s["number"],
            "title": s["title"],
            "learning_objectives": s["learning_objectives"],
            "patterns": [PATTERN_LABELS[a] for a in scope.section_patterns.get(s["number"], {}).get("patterns", []) if a in PATTERN_LABELS],
        }
        for s in scope.sections
        if scope.section_patterns.get(s["number"], {}).get("patterns")
    ][:40]
    engines = [{"name": e["name"], "gameplay": e["description"], "fit_score": e["score"]} for e in ranking["engines"]]
    return (
        f"Part of the book: {scope.label}.\n\n"
        f"Sections that teach computable patterns:\n{json.dumps(sections, ensure_ascii=False, indent=1)}\n\n"
        f"Existing games, none of which fits well (propose something different from these):\n{json.dumps(engines, ensure_ascii=False, indent=1)}"
    )
