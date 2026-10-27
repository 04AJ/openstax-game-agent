"""Pack builder for generated engines: a new section's pack for an engine already in the library.

Claude reads the engine (its description, engine.py, pack schema, and example pack) and
writes a pack for the requested section. The envelope is filled in here. The pack must pass
the same gates as the engine's example pack did: the generic pack checks, the engine's own
validate_pack, and simulated games on the new pack.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.sandbox.gates import run_gates

from ..concept_map import teachable_concepts
from ..llm import StructuredLLM
from .base import BuildError, BuildResult, pack_envelope, selection_problems

SYSTEM = """\
You build content packs for a game engine in an educational framework built on OpenStax \
Biology 2e. You get the engine (its code, its pack schema, and an example pack for another \
section) and a section's concept map. Write a pack for that section that follows the engine's \
pack schema and plays well.

Rules: every "passage", "passages", and "citations" value is a passage id from the concept map, \
and every "concept", "misconception", and "fact" an id from it; use only the selected concepts and \
their facts; never use the concept map's out_of_scope terms; any organism is fictional, never \
human; never state answers (the engine reads them from the textbook facts or a calculator). The \
pack must pass the engine's validate_pack. Reply with only the pack as one JSON object."""


def build_generated_pack(
    llm: StructuredLLM,
    concepts: dict[str, Any],
    extract: dict[str, Any],
    request: dict[str, Any],
    engine_dir: Path | None = None,
    max_retries: int = 2,
) -> BuildResult:
    if engine_dir is None:
        raise BuildError("a generated engine's pack builder needs the engine's directory")
    engine_dir = Path(engine_dir)
    manifest = json.loads((engine_dir / "manifest.json").read_text(encoding="utf-8"))
    schema = json.loads((engine_dir / manifest.get("pack_schema", "pack.schema.json")).read_text(encoding="utf-8"))
    teachable = teachable_concepts(concepts)
    selected = request.get("concepts") or teachable
    if not [c for c in selected if c in teachable]:
        raise BuildError("none of the selected concepts has textbook facts or a calculator, so the engine has nothing to ask")
    envelope = pack_envelope(concepts, request, manifest["engine_id"])
    report_holder: dict[str, Any] = {}

    def check(pack: dict[str, Any]) -> list[str]:
        pack.update(envelope)
        problems = selection_problems(pack, selected, concepts)
        if problems:
            return problems
        report = run_gates(engine_dir, pack, concepts, extract, seeds=2)
        report_holder["report"] = report
        return report.issues

    generated = llm.generate(
        system=[{"type": "text", "text": SYSTEM}, {"type": "text", "text": _reference_block(engine_dir, manifest)}],
        prompt=_prompt(concepts, extract, request, selected, envelope),
        schema={**schema, "type": "object"},
        check=check,
        max_retries=max_retries,
    )
    return BuildResult(generated.data, [], generated.attempts, generated.usage)


def _reference_block(engine_dir: Path, manifest: dict[str, Any]) -> str:
    parts = [f"<engine name={json.dumps(manifest['name'])}>\n{manifest.get('description', '')}\n</engine>"]
    for rel in ("engine.py", manifest.get("pack_schema", "pack.schema.json"), manifest.get("example_pack", "example-pack.json")):
        path = engine_dir / rel
        if path.is_file():
            parts.append(f'<file name="{rel}">\n' + path.read_text(encoding="utf-8") + "\n</file>")
    return "\n\n".join(parts)


def _prompt(concepts: dict[str, Any], extract: dict[str, Any], request: dict[str, Any], selected: list[str], envelope: dict[str, Any]) -> str:
    used = {p for c in concepts["concepts"] if c["id"] in selected for p in c["passages"]}
    passages = "\n".join(f'<passage id="{p["id"]}">\n{p["text"]}\n</passage>' for p in extract["passages"] if p["id"] in used)
    theme = request.get("theme") or {}
    lines = [
        f"Build a pack titled {request['title']!r} for section {concepts['section']['number']} ({concepts['section']['title']}).",
        f"Use only these concepts: {selected}.",
    ]
    if theme.get("species_name"):
        lines.append(f"If the game has an organism, it is the {theme['species_name']}: {theme.get('species_description', '')}")
    if request.get("notes"):
        lines.append(f"Instructor notes: {request['notes']}")
    lines += [
        "",
        f"The envelope is filled in for you; copy it as given:\n{json.dumps(envelope, indent=1)}",
        "",
        "<concept_map>\n" + json.dumps(concepts, indent=1) + "\n</concept_map>",
        "",
        f"<passages>\n{passages}\n</passages>",
    ]
    return "\n".join(lines)
