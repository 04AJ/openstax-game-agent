"""What an engine is and what a pack is built from, for the run page's Drafts box.

    engine_overview(manifest, engine_dir, rules, runs)   gameplay loop, win condition, where it came from, how to play
    pack_overview(pack, concepts, extract, selected)     the concepts applied and every passage the pack cites

Both read only stored files (no Claude, no engine code runs) and work for any engine and section.

An engine's origin comes from the run that made it (core/runs.py): a generated run's request
says whether the instructor described the gameplay or approved a researched brief. Versions made
from another version (Add instructions, say) take the origin of the first version a generated run
made. Built-in and hand-written engines say so.

A pack's references are found by id: every string in the pack's content (outside the envelope)
that is a fact, concept, misconception, or passage id of its own concept map and extract. A
fact brings its concept and passage; a misconception its concept and passages. Each top-level
list entry is an item (named by its `id`, else its `name`, else its position); a top-level object
is one item named by its key.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path
from typing import Any, Callable

from core.instructions import fill, fill_text, fill_tips

ENVELOPE = {"schema_version", "game", "pack_id", "title", "section", "concepts", "source", "license"}


# --------------------------------------------------------------------------- engines


def engine_rules(manifest: dict[str, Any], engine_dir: Path) -> dict[str, Any]:
    """An engine's default RULES, read without running a generated engine: the built-in module's
    RULES, or the `RULES = {...}` literal in engine.py ({} when there is none)."""
    if manifest.get("builtin") and manifest.get("module"):
        try:
            return dict(getattr(importlib.import_module(f"{manifest['module']}.engine"), "RULES", {}))
        except ImportError:
            return {}
    path = engine_dir / "engine.py"
    if not path.is_file():
        return {}
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return {}
    for node in ast.walk(tree):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) and node.value else []
        if any(isinstance(t, ast.Name) and t.id == "RULES" for t in targets):
            try:
                value = ast.literal_eval(node.value)
            except ValueError:
                continue
            if isinstance(value, dict):
                return value
    return {}


def engine_origin(
    manifest: dict[str, Any],
    version: int,
    run_of: Callable[[int], dict[str, Any] | None],
    parent_of: Callable[[int], int | None],
) -> dict[str, Any]:
    """Where an engine came from: {kind: described | research | hand-written | built-in, ...}."""
    if manifest.get("builtin"):
        return {"kind": "built-in", "description": manifest.get("description", "")}
    seen: set[int] = set()
    at: int | None = version
    while at is not None and at not in seen:
        seen.add(at)
        run = run_of(at)
        new = ((run or {}).get("request") or {}).get("engine", {}).get("new") if run and run.get("kind") == "generate" else None
        if new:
            brief = new.get("brief") or manifest.get("brief")
            origin: dict[str, Any] = {
                "kind": "research" if brief else "described",
                "run": run["id"],
                "name": new.get("name", ""),
                "gameplay": new.get("description", ""),
                "notes": run["request"].get("notes", ""),
            }
            if brief:
                origin["brief"] = brief
                design = brief.get("design") or {}
                origin["edited"] = bool(design.get("description")) and design["description"].strip() != origin["gameplay"].strip()
            return origin
        at = parent_of(at)
    if manifest.get("brief"):  # generated from a brief, saved by a script
        return {"kind": "research", "name": manifest.get("name", ""), "gameplay": manifest.get("description", ""), "notes": "", "brief": manifest["brief"], "edited": False}
    return {"kind": "hand-written", "description": manifest.get("description", "")}


def engine_overview(manifest: dict[str, Any], rules: dict[str, Any], origin: dict[str, Any], cer: dict[str, Any] | None = None) -> dict[str, Any]:
    """The engine panel: placeholders filled from `rules` (the engine's RULES with any settings applied)."""
    def put(key: str) -> str | None:
        value = manifest.get(key)
        return fill_text(value, rules) if isinstance(value, str) and value.strip() else None

    return {
        "name": manifest.get("name", ""),
        "description": manifest.get("description", ""),
        "genre": manifest.get("genre"),
        "gameplay_loop": put("gameplay_loop"),
        "win_condition": put("win_condition"),
        "how_to_play": fill(manifest.get("how_to_play"), rules, cer),
        "tips": fill_tips(manifest.get("tips"), rules),
        "content": manifest.get("content"),
        "origin": origin,
    }


# --------------------------------------------------------------------------- packs


def pack_overview(pack: dict[str, Any], concepts: dict[str, Any], extract: dict[str, Any], selected: list[str] | None = None) -> dict[str, Any]:
    """The pack panel: concepts applied (selected ones first, unused ones flagged) and every cited
    passage in book order with what cites it. `selected` defaults to the concepts the pack uses."""
    concept_by_id = {c["id"]: c for c in concepts.get("concepts", [])}
    fact_by_id = {f["id"]: f for f in concepts.get("facts", [])}
    misconception_by_id = {m["id"]: m for m in concepts.get("misconceptions", [])}
    passage_ids = {p["id"] for p in extract.get("passages", [])}

    items = _items(pack)
    item_concepts: dict[str, set[str]] = {}
    item_facts: dict[str, set[str]] = {}
    item_passages: dict[str, set[str]] = {}
    for name, value in items:
        found_concepts, found_facts, found_passages = set(), set(), set()
        for s in _strings(value):
            if s in fact_by_id:
                fact = fact_by_id[s]
                found_facts.add(s)
                found_concepts.add(fact["concept"])
                if fact.get("passage"):
                    found_passages.add(fact["passage"])
            elif s in misconception_by_id:
                m = misconception_by_id[s]
                found_concepts.add(m["concept"])
                found_passages.update(m.get("passages", []))
            elif s in concept_by_id:
                found_concepts.add(s)
            elif s in passage_ids:
                found_passages.add(s)
        item_concepts[name], item_facts[name], item_passages[name] = found_concepts, found_facts, found_passages

    used = set().union(*item_concepts.values()) if item_concepts else set()
    chosen = list(dict.fromkeys(selected)) if selected else [c for c in concept_by_id if c in used]
    used_facts = set().union(*item_facts.values()) if item_facts else set()

    rows = []
    for cid in [*chosen, *sorted(used - set(chosen))]:
        concept = concept_by_id.get(cid, {"id": cid, "name": cid})
        facts = [f for f in fact_by_id.values() if f["concept"] == cid]
        mine = [f for f in facts if f["id"] in used_facts]
        rows.append({
            "id": cid,
            "name": concept.get("name", cid),
            "selected": cid in chosen,
            "items": sorted(n for n, cs in item_concepts.items() if cid in cs),
            "facts_used": len(mine),
            "facts_total": len(facts),
            "fact_kinds": sorted({f["kind"] for f in mine}),
            "calculator": concept.get("calculator") or concept.get("adapter"),
        })
    unselected = [{"id": c["id"], "name": c.get("name", c["id"])} for c in concept_by_id.values() if c["id"] not in chosen and c["id"] not in used]

    cited_by_concept: dict[str, list[str]] = {}
    for cid in used:
        for pid in concept_by_id.get(cid, {}).get("passages", []):
            cited_by_concept.setdefault(pid, []).append(cid)
    cited_by_item: dict[str, list[str]] = {}
    for name, pids in item_passages.items():
        for pid in pids:
            cited_by_item.setdefault(pid, []).append(name)
    passages = [
        {
            "id": p["id"],
            "heading_path": p.get("heading_path", []),
            "kind": p.get("kind"),
            "text": p.get("text", ""),
            "cited_by": {"concepts": sorted(cited_by_concept.get(p["id"], [])), "items": sorted(cited_by_item.get(p["id"], []))},
        }
        for p in extract.get("passages", [])
        if p["id"] in cited_by_concept or p["id"] in cited_by_item
    ]
    return {
        "section": pack.get("section") or concepts.get("section"),
        "concepts": rows,
        "unselected": unselected,
        "passages": passages,
        "counts": {
            "items": len(items),
            "concepts_used": len(used),
            "concepts_total": len(concept_by_id),
            "passages_cited": len(passages),
            "passages_cited_by_items": sum(1 for p in passages if p["cited_by"]["items"]),
            "passages_total": len(passage_ids),
        },
    }


def _items(pack: dict[str, Any]) -> list[tuple[str, Any]]:
    out: list[tuple[str, Any]] = []
    for key, value in pack.items():
        if key in ENVELOPE:
            continue
        if isinstance(value, list):
            for i, entry in enumerate(value, 1):
                label = entry.get("id") or entry.get("name") if isinstance(entry, dict) else None
                out.append((str(label) if label else f"{key} {i}", entry))
        elif isinstance(value, dict):
            out.append((key, value))
    return out


def _strings(value: Any) -> list[str]:
    """Every string value in a JSON value, except item ids (`id` keys)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() if k != "id" for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []
