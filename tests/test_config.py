"""core/config.py: GAME_AGENT_ settings, the deprecated FOUNDERS_ names, and the database file."""

import logging

import pytest

from core import config

NAMES = ("DB", "LIBRARY", "JOBS", "PIPELINE", "PIPELINE_MODEL", "PIPELINE_EFFORT", "RIVAL", "RIVAL_MODEL", "RIVAL_EFFORT")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in NAMES:
        monkeypatch.delenv("GAME_AGENT_" + name, raising=False)
        monkeypatch.delenv("FOUNDERS_" + config.OLD_NAMES.get(name, name), raising=False)
    monkeypatch.setattr(config, "_warned", set())


def test_new_names_win_over_old_ones(monkeypatch):
    monkeypatch.setenv("GAME_AGENT_PIPELINE_MODEL", "new")
    monkeypatch.setenv("FOUNDERS_PIPELINE_MODEL", "old")
    assert config.env("PIPELINE_MODEL") == "new"
    assert config.env("PIPELINE_EFFORT", "high") == "high"


def test_old_names_still_work_with_one_warning(monkeypatch, caplog):
    monkeypatch.setenv("FOUNDERS_LLM", "0")  # the rival's old name
    with caplog.at_level(logging.WARNING, logger="game_agent.config"):
        assert config.env("RIVAL") == "0" and config.env("RIVAL") == "0"
    warnings = [r.getMessage() for r in caplog.records]
    assert warnings == ["FOUNDERS_LLM is deprecated; set GAME_AGENT_RIVAL instead"]


def test_the_database_file(tmp_path, monkeypatch):
    assert config.db_path(tmp_path) == tmp_path / "game-agent.sqlite"
    (tmp_path / "founders.sqlite").touch()
    assert config.db_path(tmp_path) == tmp_path / "founders.sqlite"  # a database from before the rename is kept
    (tmp_path / "game-agent.sqlite").touch()
    assert config.db_path(tmp_path) == tmp_path / "game-agent.sqlite"
    monkeypatch.setenv("GAME_AGENT_DB", str(tmp_path / "x.sqlite"))
    assert config.db_path(tmp_path) == tmp_path / "x.sqlite"
    assert config.library_root(tmp_path / "x.sqlite") == tmp_path / "library"
    monkeypatch.setenv("FOUNDERS_LIBRARY", str(tmp_path / "lib"))
    assert config.library_root(tmp_path / "x.sqlite") == tmp_path / "lib"


def test_switches_name_the_new_variable(monkeypatch):
    from core.pipeline.llm import pipeline_unavailable_reason
    from games.founders.llm_opponent import llm_unavailable_reason

    monkeypatch.setenv("FOUNDERS_PIPELINE", "0")
    monkeypatch.setenv("GAME_AGENT_RIVAL", "0")
    assert "GAME_AGENT_PIPELINE=0" in pipeline_unavailable_reason()
    assert "GAME_AGENT_RIVAL=0" in llm_unavailable_reason()


def test_no_module_reads_a_founders_variable_directly():
    import re

    found = []
    for folder in ("core", "games", "server", "skills"):
        for path in (config.ROOT / folder).rglob("*.py"):
            if path.name != "config.py" and re.search(r"environ(?:\.get)?\(?\[?[\"']FOUNDERS_", path.read_text(encoding="utf-8")):
                found.append(path.relative_to(config.ROOT).as_posix())
    assert found == []
