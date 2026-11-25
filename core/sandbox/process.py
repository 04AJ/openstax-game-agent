"""Talk to a generated engine running in its own process (core/sandbox/worker.py).

The engine runs in a separate Python process with a minimal environment (no Anthropic
credentials or other secrets), a temporary working directory, and a time limit on every
call; a call that runs too long kills the process. This contains crashes, hangs, and stray
output from generated code. It is not a security boundary against deliberately hostile
code: the process runs as the same user. Instructors review and approve every engine.
"""

from __future__ import annotations

import atexit
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import weakref
from collections import deque
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
WORKER = Path(__file__).with_name("worker.py")
DEFAULT_TIMEOUT = 10.0
KEEP_ENV = ("SYSTEMROOT", "SystemRoot", "WINDIR", "PATH", "TEMP", "TMP", "HOME", "USERPROFILE", "LANG")


_LIVE: "weakref.WeakSet[SandboxProcess]" = weakref.WeakSet()


@atexit.register
def _stop_all() -> None:
    """Engine processes never outlive the server (games stay in memory until it exits)."""
    for process in list(_LIVE):
        process.close()


class EngineCrash(RuntimeError):
    """The engine raised an unexpected error, exited, or broke the protocol."""


class EngineTimeout(EngineCrash):
    """A call took longer than the time limit; the engine process was stopped."""


class SandboxProcess:
    def __init__(self, engine_dir: str | Path, timeout: float = DEFAULT_TIMEOUT):
        self.engine_dir = Path(engine_dir).resolve()  # the worker runs in a temporary directory
        self.timeout = timeout
        self._tmp = tempfile.TemporaryDirectory(prefix="engine-", ignore_cleanup_errors=True)
        _LIVE.add(self)
        env = {k: os.environ[k] for k in KEEP_ENV if k in os.environ}
        env.update(PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        from core.calculators.generated import adapters_dir, unapproved_allowed

        # The generated adapters the engine may compute with, and whether this game may run ones a
        # person hasn't approved (only inside calculators.allow_unapproved(): gates and previews).
        adapters = [str(adapters_dir().resolve()), "unapproved" if unapproved_allowed() else "approved"]
        self.proc = subprocess.Popen(
            [sys.executable, "-I", "-B", str(WORKER), str(ROOT), str(self.engine_dir), *adapters],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=self._tmp.name,
            env=env,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self._replies: queue.Queue[str | None] = queue.Queue()
        self._stderr: deque[str] = deque(maxlen=40)
        self._next = 0
        self._lock = threading.Lock()
        threading.Thread(target=self._read, args=(self.proc.stdout, self._replies.put, True), daemon=True).start()
        threading.Thread(target=self._read, args=(self.proc.stderr, self._stderr.append, False), daemon=True).start()

    @staticmethod
    def _read(stream: Any, sink: Any, signal_eof: bool) -> None:
        try:
            for line in stream:
                sink(line)
        except (OSError, ValueError):  # the stream was closed under us
            pass
        if signal_eof:  # stdout closed: wake a caller waiting for a reply
            sink(None)

    def call(self, method: str, timeout: float | None = None, **params: Any) -> tuple[Any, dict[str, Any] | None]:
        """Run one protocol call. Returns (result, state). Raises ValueError for an illegal
        action, EngineTimeout if it runs too long, and EngineCrash for anything else."""
        with self._lock:
            if self.proc.poll() is not None:
                raise EngineCrash(f"the engine process has exited{self._tail()}")
            self._next += 1
            try:
                self.proc.stdin.write(json.dumps({"id": self._next, "method": method, "params": params}) + "\n")
                self.proc.stdin.flush()
            except OSError as err:
                raise EngineCrash(f"could not reach the engine process: {err}{self._tail()}") from None
            try:
                line = self._replies.get(timeout=timeout or self.timeout)
            except queue.Empty:
                self.close()
                raise EngineTimeout(f"{method} took longer than {timeout or self.timeout:.0f}s; the engine was stopped") from None
        if line is None:
            raise EngineCrash(f"the engine process exited during {method}{self._tail()}")
        try:
            reply = json.loads(line)
        except json.JSONDecodeError:
            raise EngineCrash(f"the engine broke the protocol: {line[:200]!r}") from None
        if reply.get("ok"):
            return reply.get("result"), reply.get("state")
        error = reply.get("error", {})
        if error.get("type") == "illegal":
            raise ValueError(error.get("message", "illegal action"))
        raise EngineCrash(error.get("message", "unknown error") + (f"\n{error['traceback']}" if error.get("traceback") else ""))

    def close(self) -> None:
        if self.proc.poll() is None:
            self.proc.kill()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            try:
                stream.close()
            except OSError:
                pass
        self._tmp.cleanup()

    def _tail(self) -> str:
        lines = "".join(self._stderr).strip()
        return f"\n{lines[-1500:]}" if lines else ""

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


class _ScriptedSeat:
    """What the server sees as a sandboxed game's opponent: the generic scripted opponent inside the worker."""

    mode = "scripted"

    def describe(self) -> dict[str, Any]:
        return {"mode": self.mode, "label": "Scripted rival"}


class SandboxGame:
    """A generated engine's game, in its own process, behind core.game_interface.GameProtocol."""

    def __init__(
        self,
        engine_dir: str | Path,
        pack_dir: str | Path,
        seed: int | None = None,
        settings: dict[str, Any] | None = None,
        score_field: str = "score",
        timeout: float = DEFAULT_TIMEOUT,
    ):
        self.process = SandboxProcess(engine_dir, timeout)
        self.events: list[dict[str, Any]] = []
        self._opponent = _ScriptedSeat()
        try:
            result = self._apply(*self.process.call("new_game", pack_dir=str(Path(pack_dir).resolve()), seed=seed, settings=settings, score_field=score_field))
        except Exception:
            self.process.close()
            raise
        self.missing: list[str] = result["missing"]

    def _apply(self, result: Any, state: dict[str, Any] | None) -> Any:
        if state:
            self.id, self.seed, self.round, self.over, self.rules = state["id"], state["seed"], state["round"], state["over"], state["rules"]
            self.events.extend(state["events"])
        return result

    def _call(self, method: str, *args: Any) -> Any:
        return self._apply(*self.process.call("call", name=method, args=list(args)))

    @property
    def opponent(self) -> Any:
        return self._opponent

    @opponent.setter
    def opponent(self, value: Any) -> None:
        if getattr(value, "mode", None) != "scripted":
            raise ValueError("generated engines play the scripted rival only")

    def act(self, action: dict[str, Any]) -> None:
        self._call("act", action)

    def try_action(self, action: dict[str, Any]) -> list[dict[str, Any]]:
        """The events `action` would add, played on a copy in the engine's process; this game is unchanged.
        Raises ValueError if the game would refuse the action."""
        result, _ = self.process.call("try_action", action=action)
        return result

    def view(self) -> dict[str, Any]:
        return self._call("view")

    def student_moves(self) -> list[dict[str, Any]]:
        return self._call("student_moves")

    def opponent_moves(self) -> list[dict[str, Any]]:
        return self._call("opponent_moves")

    def apply_opponent_move(self, move_id: str, source: str) -> None:
        self._call("apply_opponent_move", move_id, source)

    def trade_moves(self) -> list[dict[str, Any]]:
        return self._call("trade_moves")

    def choose_trade(self, move_id: str) -> None:
        self._call("choose_trade", move_id)

    def learner_profile(self) -> dict[str, Any]:
        return self._call("learner_profile")

    def log_event(self, actor: str, kind: str, data: dict[str, Any], source: str | None = None) -> int:
        return self._call("log_event", actor, kind, data, source)

    def log_explanation(self, request: Any, explanation: dict[str, Any], source: str, attempts: list[dict[str, Any]] | None = None) -> None:
        raise NotImplementedError("explanations are logged inside the engine process")

    def close(self) -> None:
        self.process.close()
