"""What a student was asked when they answered: the question shown, and for a wrong answer, the right one.

The instructor dashboard shows each common wrong answer beside its question and the right answer.
An engine can log both itself, as `prompt` and `expected` in its answer event (Founders does, and
generated engines are asked to). Engines already in the library don't, and their versions never
change, so the server records them for any engine that lists its legal moves (`student_moves`):

- before the action, it plays it on a copy of the game (`try_move`) to see whether it is a graded
  answer, and whether it is right;
- the prompt is the `prompt` text in the view the student was looking at, preferring the object
  whose `id` the answer names (a question), else the first prompt in the view;
- for a wrong answer, it tries the other legal moves of the same type on copies, at most MAX_TRIES,
  and takes the answer of the first that the game marks right. The game decides what is right, as it
  does for the student; no LLM is involved.

After the action, the server logs a `system/asked` event naming the answer's `seq`, with the
prompt and the right answer (`expected`), whichever were found. core/analytics/attempts.py ties it
back to the answer. Nothing is recorded for an engine without `student_moves` (Founders logs its own).
"""

from __future__ import annotations

import copy
from typing import Any

from core.sandbox.process import SandboxGame

from .attempts import given_answer, graded_correct

MAX_TRIES = 12


def try_move(game: Any, move: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The events `move` would add, or None if the game refuses it. The game itself is unchanged."""
    try:
        if isinstance(game, SandboxGame):
            return game.try_action(move)
        memo = {id(game.pack): game.pack} if hasattr(game, "pack") else {}  # packs never change: share, don't copy
        trial = copy.deepcopy(game, memo)
        before = len(trial.events)
        trial.act(move)
        return trial.events[before:]
    except ValueError:
        return None


def graded(events: list[dict[str, Any]] | None) -> dict[str, Any] | None:
    """The graded student answer among these events, if any."""
    return next((e for e in events or [] if e.get("actor") == "student" and graded_correct(e.get("data") or {}) is not None), None)


def before_answer(game: Any, view: dict[str, Any], action: dict[str, Any]) -> dict[str, Any] | None:
    """{prompt, expected} for an action about to be played, when it is a graded answer the engine doesn't
    describe itself; None otherwise. Call it before the action is applied."""
    moves = view.get("student_moves") if isinstance(view, dict) else None
    if not isinstance(moves, list):
        return None
    answer = graded(try_move(game, action))
    if answer is None:
        return None
    data = answer["data"]
    asked: dict[str, Any] = {}
    prompt = data.get("prompt") if isinstance(data.get("prompt"), str) else prompt_in(view, data)
    if prompt and "prompt" not in data:
        asked["prompt"] = prompt
    if graded_correct(data) is False and "expected" not in data:
        expected = right_answer(game, moves, action)
        if expected:
            asked["expected"] = expected
    return asked or None


def prompt_in(view: dict[str, Any], data: dict[str, Any]) -> str | None:
    """The question text on screen. The object the answer names (by `id`) gives its `prompt`, or, for a
    fill-in-the-blank, its sentence with the blank (`before` ___ `after`). With no such object, the
    view's prompt when it has exactly one; never a guess between several."""
    names = {v for v in data.values() if isinstance(v, str)}
    named: list[dict[str, Any]] = []
    prompts: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("id") in names:
                named.append(node)
            if isinstance(node.get("prompt"), str) and node["prompt"].strip():
                prompts.append(node["prompt"].strip())
            for key, value in node.items():
                if key != "student_moves":
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(view)
    for node in named:
        if isinstance(node.get("prompt"), str) and node["prompt"].strip():
            return node["prompt"].strip()
        if isinstance(node.get("before"), str) or isinstance(node.get("after"), str):
            return f"{node.get('before') or ''}___{node.get('after') or ''}".strip()
    if named:
        return None
    unique = list(dict.fromkeys(prompts))
    return unique[0] if len(unique) == 1 else None


def right_answer(game: Any, moves: list[Any], action: dict[str, Any]) -> str | None:
    """The answer of a legal move of the same type (about the same question) that the game marks right."""
    same = [
        m
        for m in moves
        if isinstance(m, dict) and m != action and m.get("type") == action.get("type")
        and all(m.get(k) == action.get(k) for k in ("question", "space", "challenge", "puzzle") if k in action)
    ]
    for move in same[:MAX_TRIES]:
        answer = graded(try_move(game, move))
        if answer is not None and graded_correct(answer["data"]) is True:
            return given_answer(answer["data"])
    return None


def asked_event(events: list[dict[str, Any]], asked: dict[str, Any] | None) -> dict[str, Any] | None:
    """The `system/asked` data for the answer among these new events, or None."""
    answer = graded(events)
    if not asked or answer is None:
        return None
    return {"answer": answer["seq"], **asked}
