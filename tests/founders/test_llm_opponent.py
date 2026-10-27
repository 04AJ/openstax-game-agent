"""LLM opponent with a fake Anthropic client: tool use, the Grounding post-check, and every fallback."""

import json
from types import SimpleNamespace as NS

import pytest

from core.genetics import run
from games.founders import Game, load_pack
from games.founders.grounding import allowed_passages
from games.founders.llm_opponent import TOOLS, LLMOpponent
from server.db import EventLog

PACK = load_pack()
PRIMARY = PACK.concepts["monohybrid-cross"]["primary_passage"]
GOOD = {
    "habitat": "tall-grass",
    "text": (
        "Right! You crossed L/l with L/l. Each parent makes L or l gametes, so the square gives "
        "3 long tail : 1 short tail. Only the short-tailed quarter fits Tall Grass."
    ),
    "citations": [PRIMARY],
    "claims": [
        {"field": "parents", "value": ["L/l", "L/l"]},
        {"field": "phenotype_ratio", "value": [["long tail", 3], ["short tail", 1]]},
    ],
}


class FakeClient:
    """Stands in for anthropic.Anthropic. Each step is the tool calls of one response,
    a prebuilt response, or an exception to raise. When steps run out, the model ends its turn."""

    def __init__(self, *steps):
        self.steps = list(steps)
        self.requests = []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        step = self.steps.pop(0) if self.steps else []
        if isinstance(step, Exception):
            raise step
        if hasattr(step, "content"):
            return step
        n = len(self.requests)
        blocks = [NS(type="tool_use", id=f"toolu_{n}_{i}", name=name, input=args) for i, (name, args) in enumerate(step)]
        usage = NS(input_tokens=100, output_tokens=20, cache_read_input_tokens=90, cache_creation_input_tokens=0)
        if not blocks:
            return NS(content=[NS(type="text", text="Done.")], stop_reason="end_turn", usage=usage)
        return NS(content=blocks, stop_reason="tool_use", usage=usage)

    def tool_results(self, request_index):
        """The tool_result blocks sent back in a given request."""
        return [b for b in self.requests[request_index]["messages"][-1]["content"] if isinstance(b, dict) and b.get("type") == "tool_result"]


def make_game(*steps, seed=1):
    client = FakeClient(*steps)
    return Game(PACK, seed=seed, opponent=LLMOpponent(PACK, client)), client


def student_breed(game):
    """Two L/l parents onto Tall Grass with the correct 3:1 prediction."""
    a, b = (game._add_colony("student", "tail-length", "L/l", None, "test", revealed=True) for _ in range(2))
    game.act(
        {
            "type": "breed",
            "parent1": a.id,
            "parent2": b.id,
            "hex": game.free_hexes("tail-length", "student")[0],
            "prediction": {"assumed": ["L/l", "L/l"], "phenotype_ratio": {"long tail": 3, "short tail": 1}},
        }
    )


def events(game, kind, actor=None):
    return [e for e in game.events if e["kind"] == kind and (actor is None or e["actor"] == actor)]


def submit(explanation):
    return ("submit_explanation", explanation)


PASS = ("apply_move", {"move_id": "pass"})
SIMULATE = ("simulate_cross", {"gene": "tail-length", "parent1": "L/l", "parent2": "L/l"})


# --------------------------------------------------------------------------- the happy path


def test_grounded_explanation_is_shown_and_move_applied():
    game, client = make_game([SIMULATE, ("legal_moves", {}), ("get_learner_profile", {})], [submit(GOOD), PASS])
    student_breed(game)

    explanation = events(game, "explanation")[-1]
    assert explanation["source"] == "llm" and explanation["data"] == GOOD
    grounding = events(game, "grounding")[-1]["data"]
    assert grounding["passed"] and grounding["source"] == "llm" and grounding["attempts"] == [{"problems": []}]
    move = events(game, "pass", "opponent")[-1]
    assert move["source"] == "llm" and move["seq"] > explanation["seq"]
    assert not events(game, "opponent_fallback")
    assert len(client.requests) == 2  # the turn ends as soon as a move is applied

    simulated, legal, profile = (json.loads(r["content"]) for r in client.tool_results(1))
    assert simulated == run("monohybrid_cross", PACK.genes["tail-length"], parent1="L/l", parent2="L/l")
    assert "pass" in {m["id"] for m in legal["actions"]}
    assert profile["predictions"] == 1 and profile["correct"] == 1


def test_request_shape_caches_the_whole_section():
    game, client = make_game([PASS])
    game.act({"type": "pass"})
    request = client.requests[0]
    assert request["model"] == "claude-opus-5-5"
    assert {t["name"] for t in request["tools"]} == {t["name"] for t in TOOLS} == {
        "legal_moves", "simulate_cross", "get_learner_profile", "apply_move", "submit_explanation"
    }
    passages = request["system"][-1]
    assert passages["cache_control"] == {"type": "ephemeral"}
    assert all(f'id="{pid}"' in passages["text"] for pid in PACK.passages)
    assert "owe no explanation" in request["messages"][0]["content"]
    assert events(game, "pass", "opponent")[-1]["source"] == "llm"


def test_system_prompt_is_identical_across_games():
    first, c1 = make_game([PASS])
    second, c2 = make_game([PASS], seed=9)
    first.act({"type": "pass"})
    second.act({"type": "pass"})
    assert c1.requests[0]["system"] == c2.requests[0]["system"]  # byte-stable, so the cache hits


# --------------------------------------------------------------------------- grounding failures trigger the fallback


def _not_allowed_passage():
    habitat = PACK.habitats["tall-grass"]
    allowed = allowed_passages(PACK, habitat, misconceptions=habitat.opponent_targets)
    return next(pid for pid in PACK.passages if pid not in allowed)


BAD = {
    "bad citation id": ({**GOOD, "citations": ["fs-id0000000"]}, "not a passage id"),
    "citation outside the habitat": ({**GOOD, "citations": None}, "not one of this habitat's passages"),
    "wrong ratio claim": (
        {**GOOD, "claims": [{"field": "phenotype_ratio", "value": [["long tail", 1], ["short tail", 1]]}]},
        "but the calculator gives",
    ),
    "wrong ratio in the text": ({**GOOD, "text": GOOD["text"].replace("3 long tail : 1", "1 long tail : 1")}, "states the ratio"),
    "wrong probability in the text": ({**GOOD, "text": GOOD["text"] + " That is a 1/3 chance."}, "not in the calculator result or a cited passage"),
    "out-of-scope term": ({**GOOD, "text": GOOD["text"] + " It works like a dihybrid cross."}, "out of scope"),
    "missing ratio claim": ({**GOOD, "claims": [GOOD["claims"][0]]}, "missing a claim"),
    "uncited prose": ({**GOOD, "citations": []}, "schema"),
}


@pytest.mark.parametrize("case", BAD)
def test_failed_check_twice_shows_the_template(case):
    bad, message = BAD[case]
    if bad["citations"] is None:
        bad = {**bad, "citations": [_not_allowed_passage()]}
    game, client = make_game([SIMULATE], [submit(bad)], [submit(bad)], [PASS])
    student_breed(game)

    explanation = events(game, "explanation")[-1]
    assert explanation["source"] == "fallback"
    template = explanation["data"]
    assert template != bad and "3 long tail : 1 short tail" in template["text"]
    grounding = events(game, "grounding")[-1]["data"]
    assert grounding["source"] == "fallback" and grounding["passed"]  # the template itself is grounded
    assert len(grounding["attempts"]) == 2
    assert all(any(message in p for p in a["problems"]) for a in grounding["attempts"])
    # the retry prompt listed the problems, and the turn still finished with the LLM's move
    assert any(message in r["content"] and r.get("is_error") for r in client.tool_results(2))
    assert events(game, "pass", "opponent")[-1]["source"] == "llm"


def test_retry_that_passes_is_shown():
    bad = {**GOOD, "citations": ["fs-id0000000"]}
    game, _ = make_game([submit(bad)], [submit(GOOD), PASS])
    student_breed(game)
    assert events(game, "explanation")[-1]["source"] == "llm"
    attempts = events(game, "grounding")[-1]["data"]["attempts"]
    assert len(attempts) == 2 and attempts[0]["problems"] and not attempts[1]["problems"]


# --------------------------------------------------------------------------- the opponent only ever plays legal moves


def test_illegal_move_is_refused_and_the_model_tries_again():
    game, client = make_game([submit(GOOD), ("apply_move", {"move_id": "breed:c1+c2@0,0"})], [PASS])
    student_breed(game)
    refusal = client.tool_results(1)[-1]
    assert refusal["is_error"] and "not a legal move" in refusal["content"]
    assert len([e for e in game.events if e["actor"] == "opponent" and e["kind"] in ("breed", "recruit", "pass")]) == 1


def test_moving_before_explaining_is_refused():
    game, client = make_game([PASS], [submit(GOOD), PASS])
    student_breed(game)
    assert "submit your explanation" in client.tool_results(1)[0]["content"]
    assert events(game, "explanation")[-1]["seq"] < events(game, "pass", "opponent")[-1]["seq"]


def test_only_one_action_per_turn():
    game, client = make_game([submit(GOOD), PASS, ("apply_move", {"move_id": "pass"})])
    student_breed(game)
    assert len(events(game, "pass", "opponent")) == 1


def test_llm_breeds_with_the_adapter_result():
    game, _ = make_game()
    move = next(m for m in game.opponent_moves() if m["type"] == "breed")
    game.opponent.client.steps = [[("apply_move", {"move_id": move["id"]})]]
    game.act({"type": "pass"})
    bred = events(game, "breed", "opponent")[-1]
    assert bred["source"] == "llm" and bred["data"]["chance"] == move["chance"] and bred["data"]["habitat"] == move["habitat"]


def test_llm_picks_the_trade_offer():
    game, _ = make_game([PASS])
    game.act({"type": "pass"})  # round 1; the next round's opponent picks round 3's offer
    options = game.trade_moves()
    assert options
    choice = options[-1]
    game.opponent.client.steps = [[("get_learner_profile", {})], [("apply_move", {"move_id": choice["id"]}), PASS]]
    game.act({"type": "pass"})
    assert game.pending_trade["index"] == int(choice["id"].split(":")[1])
    assert "genotype" not in game.view()["pending_trade"]


# --------------------------------------------------------------------------- the scripted opponent takes over


def test_api_failure_falls_back_to_scripted():
    game, _ = make_game(ConnectionError("network down"))
    student_breed(game)
    explanation = events(game, "explanation")[-1]
    assert explanation["source"] == "fallback" and events(game, "grounding")[-1]["data"]["attempts"] == []
    assert "network down" in events(game, "opponent_fallback")[-1]["data"]["reason"]
    moves = [e for e in game.events if e["actor"] == "opponent" and e["kind"] in ("breed", "recruit", "pass")]
    assert len(moves) == 1 and moves[0]["source"] == "fallback"


def test_refusal_falls_back_to_scripted():
    refusal = NS(content=[], stop_reason="refusal", usage=None)
    game, _ = make_game(refusal)
    game.act({"type": "pass"})
    assert "declined" in events(game, "opponent_fallback")[-1]["data"]["reason"]


def test_ending_the_turn_without_a_move_falls_back():
    game, _ = make_game([("legal_moves", {})])  # then the fake ends its turn
    game.act({"type": "pass"})
    assert "without a legal move" in events(game, "opponent_fallback")[-1]["data"]["reason"]
    assert [e["source"] for e in game.events if e["actor"] == "opponent" and e["kind"] in ("breed", "recruit", "pass")] == ["fallback"]


def test_runaway_tool_loop_is_capped():
    game, client = make_game(*[[("legal_moves", {})]] * 20)
    game.act({"type": "pass"})
    assert len(client.requests) == game.opponent.max_requests
    assert events(game, "opponent_fallback")


def test_full_game_with_a_flaky_llm_finishes():
    """Every other call fails; the game still runs to the end and every explanation is grounded."""
    steps = []
    for i in range(200):
        steps.append(ConnectionError("flaky") if i % 2 else [PASS])
    game, _ = make_game(*steps)
    while not game.over:
        game.act({"type": "pass"})
    assert game.over
    assert all(e["data"]["passed"] for e in events(game, "grounding"))
    assert {e["data"]["move_fallback"] for e in events(game, "llm_turn")} == {True, False}


# --------------------------------------------------------------------------- tools and logging


def test_simulate_cross_rejects_bad_input():
    game, client = make_game([("simulate_cross", {"gene": "wings", "parent1": "A/a", "parent2": "A/a"})], [PASS])
    game.act({"type": "pass"})
    result = client.tool_results(1)[0]
    assert result["is_error"] and "unknown gene" in result["content"]


def test_test_cross_explanation_can_come_from_the_llm():
    explanation = {
        "habitat": "tall-grass",
        "text": "A test cross with the l/l tester shows which allele your long-tailed colony hides.",
        "citations": [PACK.concepts[PACK.data["test_cross"]["concept"]]["primary_passage"]],
        "claims": [{"field": "tester", "value": "l/l"}],
    }
    game, client = make_game([("simulate_cross", {"gene": "tail-length", "parent1": "L/l", "parent2": "l/l"})], [submit(explanation), PASS])
    game.act({"type": "test_cross", "colony": "c2"})
    assert '"student_action": "test_cross"' in client.requests[0]["messages"][0]["content"]
    assert events(game, "explanation")[-1]["source"] == "llm"
    assert events(game, "grounding")[-1]["data"]["kind"] == "test_cross"


def test_grounding_failure_rate_is_reported(tmp_path):
    bad = {**GOOD, "citations": ["fs-id0000000"]}
    log = EventLog(tmp_path / "log.sqlite")
    for i, steps in enumerate(([[submit(GOOD), PASS]], [[submit(bad)], [submit(GOOD), PASS]], [[submit(bad)], [submit(bad)], [PASS]])):
        game, _ = make_game(*steps)
        student_breed(game)
        log.add_game(game.id, game.seed, "test")
        log.add_events(game.id, game.events)
    report = log.grounding()
    assert report == {
        "llm_explanations": 3,
        "accepted_first_try": 1,
        "accepted_on_retry": 1,
        "fell_back_to_template": 1,
        "first_try_failure_rate": 2 / 3,
    }
