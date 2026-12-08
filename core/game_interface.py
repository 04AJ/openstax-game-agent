"""The contract between the server and a game engine.

Every engine is generated and implements this interface (through core/engine_base.py, run in
the sandbox), so the server, opponents, grounding, and event logging stay shared.

    GameProtocol      one game in progress
    OpponentProtocol  something that takes the opponent's turn
    PackProtocol      a loaded, validated pack (what passages and the section come from)
    EngineSpec        how the server builds packs, games, and opponents for one engine

The rival (games/scripted.py) uses only GameProtocol.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Protocol, runtime_checkable


@runtime_checkable
class GameProtocol(Protocol):
    id: str
    seed: int
    round: int
    over: bool
    events: list[dict[str, Any]]  # every event: {seq, round, actor, kind, data[, source]}
    rules: dict[str, Any]
    opponent: Any  # an OpponentProtocol; the server may swap it between rounds

    def act(self, action: dict[str, Any]) -> None:
        """Apply one student action, then let the opponent play. Raises ValueError if illegal (state unchanged)."""

    def view(self) -> dict[str, Any]:
        """Everything the student may see, JSON-serializable. Must include id, round, over, and events."""

    def log_event(self, actor: str, kind: str, data: dict[str, Any], source: str | None = None) -> int:
        """Append an event and return its seq."""

    def log_explanation(self, request: Any, explanation: dict[str, Any], source: str, attempts: list[dict[str, Any]] | None = None) -> None:
        """Show the student an explanation after the grounding check; log the check result."""

    def opponent_moves(self) -> list[dict[str, Any]]:
        """Every legal opponent action this turn, each with a unique "id". Include {"id": "pass"} when passing is legal."""

    def apply_opponent_move(self, move_id: str, source: str) -> None:
        """Apply one legal opponent move by id. Raises ValueError for anything else."""

    def trade_moves(self) -> list[dict[str, Any]]:
        """Trade offers the opponent may make next round; [] for engines without trades."""

    def choose_trade(self, move_id: str) -> None:
        """Pick one of trade_moves(). Never called when trade_moves() is empty."""

    def learner_profile(self) -> dict[str, Any]:
        """What the student's play so far shows (predictions, misconceptions)."""


@runtime_checkable
class OpponentProtocol(Protocol):
    mode: str  # "scripted"

    def describe(self) -> dict[str, Any]:
        """What the UI calls this opponent: at least {"mode", "label"}."""

    def play(self, game: Any, owed: Any) -> None:
        """Show the explanation the student is owed (if any) via game.log_explanation, then make exactly one move."""


@runtime_checkable
class PackProtocol(Protocol):
    data: dict[str, Any]  # the pack JSON; data["license"]["attribution"] is shown with passages
    passages: dict[str, dict[str, Any]]  # passage id -> extract passage
    section: dict[str, str]  # {"number", "title"}


@dataclass(frozen=True)
class EngineSpec:
    """How to build everything for one engine. Callables raise ValueError on bad input."""

    engine_id: str
    name: str
    pack_schema: str  # core/schema name the engine's packs follow
    load_pack: Callable[..., PackProtocol]  # (pack_path, root) -> validated pack
    create_game: Callable[..., GameProtocol]  # (pack, seed=, opponent=, settings=) -> game
    check_settings: Callable[[dict[str, Any]], Any]  # raises ValueError if the engine cannot use the settings
    scripted_opponent: Callable[[], OpponentProtocol]


def missing_members(obj: Any, protocol: type) -> list[str]:
    """Protocol members `obj` lacks (attributes, or methods that are not callable). [] means it conforms."""
    missing = []
    names = {*getattr(protocol, "__annotations__", {}), *(n for n, v in vars(protocol).items() if callable(v) and not n.startswith("_"))}
    for name in sorted(names):
        if not hasattr(obj, name):
            missing.append(name)
        elif name not in getattr(protocol, "__annotations__", {}) and not callable(getattr(obj, name)):
            missing.append(f"{name} (not callable)")
    return missing
