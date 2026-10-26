"""Engine registry: the EngineSpec for each engine the server can play.

Built-in engines are registered here. Generated engines (step 9) are resolved from the
library and run in a sandbox; until then, asking for one raises EngineUnavailable.
"""

from __future__ import annotations

from core.game_interface import EngineSpec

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
    try:
        return BUILTIN_ENGINES[engine_id]
    except KeyError:
        raise EngineUnavailable(f"engine {engine_id!r} cannot be played on this server yet") from None


def settings_checks() -> dict[str, object]:
    """Each built-in engine's settings check, for core.library.Library."""
    return {engine_id: spec.check_settings for engine_id, spec in BUILTIN_ENGINES.items()}
