"""Which existing engine best fits a section, chapter, or unit?

    scope = resolve_scope("chapter 12", index)      # or "12.2", "unit 3", "inheritance"
    result = rank_engines(scope, library)           # deterministic, instant, free
    result = claude_ranking(llm, scope, result)     # optional: Claude reorders, with a reason each

A scope's needs come from the book index (content/bio2e-index.json): how strongly each section
names each genetics adapter's inheritance pattern. A section that already has a pack in the
library uses its concept map instead, which is exact. An engine's abilities are the adapters
behind the concepts its packs actually use. The score is the share of the scope's needs the
engine has shown it can play, plus a little for already having a pack in the scope.

Claude never changes the scores, the patterns, or which engines exist; it only orders the
engines and explains, and may sketch a new kind of game when none fits. An engine scoring
FIT_SCORE or more fits; when none does, game_research.py researches a new kind of game.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

from core.genetics import ADAPTERS
from core.library import Library

from .builders.base import used_concepts
from .llm import StructuredLLM

# How an instructor would name each adapter's pattern.
PATTERN_LABELS: dict[str, str] = {
    "monohybrid_cross": "dominant and recessive alleles (monohybrid crosses)",
    "test_cross": "test crosses",
    "incomplete_dominance": "incomplete dominance",
    "codominance": "codominance",
    "multiple_alleles": "multiple alleles",
    "x_linked": "X-linked traits",
    "recessive_lethal": "recessive lethal alleles",
    "dominant_lethal": "dominant lethal alleles",
}

COVERAGE_POINTS = 85  # for playing every pattern the scope needs
BUILT_POINTS = 15  # for already having a pack for a section in the scope
FIT_SCORE = 60  # an engine at or above this fits; when none does, research a new kind of game (game_research.py)


class ScopeError(ValueError):
    """The query names no section, chapter, or unit in the book."""


@dataclass
class Scope:
    kind: str  # section | chapter | unit | search
    label: str
    sections: list[dict[str, Any]]  # index entries
    needs: dict[str, float] = field(default_factory=dict)  # adapter -> weight
    section_patterns: dict[str, dict[str, Any]] = field(default_factory=dict)  # number -> {adapters, source}

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "label": self.label,
            "sections": [
                {"number": s["number"], "title": s["title"], **self.section_patterns.get(s["number"], {"patterns": [], "source": "text"})}
                for s in self.sections
            ],
            "patterns": [
                {"adapter": a, "label": PATTERN_LABELS.get(a, a), "weight": round(w, 2)}
                for a, w in sorted(self.needs.items(), key=lambda kv: (-kv[1], kv[0]))
            ],
        }


# --------------------------------------------------------------------------- scope


def resolve_scope(query: str, index: dict[str, Any]) -> Scope:
    """"12.2" is a section, "12" or "chapter 12" a chapter, "unit 3" a unit; any other text is
    matched against unit, chapter, and section titles and glossary terms."""
    q = query.strip()
    sections = index["sections"]
    if not q:
        raise ScopeError("type a section (12.2), a chapter (12), a unit (unit 3), or a topic")
    if re.fullmatch(r"(?:section\s*|§\s*)?\d+\.\d+", q, re.IGNORECASE):
        number = re.search(r"\d+\.\d+", q).group()
        found = [s for s in sections if s["number"] == number]
        if not found:
            raise ScopeError(f"there is no section {number} in Biology 2e")
        return Scope("section", f"§{number} {found[0]['title']}", found)
    if m := re.fullmatch(r"(?:ch(?:apter)?\.?\s*)?(\d+)", q, re.IGNORECASE):
        found = [s for s in sections if s["chapter"]["number"] == int(m.group(1))]
        if not found:
            raise ScopeError(f"there is no chapter {m.group(1)} in Biology 2e")
        return Scope("chapter", f"Chapter {m.group(1)}: {found[0]['chapter']['title']}", found)
    if m := re.fullmatch(r"u(?:nit)?\.?\s*(\d+)", q, re.IGNORECASE):
        found = [s for s in sections if s["unit"]["number"] == int(m.group(1))]
        if not found:
            raise ScopeError(f"there is no unit {m.group(1)} in Biology 2e")
        return Scope("unit", f"Unit {m.group(1)}: {found[0]['unit']['title']}", found)

    needle = q.lower()
    for level in ("unit", "chapter"):
        found = [s for s in sections if needle in s[level]["title"].lower()]
        if found and len({s[level]["number"] for s in found}) == 1:
            label = f"{level.title()} {found[0][level]['number']}: {found[0][level]['title']}"
            return Scope(level, label, found)
    found = [s for s in sections if needle in s["title"].lower() or any(needle in t.lower() for t in s["terms"])]
    if not found:
        raise ScopeError(f'no unit, chapter, section, or glossary term matches "{q}"')
    return Scope("search", f'Sections about "{q}"', found)


def section_weight(count: int) -> float:
    """How much a section needs a pattern it names `count` times: one passing mention counts a
    little, and the weight stops growing at about ten mentions."""
    return min(1.0, math.log2(1 + count) / math.log2(11)) if count > 0 else 0.0


def mapped_sections(library: Library) -> dict[str, set[str]]:
    """Sections with a pack in the library -> the adapters their concept maps compute."""
    out: dict[str, set[str]] = {}
    for entry in library.list("packs"):
        concepts = library.read(entry, "concepts.json")
        number = concepts["section"]["number"]
        out.setdefault(number, set()).update(c["adapter"] for c in concepts["concepts"] if c.get("adapter"))
    return out


def fill_needs(scope: Scope, library: Library) -> Scope:
    mapped = mapped_sections(library)
    needs: dict[str, float] = {}
    for s in scope.sections:
        if s["number"] in mapped:
            weights = {a: 1.0 for a in mapped[s["number"]]}
            source = "concept map"
        else:
            weights = {a: section_weight(n) for a, n in s.get("signals", {}).items() if a in ADAPTERS}
            source = "text"
        scope.section_patterns[s["number"]] = {"patterns": sorted(weights, key=lambda a: -weights[a]), "source": source}
        for a, w in weights.items():
            needs[a] = needs.get(a, 0.0) + w
    scope.needs = needs
    return scope


# --------------------------------------------------------------------------- engines


def engine_profiles(library: Library) -> list[dict[str, Any]]:
    """Every engine (latest version): what it is, and the adapters and sections its packs use."""
    plays: dict[str, set[str]] = {}
    built: dict[str, set[str]] = {}
    for entry in library.list("packs"):
        pack = library.read(entry)
        concepts = library.read(entry, "concepts.json")
        adapters = {c["id"]: c.get("adapter") for c in concepts["concepts"]}
        engine = pack["game"]
        plays.setdefault(engine, set()).update(a for c in used_concepts(pack) if (a := adapters.get(c)))
        built.setdefault(engine, set()).add(pack["section"])
    profiles = []
    for entry in library.list("engines"):
        manifest = library.read(entry)
        profiles.append(
            {
                "id": entry.id,
                "version": entry.version,
                "name": entry.name,
                "status": entry.status,
                "builtin": bool(manifest.get("builtin")),
                "description": manifest.get("description", ""),
                "adapters": sorted(plays.get(entry.id, set())),
                "sections": sorted(built.get(entry.id, set())),
            }
        )
    return profiles


def rank_engines(scope: Scope, library: Library) -> dict[str, Any]:
    """Every engine, best fit first, with its score (0-100), the scope's patterns it plays and
    misses, the scope's sections it already has packs for, and a one-line reason."""
    fill_needs(scope, library)
    total = sum(scope.needs.values())
    in_scope = {s["number"] for s in scope.sections}
    ranked = []
    for e in engine_profiles(library):
        plays = set(e["adapters"])
        covered = sum(w for a, w in scope.needs.items() if a in plays)
        coverage = covered / total if total else 0.0
        built_for = sorted(set(e["sections"]) & in_scope)
        score = round(COVERAGE_POINTS * coverage + (BUILT_POINTS if built_for and total else 0))
        ranked.append(
            {
                **e,
                "score": score,
                "fits": score >= FIT_SCORE,
                "covers": [a for a in _by_need(scope) if a in plays],
                "missing": [a for a in _by_need(scope) if a not in plays],
                "built_for": built_for,
                "reason": _reason(scope, e, plays, built_for),
            }
        )
    ranked.sort(key=lambda r: (-r["score"], r["status"] != "approved", not r["builtin"], r["name"].lower()))
    note = None
    if not total:
        note = (
            "Nothing in this scope names an inheritance pattern the genetics adapters can compute, "
            "so it can't become a game yet: every answer in a game must come from an adapter."
        )
    fits = bool(total) and any(r["fits"] for r in ranked)
    return {"scope": scope.to_dict(), "engines": ranked, "note": note, "fits": fits, "fit_score": FIT_SCORE, "claude": None}


def _by_need(scope: Scope) -> list[str]:
    return [a for a, _ in sorted(scope.needs.items(), key=lambda kv: (-kv[1], kv[0]))]


def _reason(scope: Scope, engine: dict[str, Any], plays: set[str], built_for: list[str]) -> str:
    needed = _by_need(scope)
    if not needed:
        return "This scope has no computable patterns."
    if not engine["adapters"]:
        return "Has no packs yet, so there is no record of which patterns it can play."
    covered = [a for a in needed if a in plays]
    parts = [f"Plays {len(covered)} of the {len(needed)} patterns this scope teaches"]
    if covered:
        parts[0] += f" ({', '.join(PATTERN_LABELS.get(a, a) for a in covered[:3])}{', …' if len(covered) > 3 else ''})"
    if built_for:
        parts.append(f"already has a pack for §{', §'.join(built_for)}")
    return "; ".join(parts) + "."


# --------------------------------------------------------------------------- Claude

SYSTEM = """You help a biology instructor choose a kind of game (an engine) for part of OpenStax Biology 2e.

You get the part of the book (its sections, learning objectives, and which inheritance patterns each section teaches), and every engine with its gameplay description, the patterns it has played, and a computed fit score.

Rank every engine from best to worst fit for teaching this part of the book, and give each a reason of one or two sentences an instructor can act on. Weigh how well the gameplay suits what the sections teach (their learning objectives), not only the score. Never claim an engine plays a pattern it hasn't played.

Every answer in a game is computed by genetics adapters for these patterns only: """ + ", ".join(
    PATTERN_LABELS.values()
) + """. If no engine suits the material well, also suggest a new kind of game in `new_game`: a short name and a description of what the student does each turn, what the rival does, and how points are scored, using only those patterns. Otherwise leave `new_game` out.

Answer with one JSON object."""

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["ranking"],
    "properties": {
        "ranking": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["engine_id", "reason"],
                "properties": {"engine_id": {"type": "string"}, "reason": {"type": "string"}},
            },
        },
        "new_game": {
            "type": "object",
            "additionalProperties": False,
            "required": ["name", "description"],
            "properties": {"name": {"type": "string"}, "description": {"type": "string"}},
        },
    },
}


def claude_ranking(llm: StructuredLLM, scope: Scope, result: dict[str, Any], max_retries: int = 1) -> dict[str, Any]:
    """`result` (from rank_engines) reordered by Claude, each engine with `claude_reason`, plus
    `claude: {new_game, usage}`. Raises GenerationError if Claude doesn't produce a valid ranking."""
    engines = result["engines"]
    known = {e["id"] for e in engines}

    def check(data: dict[str, Any]) -> list[str]:
        ids = [r.get("engine_id") for r in data.get("ranking", [])]
        problems = [f"unknown engine id {i!r}; the engines are {sorted(known)}" for i in ids if i not in known]
        problems += [f"engine {i!r} is ranked more than once" for i in sorted({i for i in ids if ids.count(i) > 1})]
        problems += [f"rank every engine; missing {sorted(known - set(ids))}"] if known - set(ids) else []
        problems += [f"the reason for {r.get('engine_id')!r} is empty" for r in data.get("ranking", []) if not str(r.get("reason", "")).strip()]
        return problems

    generated = llm.generate(system=SYSTEM, prompt=_prompt(scope, engines), schema=SCHEMA, check=check, max_retries=max_retries)
    reasons = {r["engine_id"]: r["reason"].strip() for r in generated.data["ranking"]}
    order = [r["engine_id"] for r in generated.data["ranking"]]
    by_id = {e["id"]: e for e in engines}
    return {
        **result,
        "engines": [{**by_id[i], "claude_reason": reasons[i]} for i in order],
        "claude": {"new_game": generated.data.get("new_game"), "usage": generated.usage},
    }


def _prompt(scope: Scope, engines: list[dict[str, Any]]) -> str:
    sections = [
        {
            "section": s["number"],
            "title": s["title"],
            "learning_objectives": s["learning_objectives"],
            "patterns": [PATTERN_LABELS.get(a, a) for a in scope.section_patterns.get(s["number"], {}).get("patterns", [])],
        }
        for s in scope.sections
        if scope.section_patterns.get(s["number"], {}).get("patterns")
    ][:40]
    listed = [
        {
            "engine_id": e["id"],
            "name": e["name"],
            "gameplay": e["description"],
            "patterns_played": [PATTERN_LABELS.get(a, a) for a in e["adapters"]],
            "sections_built": e["sections"],
            "fit_score": e["score"],
        }
        for e in engines
    ]
    return (
        f"Part of the book: {scope.label} ({len(scope.sections)} sections; the {len(sections)} below teach computable patterns).\n\n"
        f"Sections:\n{json.dumps(sections, ensure_ascii=False, indent=1)}\n\n"
        f"Engines:\n{json.dumps(listed, ensure_ascii=False, indent=1)}"
    )
