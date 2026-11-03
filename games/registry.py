"""Engine registry: the EngineSpec for each engine the server can play.

Built-in engines (Founders) are registered here. Generated engines live in the library: their
EngineSpec runs each game in a sandboxed process (core.sandbox) from the engine version's
directory, and checks their packs and settings there too.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from core.calculators import allow_unapproved
from core.engine_pack import load_engine_pack
from core.game_interface import EngineSpec
from core.sandbox import EngineCrash, SandboxGame, SandboxProcess
from core.sandbox.gates import check_pack

from .founders import Game, game_rules, load_pack
from .founders.llm_opponent import create_llm_opponent, llm_unavailable_reason
from .founders.opponent import ScriptedOpponent


class EngineUnavailable(LookupError):
    """No engine with that id can be played on this server."""


FOUNDERS = EngineSpec(
    engine_id="founders",
    name="Founders",
    pack_schema="founders-pack",
    load_pack=load_pack,
    create_game=lambda pack, seed=None, opponent=None, settings=None: Game(pack, seed=seed, opponent=opponent, settings=settings),
    check_settings=game_rules,
    scripted_opponent=ScriptedOpponent,
    create_llm_opponent=create_llm_opponent,
    llm_unavailable_reason=llm_unavailable_reason,
)

BUILTIN_ENGINES: dict[str, EngineSpec] = {FOUNDERS.engine_id: FOUNDERS}


def get_engine(engine_id: str) -> EngineSpec:
    """A built-in engine. Generated engines come from engine_for (they need their library entry)."""
    try:
        return BUILTIN_ENGINES[engine_id]
    except KeyError:
        raise EngineUnavailable(f"engine {engine_id!r} cannot be played on this server yet") from None


def settings_checks() -> dict[str, object]:
    """Each built-in engine's settings check, for core.library.Library."""
    return {engine_id: spec.check_settings for engine_id, spec in BUILTIN_ENGINES.items()}


def engine_for(entry: Any, library: Any) -> EngineSpec:
    """The EngineSpec for a library engine version (a core.library Entry)."""
    manifest = library.read(entry)
    if manifest.get("builtin") or manifest["engine_id"] in BUILTIN_ENGINES:
        return get_engine(manifest["engine_id"])
    return generated_spec(entry.path, manifest)


def generated_spec(engine_dir: Path, manifest: dict[str, Any]) -> EngineSpec:
    """A generated engine: packs load in the server, games run in a sandboxed process."""
    engine_dir = Path(engine_dir)
    score_field = manifest.get("score_field", "score")

    def create_game(pack: Any, seed: int | None = None, opponent: Any = None, settings: dict[str, Any] | None = None) -> SandboxGame:
        return SandboxGame(engine_dir, pack.root, seed=seed, settings=settings, score_field=score_field)

    return EngineSpec(
        engine_id=manifest["engine_id"],
        name=manifest["name"],
        pack_schema=manifest.get("pack_schema", "pack.schema.json"),
        load_pack=lambda pack_path, root=None: load_engine_pack(Path(root) if root else Path(pack_path).parent),
        create_game=create_game,
        check_settings=lambda settings: _sandbox_settings_check(engine_dir, settings),
        scripted_opponent=lambda: _SCRIPTED,
        create_llm_opponent=None,
        llm_unavailable_reason=lambda: "Generated engines play the scripted rival.",
    )


class _Scripted:
    mode = "scripted"

    def describe(self) -> dict[str, Any]:
        return {"mode": self.mode, "label": "Scripted rival"}


_SCRIPTED = _Scripted()


def _sandbox_settings_check(engine_dir: Path, settings: dict[str, Any]) -> Any:
    """The engine's rules with these settings; ValueError if it cannot use them (or cannot run)."""
    with allow_unapproved():  # checking settings while pairing is an instructor's action, not play
        process = SandboxProcess(engine_dir)
    try:
        return process.call("check_settings", settings=settings)[0]  # raises ValueError on bad settings
    except EngineCrash as err:
        raise ValueError(f"the engine could not check the settings: {str(err).splitlines()[0]}") from None
    finally:
        process.close()


def library_hooks(library: Any) -> tuple[Callable[[str], Any], Callable[[str], Any]]:
    """(pack_checker, settings_checker) for core.library.Library: generated engines, checked in the sandbox
    against the engine's latest library version."""

    def latest(engine_id: str) -> Any:
        if engine_id in BUILTIN_ENGINES or not library.exists("engines", engine_id):
            return None
        entry = library.get("engines", engine_id)
        return entry if (entry.path / "engine.py").is_file() else None  # a manifest without code has nothing to run

    def pack_checker(game: str) -> Callable[[dict[str, Any], Path], list[str]] | None:
        entry = latest(game)
        if entry is None:
            return None

        def check(pack: dict[str, Any], pack_dir: Path) -> list[str]:
            concepts = json.loads((pack_dir / "concepts.json").read_text(encoding="utf-8"))
            extract = json.loads((pack_dir / "extract.json").read_text(encoding="utf-8"))
            return check_pack(entry.path, pack, concepts, extract)

        return check

    def settings_checker(engine_id: str) -> Callable[[dict[str, Any]], Any] | None:
        entry = latest(engine_id)
        return None if entry is None else (lambda settings: _sandbox_settings_check(entry.path, settings))

    return pack_checker, settings_checker


__all__ = ["BUILTIN_ENGINES", "FOUNDERS", "EngineUnavailable", "engine_for", "generated_spec", "get_engine", "library_hooks", "settings_checks"]

