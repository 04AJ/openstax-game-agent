"""The game interface: a generated engine's game conforms, the registry builds specs, and the generic opponent plays any engine."""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.game_interface import EngineSpec, GameProtocol, OpponentProtocol, missing_members
from games.registry import EngineUnavailable, engine_for, generated_spec
from games.scripted import GenericScriptedOpponent

ROOT = Path(__file__).resolve().parents[1]
PUNNETT = ROOT / "games/examples/punnett_duel"
MANIFEST = json.loads((PUNNETT / "manifest.json").read_text(encoding="utf-8"))


def pack_dir(tmp_path: Path) -> Path:
    """Punnett Duel's example pack as a library pack version: pack.json, concepts.json, extract.json."""
    folder = tmp_path / "pack"
    folder.mkdir()
    shutil.copy(PUNNETT / "example-pack.json", folder / "pack.json")
    shutil.copy(ROOT / "packs/concepts/bio2e-12-2.concepts.json", folder / "concepts.json")
    shutil.copy(ROOT / "content/extracted/bio2e-12-2.json", folder / "extract.json")
    return folder


# --------------------------------------------------------------------------- conformance


def test_a_generated_engines_game_conforms(tmp_path):
    spec = generated_spec(PUNNETT, MANIFEST)
    game = spec.create_game(spec.load_pack(pack_dir(tmp_path) / "pack.json"), seed=1)
    try:
        assert isinstance(game, GameProtocol)
        assert missing_members(game, GameProtocol) == []
        assert game.seed == 1 and game.opponent.mode == "scripted"
    finally:
        game.close()


def test_the_generic_opponent_conforms():
    opponent = GenericScriptedOpponent()
    assert isinstance(opponent, OpponentProtocol) and missing_members(opponent, OpponentProtocol) == []
    assert opponent.describe() == {"mode": "scripted", "label": "Scripted rival"}


def test_missing_members_names_what_is_absent():
    class Half:
        id = "x"
        seed = 1

        def act(self, action):
            pass

        view = "not callable"

    missing = missing_members(Half(), GameProtocol)
    assert "act" not in missing and "id" not in missing
    assert "view (not callable)" in missing and "opponent_moves" in missing and "events" in missing


# --------------------------------------------------------------------------- registry


def test_generated_spec_describes_the_engine():
    spec = generated_spec(PUNNETT, MANIFEST)
    assert isinstance(spec, EngineSpec)
    assert (spec.engine_id, spec.name, spec.pack_schema) == ("punnett-duel", "Punnett Duel", "pack.schema.json")
    assert spec.scripted_opponent().describe() == {"mode": "scripted", "label": "Scripted rival"}


def test_an_engine_version_without_code_is_unavailable(tmp_path):
    entry = SimpleNamespace(id="chess", version=1, path=tmp_path)
    library = SimpleNamespace(read=lambda e: {"engine_id": "chess", "name": "Chess"})
    with pytest.raises(EngineUnavailable, match="has no engine.py"):
        engine_for(entry, library)
    (tmp_path / "engine.py").write_text("", encoding="utf-8")
    assert engine_for(entry, library).engine_id == "chess"


# --------------------------------------------------------------------------- generic scripted opponent


class Request:
    template = {"text": "the template"}


class FakeGame:
    """The smallest thing GenericScriptedOpponent needs."""

    def __init__(self, moves):
        self.moves = moves
        self.applied = []
        self.explained = []

    def opponent_moves(self):
        return self.moves

    def apply_opponent_move(self, move_id, source):
        self.applied.append((move_id, source))

    def log_explanation(self, request, explanation, source, attempts=None):
        self.explained.append((explanation, source))


def test_generic_opponent_explains_then_takes_the_best_scored_move():
    game = FakeGame([{"id": "a", "score": "1/4"}, {"id": "b", "score": "3/4"}, {"id": "c", "score": "3/4"}, {"id": "pass"}])
    GenericScriptedOpponent().play(game, Request())
    assert game.explained == [({"text": "the template"}, "scripted")]
    assert game.applied == [("b", "scripted")]


def test_generic_opponent_passes_when_nothing_scores():
    game = FakeGame([{"id": "a"}, {"id": "b", "score": "bad"}, {"id": "pass"}])
    GenericScriptedOpponent().play(game, None)
    assert game.explained == [] and game.applied == [("pass", "scripted")]


def test_generic_opponent_uses_the_declared_score_field():
    game = FakeGame([{"id": "a", "chance": 1}, {"id": "b", "score": 5}, {"id": "pass"}])
    GenericScriptedOpponent(score_field="chance").play(game, None)
    assert game.applied == [("a", "scripted")]


def test_generic_opponent_needs_a_legal_move():
    with pytest.raises(ValueError, match="no legal moves"):
        GenericScriptedOpponent().play(FakeGame([]), None)
