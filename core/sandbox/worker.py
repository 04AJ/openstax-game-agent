"""Runs one generated engine in its own process. Started by core.sandbox.process; not imported.

    python -I -B worker.py <repo root> <engine dir> [<adapters dir> approved|unapproved]

The last two arguments say where the generated adapters are (core/calculators/generated.py) and
whether this game may run ones a person hasn't approved yet (gates and instructor previews only).

Protocol: one JSON object per line on stdin, one reply per line on stdout.

    request  {"id": n, "method": "...", "params": {...}}
    reply    {"id": n, "ok": true, "result": ..., "state": {...}}
             {"id": n, "ok": false, "error": {"type": "illegal" | "crash", "message": "..."}}

A ValueError from the engine is "illegal" (the game refused the action and is unchanged);
any other exception is "crash". `state` carries the game's id, seed, round, over, rules, and
the events added since the last reply, so the server keeps its own copy of the event log.
Anything the engine prints goes to stderr, never into the protocol.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
import traceback
from fractions import Fraction
from pathlib import Path

REPO, ENGINE_DIR = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(REPO))
if len(sys.argv) > 4:
    import os

    os.environ["OPENSTAX_ADAPTERS_DIR"] = sys.argv[3]
    if sys.argv[4] == "unapproved":
        from core.calculators.generated import allow_unapproved_in_this_process

        allow_unapproved_in_this_process()
PROTOCOL = sys.stdout
sys.stdout = sys.stderr  # print() in engine code must not corrupt the protocol

from core.engine_base import BaseGame  # noqa: E402
from core.engine_pack import load_engine_pack  # noqa: E402
from core.game_interface import GameProtocol, missing_members  # noqa: E402
from games.scripted import GenericScriptedOpponent  # noqa: E402

REQUIRED_HOOKS = ("setup", "student_moves", "apply_student", "opponent_moves", "apply_opponent_move", "scores", "view_state")
GAME_METHODS = {
    "act", "view", "student_moves", "opponent_moves", "apply_opponent_move", "trade_moves", "choose_trade", "learner_profile", "log_event",
}

module = None
game = None
sent = 0


def load():
    global module
    if module is None:
        spec = importlib.util.spec_from_file_location("generated_engine", ENGINE_DIR / "engine.py")
        loaded = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = loaded  # dataclasses and typing look modules up here
        spec.loader.exec_module(loaded)
        module = loaded
    return module


def probe():
    """What the engine module provides: its Game class, hooks it overrides, RULES, validate_pack."""
    m = load()
    problems = []
    cls = getattr(m, "Game", None)
    if not (isinstance(cls, type) and issubclass(cls, BaseGame)):
        problems.append("engine.py must define `Game`, a subclass of core.engine_base.BaseGame")
    else:
        overridden = [h for h in REQUIRED_HOOKS if getattr(cls, h) is getattr(BaseGame, h)]
        for hook in overridden:
            if hook in ("student_moves", "apply_student", "setup", "scores", "view_state"):
                problems.append(f"Game must implement {hook}()")
        if not isinstance(getattr(cls, "RULES", None), dict) or "rounds" not in cls.RULES:
            problems.append('Game.RULES must be a dict that includes "rounds"')
    if not callable(getattr(m, "validate_pack", None)):
        problems.append("engine.py must define validate_pack(pack) -> list[str]")
    rules = getattr(cls, "RULES", {}) if isinstance(cls, type) else {}
    return {"problems": problems, "rules": rules}


def check_settings(settings):
    from core.engine_base import engine_rules

    return engine_rules(load().Game.RULES, settings)


def validate_pack(pack_dir):
    issues = load().validate_pack(load_engine_pack(pack_dir))
    if not isinstance(issues, list) or not all(isinstance(i, str) for i in issues):
        raise TypeError("validate_pack must return a list of strings")
    return issues


def new_game(pack_dir, seed=None, settings=None, score_field="score"):
    global game, sent
    game, sent = load().Game(load_engine_pack(pack_dir), seed=seed, opponent=GenericScriptedOpponent(score_field), settings=settings), 0
    return {"missing": missing_members(game, GameProtocol)}


def call(name, args=None):
    if game is None:
        raise RuntimeError("no game: call new_game first")
    if name not in GAME_METHODS:
        raise RuntimeError(f"unknown game method {name!r}")
    return getattr(game, name)(*(args or []))


def try_action(action):
    """The events a student action would add, played on a copy: the game itself is unchanged.
    (The demo class seeder uses it to tell right answers from wrong ones before it picks one.)"""
    if game is None:
        raise RuntimeError("no game: call new_game first")
    trial = copy.deepcopy(game)
    before = len(trial.events)
    trial.act(action)
    return trial.events[before:]


HANDLERS = {
    "probe": probe, "check_settings": check_settings, "validate_pack": validate_pack, "new_game": new_game, "call": call, "try_action": try_action,
}


def state():
    global sent
    if game is None:
        return None
    new = game.events[sent:]
    sent = len(game.events)
    return {"id": game.id, "seed": game.seed, "round": game.round, "over": game.over, "rules": game.rules, "events": new}


def encode(value):
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    raise TypeError(f"{type(value).__name__} is not JSON-serializable")


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        reply = {"id": request.get("id")}
        try:
            result = HANDLERS[request["method"]](**request.get("params", {}))
            reply.update(ok=True, result=result, state=state())
            text = json.dumps(reply, default=encode)
        except ValueError as err:
            text = json.dumps({**reply, "ok": False, "error": {"type": "illegal", "message": str(err)}}, default=encode)
        except Exception as err:  # noqa: BLE001 - every engine failure is reported, never fatal to the worker
            tail = "".join(traceback.format_exception(err)[-6:])
            text = json.dumps({**reply, "ok": False, "error": {"type": "crash", "message": f"{type(err).__name__}: {err}", "traceback": tail}})
        PROTOCOL.write(text + "\n")
        PROTOCOL.flush()


if __name__ == "__main__":
    main()
