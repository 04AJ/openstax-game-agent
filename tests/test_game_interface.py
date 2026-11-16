"""The game interface: Founders conforms, the registry builds games, and the generic opponent plays any engine."""

import pytest

from core.game_interface import EngineSpec, GameProtocol, OpponentProtocol, PackProtocol, missing_members
from games.founders import Game, load_pack
from games.founders.llm_opponent import LLMOpponent
from games.founders.opponent import ScriptedOpponent
from games.registry import BUILTIN_ENGINES, FOUNDERS, EngineUnavailable, get_engine, settings_checks
from games.scripted import GenericScriptedOpponent

PACK = load_pack()


# --------------------------------------------------------------------------- conformance


def test_founders_game_conforms():
    game = Game(PACK, seed=1)
    assert isinstance(game, GameProtocol)
    assert missing_members(game, GameProtocol) == []


def test_founders_pack_and_opponents_conform():
    assert isinstance(PACK, PackProtocol) and missing_members(PACK, PackProtocol) == []
    for opponent in (ScriptedOpponent(), LLMOpponent(PACK, client=None), GenericScriptedOpponent()):
        assert isinstance(opponent, OpponentProtocol), opponent
        assert missing_members(opponent, OpponentProtocol) == []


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


def test_log_event_is_public_and_sequenced():
    game = Game(PACK, seed=1)
    seq = game.log_event("system", "note", {"x": 1})
    assert game.events[-1] == {"seq": seq, "round": 1, "actor": "system", "kind": "note", "data": {"x": 1}}


# --------------------------------------------------------------------------- registry


def test_registry_has_founders():
    assert get_engine("founders") is FOUNDERS and isinstance(FOUNDERS, EngineSpec)
    assert set(BUILTIN_ENGINES) == {"founders"}
    assert settings_checks() == {"founders": FOUNDERS.check_settings}


def test_unknown_engine_is_unavailable():
    with pytest.raises(EngineUnavailable, match="cannot be played"):
        get_engine("chess")


def test_spec_builds_a_game_with_settings():
    settings = {"schema_version": "0.1", "settings_id": "s", "name": "S", "rules": {"rounds": 4}}
    game = FOUNDERS.create_game(FOUNDERS.load_pack(), seed=3, opponent=FOUNDERS.scripted_opponent(), settings=settings)
    assert game.seed == 3 and game.rules["rounds"] == 4 and game.opponent.mode == "scripted"
    with pytest.raises(ValueError):
        FOUNDERS.check_settings({**settings, "rules": {"nope": 1}})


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


def test_generic_opponent_plays_a_full_founders_game():
    game = Game(PACK, seed=2, opponent=GenericScriptedOpponent(score_field="chance"))
    while not game.over:
        game.act({"type": "pass"})
    assert any(e["actor"] == "opponent" and e["kind"] == "breed" for e in game.events)
