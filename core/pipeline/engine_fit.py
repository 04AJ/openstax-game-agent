"""Which existing engine best fits a section, chapter, or unit?

    scope = resolve_scope("chapter 10", index)      # or "10.2", "unit 3", "mitosis"
    result = rank_engines(scope, library)           # deterministic pre-score: instant, free
    result = claude_ranking(llm, scope, result)     # Claude judges fit and orders, with a reason each

Each section's content (engine_content.py) is the textbook facts it states, by kind, and the
calculators its concepts need: exact from its concept map when the library has a pack for it,
estimated from the book index (content/bio2e-index.json) otherwise. Each engine's content
manifest says which fact kinds and calculators its packs use and how many facts a pack needs.

The pre-score (0-100) is mostly how much of a pack each section in scope could supply for the
engine, averaged over the sections, plus how close the scope's glossary terms are to the
sections the engine has been built for, plus a little for already having a pack in the scope.

Claude never changes the scores, the content, or which engines exist; it orders the engines,
explains, and judges which fit (only engines the scope can supply content for may), and may
sketch a new kind of game. Without Claude an engine scoring FIT_SCORE or more fits; when none
fits, game_research.py researches a new kind of game.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from core import calculators
from core.facts import KINDS
from core.library import Library

from .engine_content import estimate_section, mapped_section, merge, pack_content, playable
from .engine_content import section_weight as section_weight  # re-exported
from .llm import StructuredLLM

# How an instructor would name what each calculator operation computes (declared by the plugins).
PATTERN_LABELS: dict[str, str] = calculators.labels()
KIND_LABELS: dict[str, str] = {k: k.replace("_", " ") for k in KINDS} | {"cause_effect": "cause and effect"}

CONTENT_POINTS = 70  # for every section in scope supplying a full pack of the engine's content
TOPIC_POINTS = 15  # for the scope's glossary terms all appearing in sections the engine was built for
BUILT_POINTS = 15  # for already having a pack for a section in the scope
FIT_SCORE = 60  # an engine at or above this fits; when none does, research a new kind of game (game_research.py)
PLAYABLE = 0.5  # a section that can supply at least half a pack counts as playable


class ScopeError(ValueError):
    """The query names no section, chapter, or unit in the book."""


@dataclass
class Scope:
    kind: str  # section | chapter | unit | search
    label: str
    sections: list[dict[str, Any]]  # index entries
    book_terms: dict[str, set[str]] = field(default_factory=dict)  # every section in the book -> its glossary terms
    content: dict[str, dict[str, Any]] = field(default_factory=dict)  # number -> {kinds, calculators, source}
    needs: dict[str, float] = field(default_factory=dict)  # calculator -> weight, summed over the sections
    kinds: dict[str, int] = field(default_factory=dict)  # fact kind -> count, summed over the sections

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "label": self.label,
            "sections": [self._section(s) for s in self.sections],
            "patterns": [
                {"adapter": a, "label": PATTERN_LABELS.get(a, a), "weight": round(w, 2)}
                for a, w in sorted(self.needs.items(), key=lambda kv: (-kv[1], kv[0]))
            ],
            "kinds": [{"kind": k, "label": KIND_LABELS[k], "count": n} for k, n in sorted(self.kinds.items(), key=lambda kv: (-kv[1], kv[0]))],
        }

    def _section(self, s: dict[str, Any]) -> dict[str, Any]:
        c = self.content.get(s["number"], {"kinds": {}, "calculators": {}, "source": "text"})
        return {
            "number": s["number"],
            "title": s["title"],
            "learning_objectives": s.get("learning_objectives", []),
            "patterns": sorted(c["calculators"], key=lambda a: -c["calculators"][a]),
            "kinds": dict(sorted(c["kinds"].items(), key=lambda kv: -kv[1])),
            "facts": sum(c["kinds"].values()),
            "source": c["source"],
        }


# --------------------------------------------------------------------------- scope


def resolve_scope(query: str, index: dict[str, Any]) -> Scope:
    """"12.2" is a section, "12" or "chapter 12" a chapter, "unit 3" a unit; any other text is
    matched against unit, chapter, and section titles and glossary terms."""
    scope = _resolve(query, index)
    scope.book_terms = {s["number"]: {t.lower() for t in s.get("terms", [])} for s in index["sections"]}
    return scope


def _resolve(query: str, index: dict[str, Any]) -> Scope:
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


def mapped_sections(library: Library, extra: dict[str, dict[str, Any]] | None = None) -> dict[str, dict[str, Any]]:
    """Sections with a concept map -> their content from it: the maps of the library's packs, and
    `extra` maps by section number (for example a section the instructor just previewed), which
    take precedence."""
    out: dict[str, dict[str, Any]] = {}
    for entry in library.list("packs"):
        concepts = library.read(entry, "concepts.json")
        out[concepts["section"]["number"]] = mapped_section(concepts)
    for number, concepts in (extra or {}).items():
        out[number] = mapped_section(concepts)
    return out


def fill_needs(scope: Scope, library: Library, extra: dict[str, dict[str, Any]] | None = None) -> Scope:
    """Each section's content, and the scope's calculator needs and fact kinds in total."""
    mapped = mapped_sections(library, extra)
    scope.content, scope.needs, scope.kinds = {}, {}, {}
    for s in scope.sections:
        content = mapped.get(s["number"]) or estimate_section(s)
        scope.content[s["number"]] = content
        for a, w in content["calculators"].items():
            scope.needs[a] = scope.needs.get(a, 0.0) + w
        for k, n in content["kinds"].items():
            scope.kinds[k] = scope.kinds.get(k, 0) + n
    return scope


# --------------------------------------------------------------------------- engines


def engine_profiles(library: Library) -> list[dict[str, Any]]:
    """Every engine (latest version): what it is, its content (declared in its manifest, plus
    whatever its packs have used), and the sections it has packs for."""
    played: dict[str, list[dict[str, Any]]] = {}
    built: dict[str, set[str]] = {}
    for entry in library.list("packs"):
        pack = library.read(entry)
        played.setdefault(pack["game"], []).append(pack_content(pack, library.read(entry, "concepts.json")))
        built.setdefault(pack["game"], set()).add(pack["section"])
    profiles = []
    for entry in library.list("engines"):
        manifest = library.read(entry)
        declared = manifest.get("content")
        content = merge(*([declared] if declared else []), *played.get(entry.id, []))
        if declared and declared.get("fact_kinds"):
            content["min_facts"] = declared.get("min_facts", content["min_facts"])  # the engine knows its own minimum
        profiles.append(
            {
                "id": entry.id,
                "version": entry.version,
                "name": entry.name,
                "status": entry.status,
                "builtin": bool(manifest.get("builtin")),
                "description": manifest.get("description", ""),
                "genre": manifest.get("genre"),
                "content": content,
                "declared": bool(declared),
                "adapters": content["calculators"],
                "sections": sorted(built.get(entry.id, set())),
            }
        )
    return profiles


def topic_overlap(scope: Scope, sections: list[str]) -> float:
    """The share of the scope's glossary terms (or the engine's, if fewer) that also appear in
    the sections the engine was built for."""
    mine = set().union(*(scope.book_terms.get(s["number"], set()) for s in scope.sections))
    theirs = set().union(*(scope.book_terms.get(n, set()) for n in sections))
    return len(mine & theirs) / min(len(mine), len(theirs)) if mine and theirs else 0.0


def rank_engines(scope: Scope, library: Library, extra: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Every engine, best fit first, with its pre-score (0-100), how much of a pack the scope's
    sections can supply for it, the scope's calculators and fact kinds it plays and misses,
    the scope's sections it already has packs for, and a one-line reason. `extra` concept maps
    (by section number) are used for their sections instead of estimates."""
    fill_needs(scope, library, extra)
    in_scope = {s["number"] for s in scope.sections}
    ranked = []
    for e in engine_profiles(library):
        per_section = {n: playable(e["content"], c) for n, c in scope.content.items()}
        content_fit = sum(per_section.values()) / len(per_section) if per_section else 0.0
        built_for = sorted(set(e["sections"]) & in_scope)
        score = 0
        if content_fit:
            score = round(CONTENT_POINTS * content_fit + TOPIC_POINTS * topic_overlap(scope, e["sections"]) + (BUILT_POINTS if built_for else 0))
        plays = set(e["adapters"])
        ranked.append(
            {
                **e,
                "score": score,
                "fits": score >= FIT_SCORE,
                "content_fit": round(content_fit, 2),
                "playable_sections": [n for n, v in per_section.items() if v >= PLAYABLE],
                "covers": [a for a in _by_need(scope) if a in plays],
                "missing": [a for a in _by_need(scope) if a not in plays],
                "kinds": [k for k in _kinds_by_count(scope) if k in e["content"]["fact_kinds"]],
                "built_for": built_for,
                "reason": _reason(scope, e, per_section, built_for),
            }
        )
    ranked.sort(key=lambda r: (-r["score"], r["status"] != "approved", not r["builtin"], r["name"].lower()))
    has_content = any(c["kinds"] or c["calculators"] for c in scope.content.values())
    note = None if has_content else "No section here has glossary terms, learning objectives, or a concept map to build a game from."
    return {"scope": scope.to_dict(), "engines": ranked, "note": note, "fits": any(r["fits"] for r in ranked), "fit_score": FIT_SCORE, "claude": None}


def _by_need(scope: Scope) -> list[str]:
    return [a for a, _ in sorted(scope.needs.items(), key=lambda kv: (-kv[1], kv[0]))]


def _kinds_by_count(scope: Scope) -> list[str]:
    return [k for k, _ in sorted(scope.kinds.items(), key=lambda kv: (-kv[1], kv[0]))]


def _reason(scope: Scope, engine: dict[str, Any], per_section: dict[str, float], built_for: list[str]) -> str:
    content = engine["content"]
    if not content["fact_kinds"] and not content["calculators"]:
        return "Declares no content and has no packs yet, so there is no record of what it can play."
    what = []
    if content["fact_kinds"]:
        what.append(f"plays {', '.join(KIND_LABELS[k] for k in content['fact_kinds'])} facts")
    if content["calculators"]:
        what.append("computes answers with a calculator")
    playable_n = sum(1 for v in per_section.values() if v >= PLAYABLE)
    parts = [f"{' and '.join(what).capitalize()}; {playable_n} of the {len(per_section)} sections here could supply a pack"]
    needed = _by_need(scope)
    if needed and content["calculators"]:
        covered = [a for a in needed if a in content["calculators"]]
        labels = f" ({', '.join(PATTERN_LABELS.get(a, a) for a in covered[:3])}{', …' if len(covered) > 3 else ''})" if covered else ""
        parts.append(f"computes {len(covered)} of the {len(needed)} patterns this scope names{labels}")
    if built_for:
        parts.append(f"already has a pack for §{', §'.join(built_for)}")
    return "; ".join(parts) + "."


# --------------------------------------------------------------------------- Claude

SYSTEM = """You help a biology instructor choose a kind of game (an engine) for part of OpenStax Biology 2e.

Every answer in every game comes from the textbook: facts the textbook states (definitions, sequences and orderings, classifications, properties, functions, locations, causes and effects, comparisons, quantities, examples), each checked against a word-for-word quote, or, for the few topics that have one, a calculator that computes outcomes (for example Punnett-square crosses).

You get the part of the book (each section's learning objectives, the kinds of facts it states with rough counts, and any calculators it needs) and every engine: its gameplay, the content its packs are made of (fact kinds, the facts one pack needs, calculators), the sections it was built for, and a computed pre-score (0-100) for how much content this part of the book can supply for it.

Rank every engine from best to worst fit for teaching this part of the book, and for each give:
- reason: one or two sentences an instructor can act on, about how well the gameplay suits what the sections teach (their learning objectives), not only the score;
- fits: true only if a game with this engine would teach this part of the book well. An engine with a pre-score of 0 can't be supplied with content here and never fits. Never claim an engine plays content it doesn't list.

If no engine suits the material well, also suggest a new kind of game in `new_game`: a short name and a description of what the student does each turn, what the rival does, and how points are scored, built on the kinds of facts these sections state. Otherwise leave `new_game` out.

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
                "required": ["engine_id", "reason", "fits"],
                "properties": {"engine_id": {"type": "string"}, "reason": {"type": "string"}, "fits": {"type": "boolean"}},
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
    """`result` (from rank_engines) reordered by Claude, each engine with `claude_reason` and
    `claude_fits`, with `fits` set by Claude's judgment, plus `claude: {new_game, usage}`.
    Raises GenerationError if Claude doesn't produce a valid ranking."""
    engines = result["engines"]
    known = {e["id"] for e in engines}
    unplayable = {e["id"] for e in engines if not e["score"]}

    def check(data: dict[str, Any]) -> list[str]:
        ranking = data.get("ranking", [])
        ids = [r.get("engine_id") for r in ranking]
        problems = [f"unknown engine id {i!r}; the engines are {sorted(known)}" for i in ids if i not in known]
        problems += [f"engine {i!r} is ranked more than once" for i in sorted({i for i in ids if ids.count(i) > 1})]
        problems += [f"rank every engine; missing {sorted(known - set(ids))}"] if known - set(ids) else []
        problems += [f"the reason for {r.get('engine_id')!r} is empty" for r in ranking if not str(r.get("reason", "")).strip()]
        problems += [
            f"engine {r['engine_id']!r} has a pre-score of 0 (this part of the book can't supply its content), so it can't fit"
            for r in ranking
            if r.get("fits") and r.get("engine_id") in unplayable
        ]
        return problems

    generated = llm.generate(system=SYSTEM, prompt=_prompt(scope, engines), schema=SCHEMA, check=check, max_retries=max_retries)
    judged = {r["engine_id"]: r for r in generated.data["ranking"]}
    by_id = {e["id"]: e for e in engines}
    ranked = [{**by_id[i], "claude_reason": r["reason"].strip(), "claude_fits": bool(r["fits"])} for i, r in judged.items()]
    return {
        **result,
        "engines": ranked,
        "fits": any(e["claude_fits"] for e in ranked),
        "claude": {"new_game": generated.data.get("new_game"), "usage": generated.usage},
    }


def scope_sections(scope: Scope, limit: int = 40) -> list[dict[str, Any]]:
    """The scope's sections as Claude reads them: objectives, fact kinds, calculators."""
    out = []
    for s in scope.sections[:limit]:
        c = scope.content.get(s["number"]) or estimate_section(s)
        out.append(
            {
                "section": s["number"],
                "title": s["title"],
                "learning_objectives": s["learning_objectives"],
                "fact_kinds": c["kinds"],
                "counts": "exact (concept map)" if c["source"] == "concept map" else "estimated from the glossary and objectives",
                **({"calculators": sorted(c["calculators"])} if c["calculators"] else {}),
            }
        )
    return out


def _prompt(scope: Scope, engines: list[dict[str, Any]]) -> str:
    sections = scope_sections(scope)
    listed = [
        {
            "engine_id": e["id"],
            "name": e["name"],
            **({"genre": e["genre"]} if e.get("genre") else {}),
            "gameplay": e["description"],
            "fact_kinds": e["content"]["fact_kinds"],
            "facts_per_pack": e["content"]["min_facts"],
            "calculators": [PATTERN_LABELS.get(a, a) for a in e["content"]["calculators"]],
            "sections_built": e["sections"],
            "pre_score": e["score"],
        }
        for e in engines
    ]
    shown = f"the first {len(sections)} are below" if len(scope.sections) > len(sections) else "all are below"
    return (
        f"Part of the book: {scope.label} ({len(scope.sections)} sections; {shown}).\n\n"
        f"Sections:\n{json.dumps(sections, ensure_ascii=False, indent=1)}\n\n"
        f"Engines:\n{json.dumps(listed, ensure_ascii=False, indent=1)}"
    )
