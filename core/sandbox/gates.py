"""Automatic checks a generated engine must pass before it can be saved (and later approved).

    1. conformance   engine.py loads in the sandbox, defines Game (a BaseGame subclass with
                     its hooks) and validate_pack, and the game satisfies GameProtocol
    2. example pack  the engine's example pack passes the checks every pack gets
                     (core.engine_pack) and the engine's own validate_pack
    3. simulated     several seeded games, a student picking random legal moves against the
       games         generic scripted rival, each run to game over without a crash, a hang,
                     or a refused legal move; unknown actions are refused with ValueError;
                     every explanation passes the grounding check, and there is at least one
    4. instructions  the manifest's how_to_play steps and move_names (core.instructions):
                     every move the games offered is described by its name, rule numbers
                     are placeholders, and no step gives away a textbook answer

The problems found are returned as plain sentences, which the engine generator sends back
to Claude for the next attempt.
"""

from __future__ import annotations

import json
import random
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.calculators import allow_unapproved
from core.engine_pack import generic_pack_issues
from core.instructions import instruction_problems

from .process import DEFAULT_TIMEOUT, EngineCrash, SandboxGame, SandboxProcess

SEEDS = 4
MAX_ACTIONS = 200


@dataclass
class GateReport:
    issues: list[str]
    games: list[dict[str, Any]] = field(default_factory=list)  # per simulated game: seed, actions, winner, explanations, move_types

    @property
    def passed(self) -> bool:
        return not self.issues


def write_pack_dir(pack: dict[str, Any], concepts: dict[str, Any], extract: dict[str, Any], folder: Path) -> Path:
    """A self-contained pack directory (pack.json, concepts.json, extract.json), like a library version."""
    folder.mkdir(parents=True, exist_ok=True)
    pack = {**pack, "concepts": "concepts.json", "source": {**pack.get("source", {}), "extract": "extract.json"}}
    concepts = {**concepts, "source": {**concepts["source"], "extract": "extract.json"}}
    for name, data in (("pack.json", pack), ("concepts.json", concepts), ("extract.json", extract)):
        (folder / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return folder


def _check_pack(engine_dir: Path, pack: dict[str, Any], concepts: dict[str, Any], extract: dict[str, Any], timeout: float = DEFAULT_TIMEOUT) -> list[str]:
    """Problems with a pack for this engine: the generic checks, then the engine's validate_pack."""
    manifest = json.loads((engine_dir / "manifest.json").read_text(encoding="utf-8"))
    schema = json.loads((engine_dir / manifest.get("pack_schema", "pack.schema.json")).read_text(encoding="utf-8"))
    problems = generic_pack_issues(pack, concepts, extract, schema, manifest["engine_id"])
    if problems:
        return problems
    with tempfile.TemporaryDirectory() as tmp:
        pack_dir = write_pack_dir(pack, concepts, extract, Path(tmp) / "pack")
        process = SandboxProcess(engine_dir, timeout)
        try:
            issues, _ = process.call("validate_pack", pack_dir=str(pack_dir.resolve()))
        except (EngineCrash, ValueError) as err:
            return [f"validate_pack failed: {err}"]
        finally:
            process.close()
    return [f"validate_pack: {i}" for i in issues]


def _run_gates(
    engine_dir: str | Path,
    pack: dict[str, Any],
    concepts: dict[str, Any],
    extract: dict[str, Any],
    seeds: int = SEEDS,
    max_actions: int = MAX_ACTIONS,
    timeout: float = DEFAULT_TIMEOUT,
) -> GateReport:
    engine_dir = Path(engine_dir)
    for name in ("manifest.json", "engine.py"):
        if not (engine_dir / name).is_file():
            return GateReport([f"the engine has no {name}"])

    # 1. conformance
    process = SandboxProcess(engine_dir, timeout)
    try:
        probe, _ = process.call("probe")
    except (EngineCrash, ValueError) as err:
        return GateReport([f"engine.py could not be loaded: {err}"])
    finally:
        process.close()
    if probe["problems"]:
        return GateReport(probe["problems"])

    # 2. the example pack
    problems = check_pack(engine_dir, pack, concepts, extract, timeout)
    if problems:
        return GateReport([f"example pack: {p}" for p in problems])

    # 3. simulated games
    manifest = json.loads((engine_dir / "manifest.json").read_text(encoding="utf-8"))
    issues: list[str] = []
    games: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as tmp:
        pack_dir = write_pack_dir(pack, concepts, extract, Path(tmp) / "pack")
        for seed in range(seeds):
            issues += _simulate(engine_dir, pack_dir, seed, manifest.get("score_field", "score"), max_actions, timeout, games)
            if len(issues) > 20:
                break
    if not issues and not any(g["explanations"] for g in games):
        issues.append("the rival never explained a move: student actions with an answer must return an ExplanationRequest")

    # 4. instructions on how to play
    if not issues:
        moves = {t for g in games for t in g["move_types"]}
        rules = next((g["rules"] for g in games if g.get("rules")), {})
        issues += instruction_problems(manifest, rules, moves, concepts, pack)
    return GateReport(list(dict.fromkeys(issues))[:30], games)


def _simulate(engine_dir: Path, pack_dir: Path, seed: int, score_field: str, max_actions: int, timeout: float, games: list[dict[str, Any]]) -> list[str]:
    where = f"simulated game (seed {seed})"
    try:
        game = SandboxGame(engine_dir, pack_dir, seed=seed, score_field=score_field, timeout=timeout)
    except (EngineCrash, ValueError) as err:
        return [f"{where}: could not start a game: {err}"]
    issues: list[str] = []
    rng = random.Random(seed)
    actions = 0
    move_types: set[str] = set()
    rules: dict[str, Any] = {}
    try:
        if game.missing:
            issues.append(f"the game lacks GameProtocol members: {game.missing}")
        try:
            game.act({"type": "__not_an_action__"})
            issues.append(f"{where}: an unknown action type was accepted; apply_student must raise ValueError for it")
        except ValueError:
            pass
        while actions < max_actions:
            view = game.view()
            rules = rules or view.get("rules") or {}
            if view.get("over"):
                break
            moves = view.get("student_moves") or []
            move_types.update(str(m.get("type")) for m in moves if isinstance(m, dict))
            if not moves:
                issues.append(f"{where}: round {view.get('round')} offers the student no moves, but the game is not over")
                break
            # A move type first, then a move of that type: a few kinds of move with many variants each
            # (a square of boxes to fill) would otherwise crowd the rare kinds out of the test.
            kind = rng.choice(sorted({str(m.get("type")) if isinstance(m, dict) else "" for m in moves}))
            action = rng.choice([m for m in moves if (str(m.get("type")) if isinstance(m, dict) else "") == kind])
            try:
                game.act(action)
            except ValueError as err:
                issues.append(f"{where}: the move {action} from student_moves was refused: {err}")
                break
            actions += 1
        else:
            issues.append(f"{where}: the game did not end within {max_actions} student actions (RULES['rounds'] should end it)")
        failed = [e["data"] for e in game.events if e["kind"] == "grounding" and not e["data"]["passed"]]
        for data in failed[:3]:
            issues.append(f"{where}: an explanation about {data.get('habitat')!r} failed the grounding check: {'; '.join(data['problems'][:4])}")
        over = next((e["data"] for e in game.events if e["kind"] == "game_over"), None)
        games.append({
            "seed": seed,
            "actions": actions,
            "over": game.over,
            "winner": over and over.get("winner"),
            "explanations": sum(1 for e in game.events if e["kind"] == "explanation"),
            "move_types": sorted(move_types),
            "rules": rules,
        })
    except EngineCrash as err:
        issues.append(f"{where}: the engine crashed after {actions} actions: {err}")
    finally:
        game.close()
    return issues


def check_pack(*args: Any, **kwargs: Any) -> list[str]:
    """Problems with a pack for this engine: the generic checks, then the engine's validate_pack.
    Checking may run generated adapters no one has approved yet (core/calculators/generated.py)."""
    with allow_unapproved():
        return _check_pack(*args, **kwargs)


def run_gates(*args: Any, **kwargs: Any) -> GateReport:
    """Every gate (see the module docstring), allowed to run generated adapters no one has approved
    yet: gating an engine is not serving it to a student."""
    with allow_unapproved():
        return _run_gates(*args, **kwargs)
