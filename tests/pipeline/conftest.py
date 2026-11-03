"""These tests drive concept mapping through a fake Claude, often on §12.2 or §10.2, whose
committed concept maps would otherwise answer first. Tests of the committed maps turn them back on."""

import pytest

from core.pipeline import runner


@pytest.fixture(autouse=True)
def no_committed_maps(monkeypatch):
    monkeypatch.setattr(runner, "COMMITTED_MAPS", None)
