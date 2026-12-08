"""core/config.py: GAME_AGENT_ settings and the database file."""

import re

import pytest

from core import config

NAMES = ("DB", "LIBRARY", "JOBS", "PIPELINE", "PIPELINE_MODEL", "PIPELINE_EFFORT")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in NAMES:
        monkeypatch.delenv("GAME_AGENT_" + name, raising=False)


def test_settings_read_the_game_agent_names(monkeypatch):
    monkeypatch.setenv("GAME_AGENT_PIPELINE_MODEL", "new")
    assert config.env("PIPELINE_MODEL") == "new"
    assert config.env("PIPELINE_EFFORT", "high") == "high"
    assert config.var("PIPELINE") == "GAME_AGENT_PIPELINE"


def test_the_database_file(tmp_path, monkeypatch):
    assert config.db_path(tmp_path) == tmp_path / "game-agent.sqlite" == tmp_path / config.DB_FILE
    monkeypatch.setenv("GAME_AGENT_DB", str(tmp_path / "x.sqlite"))
    assert config.db_path(tmp_path) == tmp_path / "x.sqlite"
    assert config.library_root(tmp_path / "x.sqlite") == tmp_path / "library"
    assert config.jobs_root(tmp_path / "x.sqlite") == tmp_path / "skill-jobs"
    monkeypatch.setenv("GAME_AGENT_LIBRARY", str(tmp_path / "lib"))
    assert config.library_root(tmp_path / "x.sqlite") == tmp_path / "lib"


def test_the_pipeline_switch_names_its_variable(monkeypatch):
    from core.pipeline.llm import pipeline_unavailable_reason

    monkeypatch.setenv("GAME_AGENT_PIPELINE", "0")
    assert "GAME_AGENT_PIPELINE=0" in pipeline_unavailable_reason()


READ = re.compile(r"""(?:environ\.get\(|getenv\(|environ\[)["']GAME_AGENT_\w+["']\)?(?!\]\s*=)""")


def test_settings_are_read_through_core_config():
    found = []
    for folder in ("core", "games", "server", "skills"):
        for path in (config.ROOT / folder).rglob("*.py"):
            if path.name != "config.py" and READ.search(path.read_text(encoding="utf-8")):
                found.append(path.relative_to(config.ROOT).as_posix())
    assert found == []
