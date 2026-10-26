"""Founders pack builder (what the founders-pack-builder skill does by hand).

The model turns a concept map into a Founders pack: a fictional species with one gene per
selected inheritance pattern, habitats in tiers, starting colonies, a parent pool, trade
offers that target misconceptions, and a hex map. Bookkeeping fields (ids, paths, license,
the instructor's title and theme, concepts left out) are filled in here. The pack is accepted
only when core/validation finds no errors, which includes solvability: the student can breed
every habitat's required phenotype by that habitat's tier.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from core.schema import load_schema
from core.validation import validate_pack

from ..llm import StructuredLLM
from .base import BuildError, BuildResult

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = ROOT / "packs/founders/bio2e-12-2.json"
MIN_COMPUTED = 2  # a Founders island needs at least two habitats worth settling

SYSTEM = """\
You design content packs for Founders, a turn-based hex-settling game. A student and a rival \
each settle an island with one fictional species. Each colony is tracked at a single gene, so \
every cross is monohybrid. A colony produces only if it shows the phenotype its habitat \
requires. To settle, a player breeds two colonies of the same gene and the student must first \
predict the offspring.

Rules:
- Use only concepts from the concept map you are given, and only the selected ones for habitats. \
Each habitat uses one concept that has an adapter, one gene following that concept's pattern, \
and passages from that concept's passages.
- The species is fictional, never human. Write genes with alleles listed most dominant first; \
genotypes are written "A/a", and X-linked males "W/Y".
- Never state answers. Phenotype ratios and probabilities are computed by the game.
- The game must be solvable: from the starting colonies and the parent pool of each tier, the \
student must be able to breed every habitat's required phenotype by that habitat's tier.
- Trade offers hide a genotype that targets a misconception from the concept map.
- Never use the concept map's out_of_scope terms. Keep descriptions short."""


def build_founders_pack(
    llm: StructuredLLM,
    concepts: dict[str, Any],
    extract: dict[str, Any],
    request: dict[str, Any],
    engine_dir: Any = None,  # unused: Founders is built in
    max_retries: int = 2,
) -> BuildResult:
    """A validated Founders pack for the request's selected concepts (all computable ones if none selected)."""
    computed = [c["id"] for c in concepts["concepts"] if c.get("adapter")]
    selected = request.get("concepts") or computed
    unknown = [c for c in selected if c not in {x["id"] for x in concepts["concepts"]}]
    if unknown:
        raise BuildError(f"selected concepts are not in the concept map: {unknown}")
    usable = [c for c in selected if c in computed]
    if len(usable) < MIN_COMPUTED:
        raise BuildError(
            f"Founders needs at least {MIN_COMPUTED} selected concepts that an adapter can compute; "
            f"this selection has {len(usable)} ({', '.join(usable) or 'none'}). Concepts without an adapter "
            "cannot be habitats."
        )
    fixed = _fixed_fields(concepts, request)

    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        (workdir / "extract.json").write_text(json.dumps(extract), encoding="utf-8")
        (workdir / "concepts.json").write_text(json.dumps(concepts), encoding="utf-8")
        warnings: list[str] = []

        def check(data: dict[str, Any]) -> list[str]:
            data.update(fixed)
            problems = [
                f"habitat {h.get('id')!r} uses concept {h.get('concept')!r}, which was not selected; use only {usable}"
                for h in data.get("habitats", [])
                if isinstance(h, dict) and h.get("concept") not in usable
            ]
            used = _used_concepts(data, concepts)
            data["concepts_not_used"] = [
                {"concept": c, "reason": "Not selected by the instructor." if c not in selected else "Left out by the pack builder."}
                for c in computed
                if c not in used
            ]
            issues = validate_pack(data, workdir)
            warnings[:] = [str(i) for i in issues if i.level == "warning"]
            return problems + [str(i) for i in issues if i.level == "error"]

        generated = llm.generate(
            system=[{"type": "text", "text": SYSTEM}, {"type": "text", "text": _reference_block()}],
            prompt=_prompt(concepts, request, usable, fixed),
            schema=load_schema("founders-pack"),
            check=check,
            max_retries=max_retries,
        )
    return BuildResult(generated.data, warnings, generated.attempts, generated.usage)


def _used_concepts(pack: dict[str, Any], concepts: dict[str, Any]) -> set[str]:
    """Concepts the pack uses, counted the way core/validation counts them: habitats, the
    test-cross action, and the concepts of misconceptions that trade offers target."""
    def items(key: str) -> list[dict[str, Any]]:
        return [x for x in pack.get(key) or [] if isinstance(x, dict)]

    owner = {m["id"]: m["concept"] for m in concepts["misconceptions"]}
    used = {h.get("concept") for h in items("habitats")}
    used |= {owner[o["misconception"]] for o in items("trade_offers") if o.get("misconception") in owner}
    if isinstance(pack.get("test_cross"), dict):
        used.add(pack["test_cross"].get("concept"))
    return used


def _fixed_fields(concepts: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "schema_version": "0.1",
        "game": "founders",
        "pack_id": f"founders/{request['game_id']}",
        "title": request["title"],
        "section": concepts["section"]["number"],
        "concepts": "concepts.json",
        "source": dict(concepts["source"]),
        "license": {
            "name": concepts["license"]["name"],
            "url": concepts["license"]["url"],
            "attribution": concepts["license"]["attribution"].replace("this concept map", "this pack"),
        },
    }
    theme = request.get("theme") or {}
    if theme.get("species_name"):
        fields["species"] = {"name": theme["species_name"], "description": theme.get("species_description", "")}
    return fields


def _reference_block() -> str:
    return "<example_founders_pack section=\"12.2\">\n" + EXAMPLE.read_text(encoding="utf-8") + "\n</example_founders_pack>"


def _prompt(concepts: dict[str, Any], request: dict[str, Any], usable: list[str], fixed: dict[str, Any]) -> str:
    theme = request.get("theme") or {}
    lines = [
        f"Build a Founders pack titled {request['title']!r} for section {fixed['section']}.",
        f"Use these concepts for habitats (one habitat each, tiers from simple to hard): {usable}.",
    ]
    if theme.get("species_name"):
        lines.append(f"The species is the {theme['species_name']}: {theme.get('species_description', '')}")
    if theme.get("setting"):
        lines.append(f"Setting: {theme['setting']}")
    if request.get("notes"):
        lines.append(f"Instructor notes: {request['notes']}")
    lines += [
        "",
        f"These fields are filled in for you; copy them as given:\n{json.dumps(fixed, indent=1)}",
        "",
        "<concept_map>\n" + json.dumps(concepts, indent=1) + "\n</concept_map>",
    ]
    return "\n".join(lines)
