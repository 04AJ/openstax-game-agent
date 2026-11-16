"""Founders rules engine: legal moves, scoring, hidden information, and explanations."""

import json
from fractions import Fraction

import pytest
from jsonschema import Draft202012Validator

from core.genetics import cross
from core.schema import load_schema
from games.founders import RULES, ActionError, Game, load_pack
from games.founders.explain import distributions

PACK = load_pack()
EXPLANATION = Draft202012Validator(load_schema("explanation"))


@pytest.fixture
def game():
    return Game(PACK, seed=1)


def add(game, owner, gene, genotype, revealed=True):
    return game._add_colony(owner, gene, genotype, None, "test", revealed=revealed)


def counts(dist):
    """Turn exact fractions into whole-number counts, the way the UI submits them."""
    from math import lcm

    scale = lcm(*(p.denominator for p in dist.values()))
    return {k: int(p * scale) for k, p in dist.items()}


def perfect_prediction(game, a, b):
    """What a student who reasons correctly from the true genotypes would submit."""
    gene = game.gene(a)
    dists = distributions(gene, cross(gene, a.genotype, b.genotype))
    prediction = {"assumed": [a.genotype, b.genotype]}
    if gene.x_linked:
        prediction["by_sex"] = {sex: counts(d) for sex, d in dists.items()}
    else:
        prediction["phenotype_ratio"] = counts(dists["all"])
    return prediction


def breed(game, a, b, prediction=None, **extra):
    hex_id = game.free_hexes(a.gene, "student")[0]
    action = {"type": "breed", "parent1": a.id, "parent2": b.id, "hex": hex_id}
    action["prediction"] = prediction or perfect_prediction(game, a, b)
    game.act({**action, **extra})
    return _last_child(game)


def _last_child(game):
    event = [e for e in game.events if e["kind"] == "breed" and e["actor"] == "student"][-1]
    return game.colonies.get(event["data"]["child"])


def last(game, kind, actor=None):
    return [e for e in game.events if e["kind"] == kind and (actor is None or e["actor"] == actor)][-1]


# --------------------------------------------------------------------------- setup and hidden information


def test_starting_carriers_look_identical_and_stay_hidden(game):
    view = game.view()
    tails = [c for c in view["colonies"] if c["owner"] == "student" and c["gene"] == "tail-length"]
    assert {c["phenotype"] for c in tails} == {"long tail"}
    assert all(c["genotype"] is None and c["candidates"] == ["L/L", "L/l"] for c in tails)


def test_opponent_genotypes_are_never_shown(game):
    for colony in game.view()["colonies"]:
        if colony["owner"] == "opponent":
            assert colony["genotype"] is None and colony["candidates"] is None


def test_view_is_json(game):
    json.dumps(game.view())


def test_same_seed_same_game():
    def play(seed):
        g = Game(PACK, seed=seed)
        for _ in range(5):
            g.act({"type": "pass"})
        return g.events

    assert play(3) == play(3)


# --------------------------------------------------------------------------- breeding


def test_correct_prediction_earns_bonus_and_explanation(game):
    a, b = add(game, "student", "tail-length", "L/l"), add(game, "student", "tail-length", "L/l")
    before = game.supplies["student"]
    child = breed(game, a, b)
    event = last(game, "breed", "student")
    assert event["data"]["evaluation"]["correct"] is True
    assert event["data"]["bonus"] == RULES["prediction_bonus"]
    assert not game.colonies[child.id].contested_until
    assert game.supplies["student"] >= before + RULES["prediction_bonus"]
    explanation = last(game, "explanation")["data"]
    assert not list(EXPLANATION.iter_errors(explanation))
    assert "3 long tail : 1 short tail" in explanation["text"]


def test_wrong_prediction_is_contested(game):
    a, b = add(game, "student", "tail-length", "l/l"), add(game, "student", "tail-length", "l/l")
    opponent_before = game.supplies["opponent"]
    child = breed(game, a, b, {"assumed": ["l/l", "l/l"], "phenotype_ratio": {"long tail": 1, "short tail": 1}})
    event = last(game, "breed", "student")
    assert event["data"]["contested"] is True and event["data"]["settled"] is True
    assert game.colonies[child.id].contested_until == event["round"] + RULES["contest_rounds"]
    assert game.supplies["opponent"] >= opponent_before + RULES["contest_reward"]
    view = {c["id"]: c for c in game.view()["colonies"]}
    assert view[child.id]["contested"] and not view[child.id]["producing"]


def test_offspring_that_do_not_fit_return_to_the_harbor(game):
    a, b = add(game, "student", "tail-length", "L/L"), add(game, "student", "tail-length", "L/L")
    child = breed(game, a, b)  # always long-tailed; Tall Grass needs short tails
    assert child.hex is None and child.owner == "student"
    assert last(game, "breed", "student")["data"]["settled"] is False
    assert game.settlements["student"] == 0
    assert "joins your harbor" in last(game, "explanation")["data"]["text"]


def test_reasoning_bonus_needs_all_three_parts(game):
    a, b = add(game, "student", "tail-length", "L/l"), add(game, "student", "tail-length", "L/l")
    text = "a long enough sentence"
    breed(game, a, b, reasoning={"claim": text, "evidence": text, "reasoning": text})
    assert last(game, "breed", "student")["data"]["bonus"] == RULES["prediction_bonus"] + RULES["reasoning_bonus"]
    c, d = add(game, "student", "tail-length", "L/l"), add(game, "student", "tail-length", "L/l")
    breed(game, c, d, reasoning={"claim": text, "evidence": "", "reasoning": text})
    assert last(game, "breed", "student")["data"]["bonus"] == RULES["prediction_bonus"]


def test_breeding_reveals_parents_and_offspring(game):
    child = breed(game, game.colonies["c1"], game.colonies["c2"], {"assumed": ["L/L", "L/l"], "phenotype_ratio": {"long tail": 1}})
    view = {c["id"]: c for c in game.view()["colonies"]}
    assert view["c1"]["genotype"] == "L/L" and view["c2"]["genotype"] == "L/l"
    assert view[child.id]["genotype"] == child.genotype


def test_inference_and_punnett_scored_separately(game):
    # c1 is L/L and c2 is L/l; assuming both are L/l and applying the square correctly
    breed(game, game.colonies["c1"], game.colonies["c2"], {"assumed": ["L/l", "L/l"], "phenotype_ratio": {"long tail": 3, "short tail": 1}})
    evaluation = last(game, "breed", "student")["data"]["evaluation"]
    assert evaluation["punnett_correct"] is True
    assert evaluation["inference_correct"] is False
    assert evaluation["correct"] is False
    assert "misconceptions" not in evaluation
    assert "the same phenotypes can hide different genotypes" in last(game, "explanation")["data"]["text"]


@pytest.mark.parametrize(
    ("gene", "parents", "prediction"),
    [
        ("tail-length", ("L/l", "L/l"), {"phenotype_ratio": {"long tail": 2, "short tail": 1}}),
        ("coat-shade", ("CB/CW", "CB/CW"), {"phenotype_ratio": {"gray coat": 1}}),
        ("whisker-shape", ("Cw/+", "Cw/+"), {"phenotype_ratio": {"curly whiskers": 3, "straight whiskers": 1}}),
        ("eye-color", ("W/W", "w/Y"), {"by_sex": {"female": {"red eyes": 1}, "male": {"white eyes": 1}}}),
        ("vigor", ("H/h", "h/h"), {"phenotype_ratio": {"unaffected": 1}}),
    ],
)
def test_a_wrong_prediction_gets_the_real_cross_without_a_label(gene, parents, prediction):
    game = Game(PACK, seed=2)
    game.settlements["student"] = 10  # unlock every tier
    a, b = add(game, "student", gene, parents[0]), add(game, "student", gene, parents[1])
    breed(game, a, b, {"assumed": list(parents), **prediction})
    evaluation = last(game, "breed", "student")["data"]["evaluation"]
    assert evaluation["correct"] is False and evaluation["inference_correct"] is True and evaluation["punnett_correct"] is False
    explanation = last(game, "explanation")["data"]
    assert "misconception" not in explanation and "the Punnett square gives" in explanation["text"]
    assert last(game, "grounding")["data"]["passed"], last(game, "grounding")["data"]["problems"]
    habitat = PACK.habitat_for_gene(gene)
    assert game.learner_profile()["wrong_predictions_by_concept"] == {habitat.concept: 1}


def test_x_linked_prediction_needs_both_sexes():
    game = Game(PACK, seed=2)
    game.settlements["student"] = 10
    a, b = add(game, "student", "eye-color", "W/w"), add(game, "student", "eye-color", "W/Y")
    with pytest.raises(ActionError, match="by_sex"):
        breed(game, a, b, {"assumed": ["W/w", "W/Y"], "phenotype_ratio": {"red eyes": 3, "white eyes": 1}})
    breed(game, a, b)
    assert last(game, "breed", "student")["data"]["evaluation"]["correct"] is True


@pytest.mark.parametrize(
    ("setup", "message"),
    [
        (lambda g: ("c1", "c3", None), "same gene"),
        (lambda g: ("c1", "c1", None), "two different"),
        (lambda g: ("c1", "c2", "0,0"), "not a habitat"),
        (lambda g: ("c1", "c2", "-1,3"), "needs coat shade"),  # an ash-dunes hex
        (lambda g: (add(g, "student", "markings", "MS/m").id, add(g, "student", "markings", "MD/m").id, "-2,-1"), "unlocks at tier"),
        (lambda g: ("c1", "c4", "1,0"), "no colony"),  # c4 is the opponent's
    ],
)
def test_illegal_breeds_are_rejected(game, setup, message):
    p1, p2, hex_id = setup(game)
    action = {
        "type": "breed",
        "parent1": p1,
        "parent2": p2,
        "hex": hex_id or "1,0",
        "prediction": {"assumed": ["L/L", "L/L"], "phenotype_ratio": {"long tail": 1}},
    }
    round_before = game.round
    with pytest.raises(ActionError, match=message):
        game.act(action)
    assert game.round == round_before  # the round did not advance


def test_assumed_genotype_must_fit_the_phenotype(game):
    with pytest.raises(ActionError, match="cannot be colony"):
        breed(game, game.colonies["c1"], game.colonies["c2"], {"assumed": ["l/l", "L/l"], "phenotype_ratio": {"long tail": 1}})


def test_occupied_hex_is_rejected(game):
    a, b = add(game, "student", "tail-length", "l/l"), add(game, "student", "tail-length", "l/l")
    child = breed(game, a, b)  # always short-tailed, so it settles
    with pytest.raises(ActionError, match="already settled"):
        game.act({"type": "breed", "parent1": a.id, "parent2": b.id, "hex": child.hex, "prediction": perfect_prediction(game, a, b)})


# --------------------------------------------------------------------------- other actions


def test_test_cross_reveals_a_heterozygote_once_a_recessive_appears():
    revealed_any = False
    for seed in range(20):
        game = Game(PACK, seed=seed)
        game.act({"type": "test_cross", "colony": "c2"})  # c2 is L/l
        event = last(game, "test_cross")
        if "short tail" in event["data"]["observed"]:
            assert event["data"]["consistent"] == ["L/l"]
            assert game.view()["colonies"][1]["genotype"] == "L/l"
            revealed_any = True
        else:
            assert event["data"]["consistent"] == ["L/L", "L/l"]
            explanation = last(game, "explanation")["data"]
            assert "cannot prove a homozygote" in explanation["text"] and "misconception" not in explanation
    assert revealed_any


def test_test_cross_on_a_homozygote_never_rules_out_the_heterozygote(game):
    game.act({"type": "test_cross", "colony": "c1"})  # c1 is L/L: offspring always long
    assert last(game, "test_cross")["data"]["consistent"] == ["L/L", "L/l"]


def test_test_cross_costs_and_rejects_known_colonies(game):
    before = game.supplies["student"]
    game.act({"type": "test_cross", "colony": "c2"})
    assert game.supplies["student"] == before - RULES["test_cross_cost"]  # nothing settled yet, so no production
    known = add(game, "student", "tail-length", "L/l", revealed=True)
    with pytest.raises(ActionError, match="already know"):
        game.act({"type": "test_cross", "colony": known.id})
    with pytest.raises(ActionError, match="cannot be test-crossed"):
        game.act({"type": "test_cross", "colony": "c3"})  # coat shade is not in the pack's test_cross genes


def test_recruit_respects_tiers_and_cost(game):
    pool = PACK.data["parent_pool"]
    locked = next(i for i, e in enumerate(pool) if e["tier"] > 1)
    with pytest.raises(ActionError, match="unlocks at tier"):
        game.act({"type": "recruit", "pool_index": locked})
    game.supplies["student"] = 1
    with pytest.raises(ActionError, match="costs"):
        game.act({"type": "recruit", "pool_index": 0})
    game.supplies["student"] = 10
    game.act({"type": "recruit", "pool_index": 0})
    recruited = [c for c in game.view()["colonies"] if c["origin"] == "pool" and c["owner"] == "student"]
    assert recruited and recruited[0]["genotype"] == pool[0]["genotype"]  # pool animals are certified


def test_trade_hides_the_genotype_and_keeps_offer_when_unaffordable():
    game = Game(PACK, seed=4)
    while game.pending_trade is None:
        game.act({"type": "pass"})
    offer = game.view()["pending_trade"]
    assert "genotype" not in offer
    game.supplies["student"] = 0
    with pytest.raises(ActionError, match="costs"):
        game.act({"type": "trade", "accept": True})
    assert game.pending_trade is not None
    game.supplies["student"] = 10
    game.act({"type": "trade", "accept": True})
    traded = [c for c in game.view()["colonies"] if c["origin"] == "trade"][0]
    assert traded["genotype"] is None and len(traded["candidates"]) > 1


def test_late_onset_colony_looks_healthy_then_dies():
    game = Game(PACK, seed=5)
    colony = add(game, "student", "vigor", "H/h", revealed=False)
    assert game.visible_phenotype(colony) == "unaffected"
    onset = PACK.onset("vigor")
    for _ in range(onset):
        game.act({"type": "pass"})
    assert colony.id not in game.colonies
    assert last(game, "onset")["data"]["genotype"] == "H/h"
    assert "misconception" not in last(game, "explanation")["data"]


# --------------------------------------------------------------------------- full games


def play_full_game(seed):
    """A student who always breeds the best pair with a perfect prediction, else passes."""
    game = Game(PACK, seed=seed)
    while not game.over:
        mine = [c for c in game.colonies.values() if c.owner == "student"]
        options = []
        for i, a in enumerate(mine):
            for b in mine[i + 1:]:
                if a.gene != b.gene or not game.free_hexes(a.gene, "student"):
                    continue
                habitat = game.pack.habitat_at(game.free_hexes(a.gene, "student")[0])
                try:
                    chance = cross(game.gene(a), a.genotype, b.genotype).probability(phenotype=habitat.required_phenotype)
                except Exception:
                    continue
                options.append((chance, a, b))
        if options and max(o[0] for o in options) > 0:
            _, a, b = max(options, key=lambda o: o[0])
            breed(game, a, b)
        elif game.supplies["student"] >= RULES["recruit_cost"] and game.view()["pool"]:
            pool = game.view()["pool"]
            game.act({"type": "recruit", "pool_index": pool[game.round % len(pool)]["index"]})
        else:
            game.act({"type": "pass"})
    return game


@pytest.mark.parametrize("seed", range(5))
def test_full_game_runs_to_the_end_with_grounded_explanations(seed):
    game = play_full_game(seed)
    assert game.over and game.round == RULES["rounds"] + 1
    assert last(game, "game_over")["data"]["winner"] in ("student", "opponent", "tie")
    json.dumps(game.events)
    for event in game.events:
        if event["kind"] != "explanation":
            continue
        explanation = event["data"]
        assert not list(EXPLANATION.iter_errors(explanation)), explanation
        assert all(pid in PACK.passages for pid in explanation["citations"])
        assert explanation["habitat"] in PACK.habitats
    grounding = [e["data"] for e in game.events if e["kind"] == "grounding"]
    assert len(grounding) == sum(1 for e in game.events if e["kind"] == "explanation")
    assert all(g["passed"] and g["source"] == "scripted" for g in grounding), [g["problems"] for g in grounding]


def test_explanation_claims_match_the_adapter():
    game = play_full_game(0)
    breeds = [e for e in game.events if e["kind"] == "breed" and e["actor"] == "student"]
    explanations = [e for e in game.events if e["kind"] == "explanation" and e["seq"] - 1 in {b["seq"] for b in breeds}]
    assert breeds and len(explanations) == len(breeds)
    for breed_event, explanation in zip(breeds, explanations):
        result = breed_event["data"]["result"]
        for claim in explanation["data"]["claims"]:
            if claim["field"] == "parents":
                assert claim["value"] == result["parents"]
                continue
            value = result
            for part in claim["field"].split("."):
                value = value[part]
            assert value == claim["value"]


def test_student_progress_unlocks_tiers():
    game = play_full_game(1)
    assert game.unlocked_tier() >= 2
    assert Fraction(game.settlements["student"]) >= 2
