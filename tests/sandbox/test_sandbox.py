"""The engine sandbox and the gates, using the Punnett Duel example engine and broken copies of it."""

import json
import shutil
from pathlib import Path

import pytest

from core.sandbox import EngineCrash, EngineTimeout, SandboxGame, SandboxProcess
from core.sandbox.gates import check_pack, run_gates, write_pack_dir

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "games/examples/punnett_duel"
PACK = json.loads((EXAMPLE / "example-pack.json").read_text(encoding="utf-8"))
CONCEPTS = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))
EXTRACT = json.loads((ROOT / "content/extracted/bio2e-12-2.json").read_text(encoding="utf-8"))


@pytest.fixture
def pack_dir(tmp_path):
    return write_pack_dir(PACK, CONCEPTS, EXTRACT, tmp_path / "pack")


def broken(tmp_path, old, new, count=1):
    """A copy of the example engine with one piece of engine.py replaced."""
    folder = tmp_path / "engine"
    shutil.copytree(EXAMPLE, folder)
    source = (folder / "engine.py").read_text(encoding="utf-8")
    assert source.count(old) == count, old
    (folder / "engine.py").write_text(source.replace(old, new), encoding="utf-8")
    return folder


def gates(engine, **kwargs):
    return run_gates(engine, PACK, CONCEPTS, EXTRACT, **kwargs)


# --------------------------------------------------------------------------- the example engine


def test_example_engine_passes_every_gate():
    report = gates(EXAMPLE)
    assert report.passed, report.issues
    assert len(report.games) == 4 and all(g["over"] and g["explanations"] for g in report.games)


def test_sandboxed_game_plays_through_the_protocol(pack_dir):
    game = SandboxGame(EXAMPLE, pack_dir, seed=1)
    try:
        assert game.missing == [] and game.round == 1 and not game.over
        view = game.view()
        assert view["engine"] == "punnett-duel" and view["section"]["number"] == "12.2"
        assert view["student_moves"][-1] == {"type": "pass"} and len(view["state"]["table"]) == 3
        move = view["student_moves"][0]
        game.act(move)
        assert game.round == 2
        kinds = [e["kind"] for e in game.events]
        assert kinds[0] == "start" and "predict" in kinds and "explanation" in kinds and "grounding" in kinds
        assert all(e["data"]["passed"] for e in game.events if e["kind"] == "grounding")
        assert [e["seq"] for e in game.events] == list(range(1, len(game.events) + 1))  # the server's copy matches
    finally:
        game.close()


def test_illegal_actions_raise_value_error_and_change_nothing(pack_dir):
    game = SandboxGame(EXAMPLE, pack_dir, seed=1)
    try:
        before = (game.round, len(game.events))
        with pytest.raises(ValueError, match="not a cross on the table"):
            game.act({"type": "predict", "challenge": "nope", "answer": "1/4"})
        with pytest.raises(ValueError, match="unknown action type"):
            game.act({"type": "fly"})
        assert (game.round, len(game.events)) == before
    finally:
        game.close()


def test_settings_reach_the_engine(pack_dir):
    settings = {"schema_version": "0.1", "settings_id": "s", "name": "S", "rules": {"rounds": 2, "square_from": 2}, "cer": {"mode": "mandatory"}}
    game = SandboxGame(EXAMPLE, pack_dir, seed=1, settings=settings)
    try:  # round 1 is the probability stage's last round, so it asks for CER
        assert game.rules["rounds"] == 2 and game.view()["cer"]["mode"] == "mandatory" and game.view()["cer"]["ask"]
        move = game.student_moves()[0]
        with pytest.raises(ValueError, match="claim, evidence, and reasoning"):
            game.act(move)
        text = "a long enough sentence"
        game.act({**move, "reasoning": {"claim": text, "evidence": text, "reasoning": text}})
        game.act({"type": "pass"})
        assert game.over
    finally:
        game.close()


def test_generated_games_only_play_the_scripted_rival(pack_dir):
    game = SandboxGame(EXAMPLE, pack_dir, seed=1)
    try:
        assert game.opponent.mode == "scripted"
        with pytest.raises(ValueError, match="scripted rival only"):
            game.opponent = type("Llm", (), {"mode": "llm"})()
    finally:
        game.close()


def test_the_engine_process_gets_no_secrets(tmp_path, pack_dir, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-secret")
    engine = broken(tmp_path, '            "candidates": list(CANDIDATES),\n', '            "candidates": list(CANDIDATES),\n            "key": __import__("os").environ.get("ANTHROPIC_API_KEY"),\n')
    game = SandboxGame(engine, pack_dir, seed=1)
    try:
        assert game.view()["state"]["key"] is None
    finally:
        game.close()


def test_print_does_not_break_the_protocol(tmp_path, pack_dir):
    engine = broken(tmp_path, "    def setup(self) -> None:\n", "    def setup(self) -> None:\n        print('hello from the engine')\n")
    game = SandboxGame(engine, pack_dir, seed=1)
    try:
        assert game.view()["round"] == 1
    finally:
        game.close()


def test_a_hang_is_stopped_by_the_time_limit(tmp_path, pack_dir):
    engine = broken(tmp_path, '        if action["type"] == "pass":\n', '        if action["type"] == "pass":\n            while True:\n                pass\n')
    game = SandboxGame(engine, pack_dir, seed=1, timeout=2)
    with pytest.raises(EngineTimeout, match="took longer than 2s"):
        game.act({"type": "pass"})
    with pytest.raises(EngineCrash, match="exited"):
        game.view()
    game.close()


def test_a_crash_is_reported_with_its_traceback(tmp_path, pack_dir):
    engine = broken(tmp_path, '        if action["type"] == "pass":\n', '        if action["type"] == "pass":\n            {}["boom"]\n')
    game = SandboxGame(engine, pack_dir, seed=1)
    try:
        with pytest.raises(EngineCrash, match="KeyError: 'boom'") as err:
            game.act({"type": "pass"})
        assert "engine.py" in str(err.value)
        assert game.view()["round"] == 1  # the worker survives an engine error
    finally:
        game.close()


def test_process_rejects_unknown_methods(tmp_path):
    process = SandboxProcess(EXAMPLE)
    try:
        with pytest.raises(EngineCrash, match="no game"):
            process.call("call", name="view")
    finally:
        process.close()


# --------------------------------------------------------------------------- gates catch broken engines


def test_gate_syntax_error(tmp_path):
    report = gates(broken(tmp_path, "class Game(BaseGame):", "class Game(BaseGame)"))
    assert not report.passed and "could not be loaded" in report.issues[0] and "SyntaxError" in report.issues[0]


def test_gate_missing_validate_pack(tmp_path):
    report = gates(broken(tmp_path, "def validate_pack(pack: Any) -> list[str]:", "def check_pack(pack: Any) -> list[str]:"))
    assert report.issues == ["engine.py must define validate_pack(pack) -> list[str]"]


def test_gate_missing_hook(tmp_path):
    report = gates(broken(tmp_path, "    def student_moves(self) -> list[dict[str, Any]]:", "    def moves(self) -> list[dict[str, Any]]:"))
    assert "Game must implement student_moves()" in report.issues


def test_gate_bad_example_pack():
    bad = json.loads(json.dumps(PACK))
    bad["challenges"][0]["passages"] = ["fs-made-up"]
    bad["challenges"][1]["gene"] = "nope"
    report = run_gates(EXAMPLE, bad, CONCEPTS, EXTRACT)
    joined = "\n".join(report.issues)
    assert "example pack" in joined and "fs-made-up" in joined


def test_gate_engine_validate_pack_runs():
    bad = json.loads(json.dumps(PACK))
    bad["challenges"][1]["gene"] = "nope"
    issues = check_pack(EXAMPLE, bad, CONCEPTS, EXTRACT)
    assert any("unknown gene 'nope'" in i for i in issues)


def test_gate_out_of_scope_pack():
    bad = json.loads(json.dumps(PACK))
    bad["species"]["description"] = "Bred for dihybrid crosses."
    assert any("out of scope" in i for i in check_pack(EXAMPLE, bad, CONCEPTS, EXTRACT))


def test_gate_crash_mid_game(tmp_path):
    engine = broken(tmp_path, "        self.remaining.remove(cid)\n        self.points[\"student\"]", "        self.remaining.remove(cid)\n        1 / 0\n        self.points[\"student\"]")
    report = gates(engine)
    assert any("crashed" in i and "ZeroDivisionError" in i for i in report.issues)


def test_gate_game_that_never_ends(tmp_path):
    engine = broken(tmp_path, '    RULES = {"rounds": 6,', '    RULES = {"rounds": 10_000,')
    source = (engine / "engine.py").read_text(encoding="utf-8")
    (engine / "engine.py").write_text(source.replace('needed = Game.RULES["rounds"] * 2', "needed = 12"), encoding="utf-8")
    report = gates(engine, seeds=1, max_actions=30)
    assert report.issues == ["simulated game (seed 0): the game did not end within 30 student actions (RULES['rounds'] should end it)"]


def test_gate_refused_legal_move(tmp_path):
    engine = broken(tmp_path, '        return moves + [{"type": "pass"}]\n', '        return moves + [{"type": "pass"}, {"type": "dance"}]\n')
    report = gates(engine, seeds=2)
    assert any("from student_moves was refused" in i for i in report.issues)


def test_gate_accepting_unknown_actions(tmp_path):
    engine = broken(tmp_path, '            raise ValueError(f"unknown action type {action[\'type\']!r}; use predict, square or pass")', "            return None")
    report = gates(engine, seeds=1)
    assert any("unknown action type was accepted" in i for i in report.issues)


def test_gate_ungrounded_explanation(tmp_path):
    engine = broken(tmp_path, '                {"field": "phenotype_ratio", "value": facts["phenotype_ratio"]},', '                {"field": "phenotype_ratio", "value": [["made up", 9]]},')
    report = gates(engine, seeds=1)
    assert any("failed the grounding check" in i and "phenotype_ratio" in i for i in report.issues)


def test_gate_engine_that_never_explains(tmp_path):
    engine = broken(tmp_path, "        return ExplanationRequest(", "        return None and ExplanationRequest(")
    report = gates(engine, seeds=2)
    assert report.issues == ["the rival never explained a move: student actions with an answer must return an ExplanationRequest"]


# --------------------------------------------------------------------------- the Punnett square stage


def test_later_rounds_ask_for_a_punnett_square(pack_dir):
    settings = {"schema_version": "0.1", "settings_id": "s", "name": "S", "rules": {"square_from": 2}, "cer": {"mode": "off"}}
    game = SandboxGame(EXAMPLE, pack_dir, seed=1, settings=settings)
    try:
        first = game.view()
        assert first["state"]["stage"] == "predict" and {m["type"] for m in first["student_moves"]} == {"predict", "pass"}
        assert all("square" not in card for card in first["state"]["table"])
        game.act(first["student_moves"][0])

        view = game.view()
        state = view["state"]
        assert state["stage"] == "square" and {m["type"] for m in view["student_moves"]} == {"square", "pass"}
        card = state["table"][0]
        assert len(card["square"]["top"]) == len(card["square"]["side"]) == 2 and card["square"]["choices"]
        assert all("boxes" not in card["square"] for card in state["table"])  # the gametes, never the answer
        with pytest.raises(Exception, match="Punnett square"):
            game.act({"type": "predict", "challenge": card["id"], "answer": "1/4"})
        with pytest.raises(Exception, match="boxes must list 4 boxes"):
            game.act({"type": "square", "challenge": card["id"], "boxes": ["nope"] * 4})
        assert game.round == 2  # refused moves change nothing
    finally:
        game.close()


def test_a_square_is_right_only_if_every_box_matches_the_calculator(pack_dir):
    from games.examples.punnett_duel.engine import Game, cross_result

    challenge = next(c for c in PACK["challenges"] if c["parent1"] == "L/l" and c["parent2"] == "L/l")
    truth = Game.true_boxes(cross_result(PACK, challenge))
    assert truth == ["long tail", "long tail", "long tail", "short tail"]  # L/L, L/l, L/l, l/l
    settings = {"schema_version": "0.1", "settings_id": "s", "name": "S", "rules": {"square_from": 1}, "cer": {"mode": "off"}}
    for boxes, correct in ((truth, True), (["long tail"] * 4, False)):
        game = SandboxGame(EXAMPLE, pack_dir, seed=1, settings=settings)
        try:
            for _ in range(6):  # play until the cross is on the table
                if challenge["id"] in [c["id"] for c in game.view()["state"]["table"]]:
                    break
                game.act({"type": "pass"})
            game.act({"type": "square", "challenge": challenge["id"], "boxes": boxes})
            last = game.view()["state"]["history"][-1]
            assert last["correct"] is correct and last["square"] and last["boxes_right"] == (4 if correct else 3)
            assert all(e["data"]["passed"] for e in game.events if e["kind"] == "grounding")
        finally:
            game.close()


def test_cer_is_tiered_by_stage(pack_dir):
    """No CER on the early probability questions, one look back on the stage's last one, then on every square."""
    settings = {"schema_version": "0.1", "settings_id": "s", "name": "S", "cer": {"mode": "mandatory"}}
    game = SandboxGame(EXAMPLE, pack_dir, seed=1, settings=settings)
    try:
        asks = []
        for _ in range(5):
            view = game.view()
            asks.append((view["state"]["stage"], view["cer"]["ask"], bool(view["cer"]["prompt"])))
            move = next(m for m in view["student_moves"] if m["type"] != "pass")
            if view["cer"]["ask"]:
                with pytest.raises(Exception, match="claim, evidence, and reasoning"):
                    game.act(move)  # mandatory where it is asked
                move = {**move, "reasoning": {k: "x" * 20 for k in ("claim", "evidence", "reasoning")}}
            game.act(move)  # and not asked for where it isn't, even though the settings make CER mandatory
        assert asks == [("predict", False, True), ("predict", False, True), ("predict", True, True), ("square", True, True), ("square", True, True)]
        assert game.view()["scores"]["student"] >= 3  # the CER bonus on the three questions that asked
    finally:
        game.close()


def test_every_view_carries_the_sections_topic_colors(pack_dir):
    from core.topic_colors import topic_colors

    game = SandboxGame(EXAMPLE, pack_dir, seed=1)
    try:
        assert game.view()["topics"] == topic_colors(CONCEPTS["concepts"])
    finally:
        game.close()


def test_trying_an_action_leaves_the_game_unchanged(pack_dir):
    """try_action (the demo class seeder's look-ahead) plays a copy inside the engine's process."""
    game = SandboxGame(EXAMPLE, pack_dir, seed=1)
    try:
        before_events, before_view = list(game.events), game.view()
        move = before_view["student_moves"][0]
        added = game.try_action(move)
        assert added and any(e["actor"] == "student" for e in added)
        assert game.events == before_events and game.view() == before_view
        with pytest.raises(ValueError):
            game.try_action({"type": "__not_an_action__"})
        game.act(move)  # the real move still plays, and adds the same student event
        assert [e for e in game.events[len(before_events):] if e["actor"] == "student"][0]["data"] == next(e for e in added if e["actor"] == "student")["data"]
    finally:
        game.close()
