"""Validate game designs (packs/designs/*.design.json) and generated games (games/<id>/game.json).

A design is checked against its concept map: every level's concept, adapter, and facts
must exist, and its scores must meet the concept-game-mapper's selection rule. A game is
checked against its design, and its own files are scanned so that answers, chance, and
the network only go through the game SDK. Two folders are exempt from the scan:
    vendor/   third-party libraries (game engines, charting), copied in rather than loaded
              from the internet. Libraries are allowed freely; the game's own code still may
              not use their randomness or networking.
    desktop/  the Electron wrapper, which must be an unchanged copy of core/desktop/
              (platform "desktop")

An error about another file is reported as "<that file>#<where>", so the pipeline can
send it to the skill that owns that file.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .validate import Issue, concept_map_adapters, errors, load_extract, schema_issues, scope_issues, validate_concepts

SDK_SRC = "/sdk/game-sdk.js"
DESKTOP_TEMPLATE = Path(__file__).resolve().parents[1] / "desktop"
DESKTOP_FILES = ("package.json", "main.cjs", "preload.cjs")
TEXT_SUFFIXES = {".html", ".js", ".mjs", ".cjs", ".css", ".json", ".svg", ".txt", ".md"}
FORBIDDEN_CODE = [
    (re.compile(r"\bMath\.random\b(?!\s*\()"), "Math.random: use sdk.random for game chance, or sdk.run samples for outcomes"),
    (re.compile(r"\bfetch\s*\("), "fetch(): reach the server only through the game SDK"),
    (re.compile(r"\bXMLHttpRequest\b"), "XMLHttpRequest: reach the server only through the game SDK"),
    (re.compile(r"\bWebSocket\b"), "WebSocket: reach the server only through the game SDK"),
    (re.compile(r"\beval\s*\("), "eval(): no dynamic code"),
    (re.compile(r"\bnew\s+Function\b"), "new Function: no dynamic code"),
    (re.compile(r"\bimport\s*\("), "import(): no dynamic code"),
    (re.compile(r"<script[^>]*\bsrc\s*=\s*[\"']?(?:https?:)?//", re.IGNORECASE), "remote script: copy the library into vendor/ so the game also works offline"),
]
CALL = re.compile(r"([A-Za-z_$][\w$]*(?:\s*\.\s*[A-Za-z_$][\w$]*)*)\s*\(")
RANDOMISH = re.compile(r"random|shuffle|^rnd$|^(?:float)?between$", re.IGNORECASE)


# --------------------------------------------------------------------------- designs


def validate_design(data: dict[str, Any], root: Path, path: Path | None = None) -> list[Issue]:
    issues = schema_issues(data, "game-design")
    if issues:
        return issues
    err = lambda where, msg: issues.append(Issue("error", where, msg))  # noqa: E731
    warn = lambda where, msg: issues.append(Issue("warning", where, msg))  # noqa: E731

    if path is not None and path.name != f"{data['id']}.design.json":
        warn("id", f"file is {path.name}; expected {data['id']}.design.json")
    concept_map = _concept_map(root, data["concept_map"], issues)
    if concept_map is None:
        return issues

    scores = data["scores"]
    if scores["structural_fit"] < 2 or scores["reasoning_necessity"] < 2:
        err("scores", "a mechanic is selected only when structural_fit and reasoning_necessity are both 2")
    if 0 in scores.values():
        err("scores", "no dimension may score 0")
    if sum(scores.values()) < 8:
        err("scores", f"total {sum(scores.values())}/10 is below the selection threshold of 8")

    concepts = {c["id"]: c for c in concept_map["concepts"]}
    provider, _ = concept_map_adapters(concept_map, root)
    adapters = provider.list() if provider is not None else None
    seen: list[str] = []
    for i, level in enumerate(data["levels"]):
        where = f"levels[{i}]({level['id']})"
        if level["id"] in seen:
            err(where, f"duplicate level id {level['id']!r}")
        for pre in level.get("prerequisites", []):
            if pre not in seen:
                err(f"{where}.prerequisites", f"{pre!r} is not an earlier level")
        seen.append(level["id"])

        concept = concepts.get(level["concept"])
        if concept is None:
            err(f"{where}.concept", f"no concept {level['concept']!r} in the concept map")
            continue
        answer = level["answer"]
        if "adapter" in answer:
            if concept["answer_source"] != "adapter" or concept.get("adapter") != answer["adapter"]:
                err(f"{where}.answer.adapter", f"concept {concept['id']!r} is not answered by adapter {answer['adapter']!r}")
            elif adapters is not None:
                info = adapters.get(answer["adapter"])
                if info is None:
                    err(f"{where}.answer.adapter", f"adapter {answer['adapter']!r} is not registered")
                else:
                    for ask in answer.get("asks", []):
                        if ask not in info.asks:
                            err(f"{where}.answer.asks", f"adapter {info.name!r} cannot answer {ask!r}")
        else:
            facts = {f["id"] for f in concept.get("facts", [])}
            for fact in answer["facts"]:
                if fact not in facts:
                    err(f"{where}.answer.facts", f"{fact!r} is not a fact of concept {concept['id']!r}")

    total = sum(level["minutes"] for level in data["levels"])
    if abs(total - data["minutes"]) > 0.25 * data["minutes"]:
        warn("minutes", f"levels add up to {total:g} minutes, but the design says {data['minutes']:g}")
    issues += scope_issues(data, concept_map.get("scope", {}).get("exclude", []))
    return issues


# --------------------------------------------------------------------------- games


def validate_game(data: dict[str, Any], root: Path, path: Path) -> list[Issue]:
    issues = schema_issues(data, "game")
    if issues:
        return issues
    err = lambda where, msg: issues.append(Issue("error", where, msg))  # noqa: E731
    warn = lambda where, msg: issues.append(Issue("warning", where, msg))  # noqa: E731
    folder = path.parent

    if folder.name != data["id"]:
        err("id", f"{data['id']!r} does not match the folder name {folder.name!r}")
    design_path = root / data["design"]
    if not design_path.is_file():
        return [*issues, Issue("error", "design", f"design not found: {data['design']}")]
    design = json.loads(design_path.read_text(encoding="utf-8"))
    design_errors = errors(validate_design(design, root, design_path))
    if design_errors:
        return [*issues, *(Issue("error", _owned(data["design"], i.where), i.message) for i in design_errors)]
    if data["platform"] != design["platform"]:
        err("platform", f"{data['platform']!r}, but the design chose {design['platform']!r}")
    concept_map = json.loads((root / design["concept_map"]).read_text(encoding="utf-8"))
    extract = load_extract(root, concept_map["source"]["extract"]) or {"passages": []}

    # Everything the game says it uses comes from its design.
    levels = design["levels"]
    planned = {
        "concepts": {level["concept"] for level in levels},
        "adapters": {level["answer"]["adapter"] for level in levels if "adapter" in level["answer"]},
        "facts": {f for level in levels for f in level["answer"].get("facts", [])},
    }
    uses = data["uses"]
    for key, wanted in planned.items():
        for extra in sorted(set(uses[key]) - wanted):
            err(f"uses.{key}", f"{extra!r} is not in the design")
        for missing in sorted(wanted - set(uses[key])):
            warn(f"uses.{key}", f"the design uses {missing!r} but the game does not list it")

    concepts = {c["id"]: c for c in concept_map["concepts"]}
    allowed_passages = {p for cid in uses["concepts"] if cid in concepts for p in concepts[cid]["passages"]}
    known_passages = {p["id"] for p in extract["passages"]}
    for pid in uses["passages"]:
        if pid not in known_passages:
            err("uses.passages", f"unknown passage {pid!r}")
        elif pid not in allowed_passages:
            err("uses.passages", f"{pid!r} is not a passage of the concepts this game uses")

    provider, reason = concept_map_adapters(concept_map, root)
    if provider is None:
        if uses["adapters"]:
            warn("uses.adapters", f"registration not checked: {reason}")
    else:
        registered = provider.list()
        for name in uses["adapters"]:
            if name not in registered:
                err("uses.adapters", f"adapter {name!r} is not registered")
            elif not provider.entries[name].get("approved"):
                warn("uses.adapters", f"adapter {name!r} is not approved yet; students cannot play this game until it is")

    # The files: present, listed, and using only the SDK.
    if data["entry"] not in data["files"]:
        err("entry", f"{data['entry']!r} is not in files")
    listed = set(data["files"]) | {"game.json"}
    for extra in sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()):
        if extra not in listed:
            warn("files", f"{extra} is in the folder but not listed")
    if data["platform"] == "desktop":
        for template in DESKTOP_FILES:
            if f"desktop/{template}" not in data["files"]:
                err("files", f"a desktop game must include desktop/{template} (copy core/desktop/)")
    exclude = concept_map.get("scope", {}).get("exclude", [])
    for name in data["files"]:
        file = folder / name
        if not file.is_file():
            err("files", f"{name} is missing")
            continue
        if name.startswith("vendor/"):
            continue  # third-party libraries are allowed as they are
        if name.startswith("desktop/"):
            template = name.removeprefix("desktop/")
            if data["platform"] != "desktop":
                err(f"files/{name}", "desktop/ files belong only to desktop games")
            elif template not in DESKTOP_FILES or _lines(DESKTOP_TEMPLATE / template) != _lines(file):
                err(f"files/{name}", f"must be an unchanged copy of core/desktop/{template}")
            continue
        if file.suffix not in TEXT_SUFFIXES:
            continue
        text = file.read_text(encoding="utf-8")
        for problem_where, message in _code_problems(text):
            err(f"files/{name}:{problem_where}", message)
        issues += [Issue(i.level, f"files/{name}", i.message) for i in scope_issues(text, exclude)]
        if name == data["entry"] and SDK_SRC not in text:
            err(f"files/{name}", f"the entry page must load the game SDK from {SDK_SRC}")

    if "OpenStax" not in data["license"]["attribution"]:
        err("license.attribution", "must credit OpenStax (copy it from the concept map's license)")
    issues += scope_issues({k: v for k, v in data.items() if k != "files"}, exclude)
    return issues


def _code_problems(text: str) -> list[tuple[int, str]]:
    """(line, message) for each forbidden construct, including any chance not drawn from sdk.random."""
    line = lambda pos: text.count("\n", 0, pos) + 1  # noqa: E731
    problems = [(line(m.start()), f"not allowed: {why}") for pattern, why in FORBIDDEN_CODE for m in pattern.finditer(text)]
    for match in CALL.finditer(text):
        callee = re.sub(r"\s+", "", match.group(1))
        if callee.startswith("sdk.random.") or not any(RANDOMISH.search(part) for part in callee.split(".")):
            continue
        problems.append((line(match.start()), f"not allowed: {callee}(): draw game chance from sdk.random, and outcomes from sdk.run samples"))
    return problems


def _lines(path: Path) -> bytes:
    """File contents with line endings normalised, since Git may check text out with CRLF."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def _owned(file: str, where: str) -> str:
    """Prefix an error's location with the file that owns it, unless it already names one."""
    return where if "#" in where else f"{file}#{where}"


def _concept_map(root: Path, relative: str, issues: list[Issue]) -> dict[str, Any] | None:
    path = root / relative
    if not path.is_file():
        issues.append(Issue("error", "concept_map", f"concept map not found: {relative}"))
        return None
    concept_map = json.loads(path.read_text(encoding="utf-8"))
    problems = errors(validate_concepts(concept_map, root))
    if problems:
        issues += [Issue("error", _owned(relative, i.where), i.message) for i in problems]
        return None
    return concept_map
