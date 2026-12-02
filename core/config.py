"""Settings from the environment.

Every setting is `GAME_AGENT_<NAME>`. The older `FOUNDERS_<NAME>` names (from when the
framework was the Founders prototype) are still read when the new one is unset, with a warning
once per name; the AI rival's were `FOUNDERS_LLM*` and are now `GAME_AGENT_RIVAL*`.

    GAME_AGENT_DB                    the SQLite file (events, library index, runs)
    GAME_AGENT_LIBRARY               library versions (default: library/ beside the database)
    GAME_AGENT_JOBS                  skill jobs (default: skill-jobs/ beside the database)
    GAME_AGENT_SHIPPED               the shipped games seeded into every library (default: games/shipped/)
    GAME_AGENT_PIPELINE              "0" turns the pipeline off
    GAME_AGENT_PIPELINE_MODEL, _EFFORT
    GAME_AGENT_RIVAL                 "0" turns the AI rival off
    GAME_AGENT_RIVAL_MODEL, _EFFORT
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIX, OLD_PREFIX = "GAME_AGENT_", "FOUNDERS_"
OLD_NAMES = {"RIVAL": "LLM", "RIVAL_MODEL": "LLM_MODEL", "RIVAL_EFFORT": "LLM_EFFORT"}
DB_FILE, OLD_DB_FILE = "game-agent.sqlite", "founders.sqlite"

log = logging.getLogger("game_agent.config")
_warned: set[str] = set()


def env(name: str, default: str | None = None) -> str | None:
    """GAME_AGENT_<name>, else the deprecated FOUNDERS_ name, else `default`."""
    value = os.environ.get(PREFIX + name)
    if value is not None:
        return value
    old = OLD_PREFIX + OLD_NAMES.get(name, name)
    value = os.environ.get(old)
    if value is None:
        return default
    if old not in _warned:
        _warned.add(old)
        log.warning("%s is deprecated; set %s instead", old, PREFIX + name)
    return value


def var(name: str) -> str:
    """The variable's current name, for messages."""
    return PREFIX + name


def db_path(data: Path | None = None) -> Path:
    """GAME_AGENT_DB, else data/game-agent.sqlite, or data/founders.sqlite when only that one
    exists (a database from before the rename keeps being used)."""
    explicit = env("DB")
    if explicit:
        return Path(explicit)
    data = data or ROOT / "data"
    new, old = data / DB_FILE, data / OLD_DB_FILE
    return old if old.exists() and not new.exists() else new


def library_root(db: Path) -> Path:
    return Path(env("LIBRARY") or db.parent / "library")


def jobs_root(db: Path) -> Path:
    return Path(env("JOBS") or db.parent / "skill-jobs")
