"""Per-game settings: rule overrides, the CER length check modes, and misconception focus."""

from fractions import Fraction

import pytest

from games.founders import RULES, ActionError, Game, SettingsError, game_rules, load_pack

from test_engine import add, breed, last  # tests/founders is on sys.path (rootdir-relative imports)

PACK = load_pack()
TEXT = "a long enough sentence"
CER = {"claim": TEXT, "evidence": TEXT, "reasoning": TEXT}


def settings(**fields):
    return {"schema_version": "0.1", "settings_id": "test", "name": "Test", **fields}


def tail_pair(game):
    return add(game, "student", "tail-length", "L/l"), add(game, "student", "tail-length", "L/l")


# --------------------------------------------------------------------------- rules


def test_no_settings_means_default_rules():
    assert Game(PACK, seed=1).rules == RULES
    assert game_rules(None) == RULES


def test_rule_overrides_apply_and_are_logged():
    game = Game(PACK, seed=1, settings=settings(rules={"rounds": 4, "starting_supplies": 9, "opponent_min_chance": "1/2"}))
    assert game.supplies == {"student": 9, "opponent": 9}
    assert game.rules["opponent_min_chance"] == Fraction(1, 2)
    assert game.events[0]["data"]["rules"]["rounds"] == 4
    assert game.view()["rounds"] == 4


def test_rounds_override_ends_the_game_early():
    game = Game(PACK, seed=1, settings=settings(rules={"rounds": 3}))
    for _ in range(3):
        game.act({"type": "pass"})
    assert game.over and game.round == 4


def test_overrides_do_not_leak_between_games():
    Game(PACK, seed=1, settings=settings(rules={"rounds": 3}))
    assert Game(PACK, seed=1).rules["rounds"] == RULES["rounds"]


@pytest.mark.parametrize(
    "bad",
    [
        settings(rules={"no_such_rule": 1}),
        settings(rules={"cer_mode": 1}),
        settings(rules={"rounds": 0}),
        settings(rules={"rounds": -2}),
        settings(cer={"mode": "sometimes"}),
        {"name": "missing ids"},
    ],
)
def test_bad_settings_are_refused(bad):
    with pytest.raises(SettingsError):
        Game(PACK, seed=1, settings=bad)


# --------------------------------------------------------------------------- CER length check


def test_view_reports_cer_mode():
    view = Game(PACK, seed=1, settings=settings(cer={"mode": "mandatory", "min_chars": 30, "bonus": 3})).view()
    assert view["cer"] == {"mode": "mandatory", "min_chars": 30, "bonus": 3}
    assert Game(PACK, seed=1).view()["cer"] == {"mode": "optional", "min_chars": 15, "bonus": 1}


def test_cer_off_ignores_reasoning():
    game = Game(PACK, seed=1, settings=settings(cer={"mode": "off"}))
    breed(game, *tail_pair(game), reasoning=CER)
    data = last(game, "breed", "student")["data"]
    assert data["bonus"] == RULES["prediction_bonus"]
    assert data["reasoning"] == {"claim": "", "evidence": "", "reasoning": ""}


def test_cer_optional_rewards_complete_reasoning_only():
    game = Game(PACK, seed=1, settings=settings(cer={"mode": "optional", "bonus": 3}))
    breed(game, *tail_pair(game), reasoning=CER)
    assert last(game, "breed", "student")["data"]["bonus"] == RULES["prediction_bonus"] + 3
    breed(game, *tail_pair(game))
    assert last(game, "breed", "student")["data"]["bonus"] == RULES["prediction_bonus"]


def test_cer_mandatory_refuses_incomplete_reasoning_without_changing_state():
    game = Game(PACK, seed=1, settings=settings(cer={"mode": "mandatory"}))
    a, b = tail_pair(game)
    before = (len(game.events), len(game.colonies), game.round, dict(game.supplies))
    with pytest.raises(ActionError, match="claim, evidence, and reasoning"):
        breed(game, a, b, reasoning={**CER, "evidence": "too short"})
    assert (len(game.events), len(game.colonies), game.round, dict(game.supplies)) == before
    breed(game, a, b, reasoning=CER)
    assert last(game, "breed", "student")["data"]["bonus"] == RULES["prediction_bonus"] + RULES["reasoning_bonus"]


def test_cer_min_chars_is_configurable():
    game = Game(PACK, seed=1, settings=settings(cer={"mode": "mandatory", "min_chars": 40}))
    with pytest.raises(ActionError, match="40 characters"):
        breed(game, *tail_pair(game), reasoning=CER)


# --------------------------------------------------------------------------- misconception focus


def test_focus_must_exist_in_the_pack():
    with pytest.raises(SettingsError, match="misconception_focus"):
        Game(PACK, seed=1, settings=settings(misconception_focus=["not-a-misconception"]))


def test_focus_limits_trade_offers():
    focus = "lethal-ignored-in-ratio"
    game = Game(PACK, seed=1, settings=settings(misconception_focus=[focus]))
    game.settlements["student"] = 99  # unlock every tier
    offers = PACK.data["trade_offers"]
    assert {offers[i]["misconception"] for i in game._trade_options()} == {focus}
    unfocused = Game(PACK, seed=1)
    unfocused.settlements["student"] = 99
    assert len(unfocused._trade_options()) == len(offers)
