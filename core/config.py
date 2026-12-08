"""Settings from the environment.

Every setting is `GAME_AGENT_<NAME>`:

    GAME_AGENT_DB                    the SQLite file (events, library index, runs)
    GAME_AGENT_LIBRARY               library versions (default: library/ beside the database)
    GAME_AGENT_JOBS                  skill jobs (default: skill-jobs/ beside the database)
    GAME_AGENT_SHIPPED               the shipped games seeded into every library (default: games/shipped/)
    GAME_AGENT_PIPELINE              "0" turns the pipeline off
    GAME_AGENT_PIPELINE_MODEL, _EFFORT
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "GAME_AGENT_"
DB_FILE = "game-agent.sqlite"


def env(name: str, default: str | None = None) -> str | None:
    """GAME_AGENT_<name>, else `default`."""
    return os.environ.get(PREFIX + name, default)


def var(name: str) -> str:
    """The variable's full name, for messages."""
    return PREFIX + name


def db_path(data: Path | None = None) -> Path:
    """GAME_AGENT_DB, else data/game-agent.sqlite."""
    explicit = env("DB")
    return Path(explicit) if explicit else (data or ROOT / "data") / DB_FILE


def library_root(db: Path) -> Path:
    return Path(env("LIBRARY") or db.parent / "library")


def jobs_root(db: Path) -> Path:
    return Path(env("JOBS") or db.parent / "skill-jobs")
