"""Pipeline stage 4: the game design for a new kind of game (Xinghe's concept-game-mapper).

Before the engine generator writes a new engine, the concept-game-mapper designs the game:
one observable objective and its transfer task, a mechanic from its pool of simple games
whose recurring decision enacts the concept, scored for fit, audited for shortcuts, and a
short progression of levels, each gated on mastery evidence. Its instructions are Xinghe's
skill sent unchanged (skills/concept-game-mapper/SKILL.md and its references/); "the supplied
chapter" is the section's concept map and its passages. The request asks for JSON that follows
core/schema/game-design.schema.json, built only from the concept map's concepts, facts and
calculators. There are no misconceptions: the format has no field for them.

The mapper answers one of three ways (task `design`):
    selected      a design, checked by core/validation/design.py against the concept map;
    needs_scout   no pool card fits: its handoff packet goes to Xinghe's game-idea-scout (task
                  `scout`, with web search), whose source-backed cards come back to the mapper
                  (task `design-scouted`), which must then select one or say no_match;
    no_match      a hard stop: the run fails, naming the missing mechanic.

`design_to_brief` turns the design into the engine brief the engine generator builds to (genre
and sources from the mechanic's card, content from the facts and calculators the levels use,
objectives word for word from the concept map, and the levels themselves).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from core import calculators
from core.facts import FactBook
from core.schema import load_schema
from core.validation.design import validate_design

from .game_research import WEB_SEARCH, searched_urls
from .llm import Attempt, GenerationError, StructuredLLM
from .prompts import SKILLS

MAPPER = SKILLS / "concept-game-mapper"
SCOUT = SKILLS / "game-idea-scout"
POOL = json.loads((MAPPER / "references/game-pool.json").read_text(encoding="utf-8"))
CONSTRAINTS = {"audience": "introductory college biology students", "medium": "a web game played in the browser against a rival", "minutes": "15-20"}


def _skill_text(folder: Path, references: list[str]) -> str:
    """A skill's SKILL.md and its references, unchanged, as one system prompt."""
    parts = [(folder / "SKILL.md").read_text(encoding="utf-8")]
    for rel in references:
        parts.append(f'<reference file="{rel}">\n' + (folder / rel).read_text(encoding="utf-8") + "\n</reference>")
    return "\n\n".join(parts)


MAPPER_SYSTEM = _skill_text(MAPPER, ["references/pool-guide.md", "references/design-contract.md", "references/game-pool.json"])
SCOUT_SYSTEM = _skill_text(SCOUT, ["references/research-protocol.md"])

HANDOFF = {
    "type": "object",
    "required": ["objective", "concept_model", "constraints", "rejected_candidates", "missing_thinking_action", "scout_instruction"],
    "properties": {
        "objective": {"type": "string"},
        "concept_model": {"type": "string"},
        "constraints": {"type": "object"},
        "rejected_candidates": {"type": "array", "items": {"type": "object", "required": ["id", "reason"], "properties": {"id": {"type": "string"}, "reason": {"type": "string"}}}},
        "missing_thinking_action": {"type": "string"},
        "misleading_analogies": {"type": "array", "items": {"type": "string"}},
        "scout_instruction": {"type": "string"},
    },
}
MAPPER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["status"],
    "properties": {
        "status": {"enum": ["selected", "needs_scout", "no_match"]},
        "design": load_schema("game-design"),
        "handoff": HANDOFF,
        "missing_mechanic": {"type": "string", "description": "no_match: the reasoning operation no available mechanic supports."},
        "reason": {"type": "string"},
    },
    "allOf": [
        {"if": {"properties": {"status": {"const": "selected"}}}, "then": {"required": ["design"]}},
        {"if": {"properties": {"status": {"const": "needs_scout"}}}, "then": {"required": ["handoff"]}},
        {"if": {"properties": {"status": {"const": "no_match"}}}, "then": {"required": ["missing_mechanic"]}},
    ],
}
CARD = {
    "type": "object",
    "required": ["id", "title", "family", "thinking_action", "observed_mechanic", "sources", "adaptation"],
    "properties": {
        "id": {"type": "string", "pattern": "^[a-z0-9]+(-[a-z0-9]+)*$"},
        "title": {"type": "string"},
        "family": {"type": "string"},
        "thinking_action": {"type": "string"},
        "observed_mechanic": {"type": "string"},
        "sources": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["url"], "properties": {"url": {"type": "string"}}}},
        "reception": {"type": "object"},
        "adaptation": {"type": "object"},
    },
}
SCOUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["status", "cards", "objective"],
    "properties": {
        "status": {"enum": ["candidates_found", "provisional", "no_match"]},
        "objective": {"type": "string"},
        "cards": {"type": "array", "items": CARD},
        "exclusions": {"type": "array", "items": {"type": "object", "properties": {"title": {"type": "string"}, "reason": {"type": "string"}}}},
        "notes": {"type": "string"},
    },
}


class NoMatch(GenerationError):
    """The mapper (after the scout, if it ran) found no mechanic that fits: a hard stop."""


@dataclass
class DesignResult:
    design: dict[str, Any]
    brief: dict[str, Any]
    scouted: list[dict[str, Any]]  # cards the scout returned (empty when the pool had a fit)
    attempts: list[Attempt] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)


def design_game(llm: StructuredLLM, request: dict[str, Any], concepts: dict[str, Any], extract: dict[str, Any], max_retries: int = 2) -> DesignResult:
    """A checked design for the request's new kind of game, and the engine brief made from it.
    Raises NoMatch when no mechanic fits, and GenerationError when no valid design comes back."""
    selected = request.get("concepts") or [c["id"] for c in concepts["concepts"]]
    content = (request["engine"]["new"].get("brief") or {}).get("content") or {}  # a researched brief the instructor approved
    attempts: list[Attempt] = []
    usage: dict[str, int] = {}

    def spend(generated: Any) -> Any:
        attempts.extend(generated.attempts)
        for k, v in generated.usage.items():
            usage[k] = usage.get(k, 0) + v
        return generated.data

    prompt = _mapper_prompt(request, concepts, extract, selected)
    first = spend(llm.generate(system=MAPPER_SYSTEM, prompt=prompt, schema=MAPPER_SCHEMA, check=_mapper_check(concepts, selected, {}, True, content), max_retries=max_retries, task="design"))
    scouted: list[dict[str, Any]] = []
    answer = first
    if first["status"] == "needs_scout":
        searched: list[str] = []
        scout = spend(llm.generate(
            system=SCOUT_SYSTEM,
            prompt=_scout_prompt(first["handoff"]),
            schema=SCOUT_SCHEMA,
            check=_scout_check(searched),
            max_retries=max_retries,
            tools=[WEB_SEARCH],
            structured=False,
            on_response=lambda response: searched.extend(searched_urls(response)),
            task="scout",
        ))
        if scout["status"] == "no_match" or not scout["cards"]:
            raise NoMatch("no mechanic fits: the game-idea-scout found no candidate for " + repr(first["handoff"]["missing_thinking_action"]), attempts)
        scouted = scout["cards"]
        prompt2 = prompt + "\n\n<scout_result>\n" + json.dumps(scout, ensure_ascii=False, indent=1) + "\n</scout_result>\n\n" + (
            "The game-idea-scout returned these cards for your handoff. Apply your same fit rubric and shortcut audit to them "
            "(and to the pool): select one, or return no_match. Don't hand off again."
        )
        cards = {c["id"]: c for c in scouted}
        answer = spend(llm.generate(system=MAPPER_SYSTEM, prompt=prompt2, schema=MAPPER_SCHEMA, check=_mapper_check(concepts, selected, cards, False, content), max_retries=max_retries, task="design-scouted"))
    if answer["status"] == "no_match":
        raise NoMatch(f"no mechanic fits: {answer['missing_mechanic']}" + (f" ({answer['reason']})" if answer.get("reason") else ""), attempts)
    design = answer["design"]
    return DesignResult(design, design_to_brief(design, concepts, {c["id"]: c for c in scouted}), scouted, attempts, usage)


# --------------------------------------------------------------------------- checks


def _mapper_check(concepts: dict[str, Any], selected: list[str], scout_cards: dict[str, Any], may_hand_off: bool, content: dict[str, Any]):
    pool = {c["id"]: c for c in POOL["games"]}
    kind_of = {f["id"]: f["kind"] for f in concepts.get("facts", [])}

    def check(doc: dict[str, Any]) -> list[str]:
        problems = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in Draft202012Validator(MAPPER_SCHEMA).iter_errors(doc)]
        if problems:
            return problems
        if doc["status"] == "needs_scout" and not may_hand_off:
            return ["the scout has already returned its cards: select a mechanic (a scout card or a pool card) or return no_match"]
        if doc["status"] != "selected":
            return []
        design = doc["design"]
        problems = [str(i) for i in validate_design(design, concepts) if i.level == "error"]
        card = design["mechanic"]["card"]
        if card not in pool and card not in scout_cards:
            problems.append(f"mechanic.card: {card!r} is not a card in the game pool" + (" or from the scout" if scout_cards else ""))
        elif pool.get(card, {}).get("decision_status") == "rejected_for_concept":
            problems.append(f"mechanic.card: {card!r} is a rejected card (kept as negative evidence), not a candidate")
        stray = sorted({lv["concept"] for lv in design["levels"]} - set(selected))
        if stray:
            problems.append(f"levels use concepts that weren't selected for this game: {stray}; use only {selected}")
        if content.get("fact_kinds"):  # stay within the content of the brief the instructor approved
            kinds = {kind_of[f] for lv in design["levels"] for f in lv["answer"].get("facts", []) if f in kind_of}
            if kinds - set(content["fact_kinds"]):
                problems.append(f"levels use {sorted(kinds - set(content['fact_kinds']))} facts, but the approved brief's content is {content['fact_kinds']} facts")
        if content:
            adapters = {lv["answer"]["adapter"] for lv in design["levels"] if "adapter" in lv["answer"]}
            if adapters - set(content["calculators"]):
                problems.append(f"levels use calculators {sorted(adapters - set(content['calculators']))} that the approved brief doesn't name ({content['calculators']})")
        return problems

    return check


def _scout_check(searched: list[str]):
    def check(doc: dict[str, Any]) -> list[str]:
        problems = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in Draft202012Validator(SCOUT_SCHEMA).iter_errors(doc)]
        if problems:
            return problems
        seen = {u.rstrip("/") for u in searched}
        for card in doc["cards"]:
            invented = [s["url"] for s in card["sources"] if s["url"].rstrip("/") not in seen]
            if invented:
                problems.append(f"card {card['id']!r} cites URLs your searches did not return: {invented}; cite only pages from your search results")
        if doc["status"] != "no_match" and not doc["cards"]:
            problems.append(f"status {doc['status']!r} needs at least one card")
        return problems

    return check


# --------------------------------------------------------------------------- prompts


def _mapper_prompt(request: dict[str, Any], concepts: dict[str, Any], extract: dict[str, Any], selected: list[str]) -> str:
    facts = FactBook(concepts)
    chosen = [c for c in concepts["concepts"] if c["id"] in selected]
    summary = [
        {
            "id": c["id"],
            "name": c["name"],
            "summary": c["summary"],
            "objectives": [concepts["learning_objectives"][i] for i in c["objectives"] if i < len(concepts["learning_objectives"])],
            "answer_source": "adapter" if c.get("adapter") else "facts",
            **({"adapter": c["adapter"], "problem_templates": c.get("problem_templates", [])} if c.get("adapter") else {}),
            "facts": [{"id": f["id"], "kind": f["kind"], "statement": f["statement"], "fields": f["fields"]} for f in facts.for_concept(c["id"])],
        }
        for c in chosen
    ]
    used = {p for c in chosen for p in c["passages"]}
    passages = "\n".join(f'<passage id="{p["id"]}">\n{p["text"]}\n</passage>' for p in extract["passages"] if p["id"] in used)
    adapters = [c["adapter"] for c in chosen if c.get("adapter")]
    described = [d for plugin in calculators.describe() for d in plugin["operations"] if d.get("name") in adapters]
    spec = request["engine"]["new"]
    section = concepts["section"]
    return "\n".join([
        f"Design a game for OpenStax Biology 2e section {section['number']} ({section['title']}).",
        "",
        "The supplied chapter is this section's concept map (below) and the passages its concepts cite. Use only what they "
        "state: every level's `concept` is one of these concept ids, and its `answer` is either that concept's adapter "
        "(`{\"adapter\": ..., \"asks\": [...]}`, for a concept whose answer_source is adapter) or some of that concept's fact ids "
        "(`{\"facts\": [...]}`). Games never compute or state a result any other way.",
        f"Constraints: {json.dumps(CONSTRAINTS)}.",
        f"The instructor asked for a game called {spec['name']!r}: {spec['description']}",
        *( [f"The instructor approved this researched brief; design within its content: {json.dumps(spec['brief'], ensure_ascii=False)}"] if spec.get("brief") else [] ),
        *( [f"Instructor notes: {request['notes']}"] if request.get("notes") else [] ),
        "",
        "Reply with one JSON object: {\"status\": \"selected\", \"design\": {...}} with the design following the game-design schema "
        "(kind \"game-design\", schema_version \"0.2\"); or {\"status\": \"needs_scout\", \"handoff\": {...}} with your handoff packet "
        "when no pool card fits; or {\"status\": \"no_match\", \"missing_mechanic\": \"...\", \"reason\": \"...\"}. Where a level uses "
        "chance, say where and why in its `randomness`. Don't include misconceptions: the format has no field for them. "
        "Don't write any code: the engine generator builds the game from your design.",
        "",
        "<concept_map>\n" + json.dumps(summary, ensure_ascii=False, indent=1) + "\n</concept_map>",
        *( ["", "<calculators>\n" + json.dumps(described, ensure_ascii=False, indent=1) + "\n</calculators>"] if described else [] ),
        "",
        f"<passages section=\"{section['number']}\">\n{passages}\n</passages>",
    ])


def _scout_prompt(handoff: dict[str, Any]) -> str:
    return (
        "The concept-game-mapper found no fit in its pool and handed off this packet. Research it as your skill says, "
        "and reply with one JSON object: {\"status\": \"candidates_found\" | \"provisional\" | \"no_match\", \"objective\": "
        "<the packet's objective, unchanged>, \"cards\": [cards with id, title, family, thinking_action, observed_mechanic, "
        "sources [{url, ...}], reception, adaptation], \"exclusions\": [{title, reason}], \"notes\": \"...\"}. "
        "Cite only URLs your searches returned.\n\n<handoff>\n" + json.dumps(handoff, ensure_ascii=False, indent=1) + "\n</handoff>"
    )


# --------------------------------------------------------------------------- the brief


def design_to_brief(design: dict[str, Any], concepts: dict[str, Any], scout_cards: dict[str, Any] | None = None) -> dict[str, Any]:
    """The engine brief (generation-request.schema.json's brief) the engine generator builds to."""
    card = {c["id"]: c for c in POOL["games"]}.get(design["mechanic"]["card"]) or (scout_cards or {}).get(design["mechanic"]["card"], {})
    facts = FactBook(concepts)
    by_id = {c["id"]: c for c in concepts["concepts"]}
    kinds: list[str] = []
    calcs: list[str] = []
    for level in design["levels"]:
        answer = level["answer"]
        if "adapter" in answer:
            calcs.append(answer["adapter"])
        for fact_id in answer.get("facts", []):
            fact = facts.by_id.get(fact_id)
            if fact:
                kinds.append(fact["kind"])
    objectives: list[str] = []
    for level in design["levels"]:
        for i in by_id.get(level["concept"], {}).get("objectives", []):
            if i < len(concepts["learning_objectives"]):
                objectives.append(concepts["learning_objectives"][i])
    answers = "; ".join(
        f"{lv['title']}: " + (
            f"the {lv['answer']['adapter']} calculator" + (f" ({', '.join(lv['answer']['asks'])})" if lv["answer"].get("asks") else "")
            if "adapter" in lv["answer"] else "textbook facts " + ", ".join(lv["answer"]["facts"])
        )
        for lv in design["levels"]
    )
    brief: dict[str, Any] = {
        "genre": card.get("family") or design["mechanic"]["card"],
        "design": {"name": design["title"], "description": design["mechanic"]["summary"]},
        "content": {"fact_kinds": list(dict.fromkeys(kinds)), "calculators": list(dict.fromkeys(calcs))},
        "answers": answers,
        "objectives": list(dict.fromkeys(objectives)),
        "ui": f"One interaction across every level: {design['mechanic']['summary']} The screen shows the current level's task and, after each answer, feedback tied to the model.",
        "why": design["mechanic"]["why_it_fits"],
        "inspirations": [card["title"]] if card.get("title") else [],
        "sources": [{"title": card.get("title", s["url"]), "url": s["url"]} for s in card.get("sources", []) if s.get("url")],
        "objective": design["objective"],
        "transfer_task": design["transfer_task"],
        "levels": [
            {k: level[k] for k in ("id", "title", "concept", "task", "answer", "mastery_evidence", "retry_feedback", "transfer_variant", "reasoning", "prerequisites", "randomness") if k in level}
            for level in design["levels"]
        ],
        "bypass_audit": design["bypass_audit"],
    }
    if design.get("limits"):
        brief["limits"] = design["limits"]
    return brief


__all__ = ["DesignResult", "NoMatch", "design_game", "design_to_brief"]
