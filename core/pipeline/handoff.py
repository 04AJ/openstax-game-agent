"""Claude Code in place of the API: each agent's document is handed over as files.

`HandoffLLM` has StructuredLLM's `generate`, but instead of calling Claude it works in a job
folder, one set of files per agent (`task`: concepts, adapter-<name>, design, scout,
design-scouted, engine, pack, fit, research, instructions):

    <task>.task.md            the agent's system prompt and prompt, written while no answer is waiting
    <task>.schema.json        the JSON Schema the document follows
    <task>.response.json      the document, written by Claude Code (skills/game-pipeline)
    <task>.feedback.md        the problems with the last response, to fix in the next one
    <task>.attempts.json      every failed attempt and its problems
    <task>.searched.json      research and scout: every URL Claude Code's web searches returned
    <task>.response-<n>.json  the failed responses, kept for reference
    <task>.passed.json        the hash of the response that passed, whether a person edited it, and
                              whether its agent is revising it
    <task>.revision.md        a reviewer's changes to a response that passed (request_revision)

`generate` runs the agent's own `check` on the response, so every check, and every field the
pipeline fills in, is the same as on the API. A string value too long to write inside JSON
(engine.py, ui/Game.tsx) may be given as {"$file": "<path in the job folder>"}.

A missing response raises AwaitingDocument. A failing one is recorded and moved aside, then
raises DocumentRejected; once max_retries + 1 attempts have failed, GenerationError. Each call
is one attempt, so a CLI process can stop and Claude Code can answer in between
(server/pipeline_cli.py).

A person's edits survive. Once a response passes, its hash (of the document with every $file
inlined) is recorded. If the response changes after that, a person edited it: it is checked
again and kept. If it passes, it is marked as edited, so nothing asks its agent to rewrite it;
if it fails, EditRejected names the problems for the person, and the file is left as they
wrote it (it is not moved aside, and it costs no attempt).

A reviewer can send a response that passed back to its agent (`request_revision`, for the screen
review): until the response changes, the task waits for its agent again; the changed response is
the agent's next attempt, checked as usual, and once it passes the revision is done.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

from .llm import Attempt, Generated, GenerationError, _feedback

MODEL = "claude-code"


class AwaitingDocument(GenerationError):
    """No response for this task yet: Claude Code has to write it."""

    def __init__(self, task: str, attempts: list[Attempt]):
        self.task = task
        super().__init__(f"waiting for Claude Code to write {task}.response.json", attempts)


class EditRejected(GenerationError):
    """A response that had passed was edited (by a person) and now fails its checks. The problems
    go to that person, not to the agent; the file stays as they wrote it."""

    def __init__(self, task: str, issues: list[str]):
        self.task = task
        super().__init__(f"the edited {task}.response.json fails its checks", [Attempt(0, issues, "edited", {})])


class DocumentRejected(GenerationError):
    """The response failed its checks; the problems are in <task>.feedback.md."""

    def __init__(self, task: str, attempts: list[Attempt]):
        self.task = task
        super().__init__(f"{task}.response.json failed its checks", attempts)


class HandoffLLM:
    model = MODEL

    def __init__(self, folder: str | Path):
        self.folder = Path(folder)

    def generate(
        self,
        *,
        system: str | list[dict[str, Any]],
        prompt: str,
        schema: dict[str, Any],
        check: Callable[[dict[str, Any]], list[str]],
        max_retries: int = 2,
        on_attempt: Callable[[Attempt], None] | None = None,
        tools: list[dict[str, Any]] | None = None,
        structured: bool = True,
        on_response: Callable[[Any], None] | None = None,
        task: str | None = None,
    ) -> Generated:
        if not task:
            raise ValueError("HandoffLLM.generate needs the agent's task name")
        self.folder.mkdir(parents=True, exist_ok=True)
        limit = max_retries + 1
        attempts = self.attempts(task)
        response = self.path(task, "response.json")
        if not response.is_file():
            if len(attempts) >= limit:
                raise GenerationError(f"no valid document after {len(attempts)} attempts", attempts)
            self._write_task(task, system, prompt, schema, searching=bool(tools))
            raise AwaitingDocument(task, attempts)

        data, issues = self._load(response)
        digest = _digest(data) if data is not None and not issues else None
        passed = self.passed(task)
        revising = bool(passed and passed.get("revising"))
        if revising and digest == passed["sha256"]:
            # A reviewer asked for changes (<task>.revision.md) and the response hasn't changed yet.
            self._write_task(task, system, prompt, schema, searching=bool(tools))
            raise AwaitingDocument(task, attempts)
        # Changed since it passed: a person's edit (unless its agent is revising it). Once edited, it
        # stays theirs (even if an earlier document changes and it no longer passes, it is never
        # moved aside or sent to the agent).
        edited = not revising and passed is not None and (digest != passed["sha256"] or bool(passed.get("edited")))
        if data is not None and not issues:
            if on_response:
                on_response(self._search_results(task))  # research: what the searches returned, before check
            issues = check(data)
        if edited:
            if issues:
                self.path(task, "feedback.md").write_text(
                    f"A person edited {task}.response.json after it passed, and the edit fails its checks. "
                    "These problems are for that person to fix; its agent must not rewrite the file.\n\n" + _feedback(issues) + "\n",
                    encoding="utf-8", newline="\n",
                )
                raise EditRejected(task, issues)
            self.path(task, "feedback.md").unlink(missing_ok=True)
            _write_json(self.path(task, "passed.json"), {"sha256": digest, "edited": True})
            return Generated(data, [*attempts, Attempt(len(attempts) + 1, [], "edited", {})], structured=False)
        attempt = Attempt(len(attempts) + 1, issues, "end_turn", {})
        if on_attempt:
            on_attempt(attempt)
        if not issues:
            self.path(task, "feedback.md").unlink(missing_ok=True)
            self.path(task, "revision.md").unlink(missing_ok=True)  # a revision that passes is done
            _write_json(self.path(task, "passed.json"), {"sha256": digest, "edited": bool(passed and passed.get("edited"))})
            return Generated(data, [*attempts, attempt], structured=False)

        attempts.append(attempt)
        _write_json(self.path(task, "attempts.json"), [asdict(a) for a in attempts])
        response.replace(self.path(task, f"response-{attempt.number}.json"))
        left = limit - len(attempts)
        note = f"\n\n{left} attempt(s) left." if left else "\n\nNo attempts left: the run fails."
        self.path(task, "feedback.md").write_text(_feedback(issues) + note + "\n", encoding="utf-8", newline="\n")
        self._write_task(task, system, prompt, schema, searching=bool(tools))  # now pointing at the feedback
        if not left:
            raise GenerationError(f"no valid document after {len(attempts)} attempts", attempts)
        raise DocumentRejected(task, attempts)

    # ----------------------------------------------------------------------- files

    def path(self, task: str, suffix: str) -> Path:
        return self.folder / f"{task}.{suffix}"

    def passed(self, task: str) -> dict[str, Any] | None:
        """The record of the response that passed ({"sha256", "edited"}), or None if none has."""
        file = self.path(task, "passed.json")
        return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else None

    def request_revision(self, task: str, notes: str) -> None:
        """Send a response that passed back to its agent with a reviewer's notes (the screen review).
        The agent changes it, and `generate` checks the new response as the agent's attempt, not as
        a person's edit. Raises ValueError if it hasn't passed, or a person edited it."""
        passed = self.passed(task)
        if passed is None:
            raise ValueError(f"{task} hasn't passed yet, so there is nothing to revise")
        if passed.get("edited"):
            raise ValueError(f"a person edited {task}.response.json; changes to it are theirs to make")
        self.path(task, "revision.md").write_text(
            f"# Revision requested: {task}\n\nA reviewer looked at the response that passed and asked for these changes. "
            "Make every one of them and keep everything else as it is, then check it again.\n\n" + notes.strip() + "\n",
            encoding="utf-8", newline="\n",
        )
        _write_json(self.path(task, "passed.json"), {**passed, "revising": True})

    def edited(self) -> list[str]:
        """Tasks whose passing response a person edited."""
        return sorted(p.name[: -len(".passed.json")] for p in self.folder.glob("*.passed.json") if json.loads(p.read_text(encoding="utf-8")).get("edited"))

    def attempts(self, task: str) -> list[Attempt]:
        """The failed attempts recorded for a task."""
        file = self.path(task, "attempts.json")
        return [Attempt(**a) for a in json.loads(file.read_text(encoding="utf-8"))] if file.is_file() else []

    def _write_task(self, task: str, system: str | list[dict[str, Any]], prompt: str, schema: dict[str, Any], searching: bool) -> None:
        instructions = system if isinstance(system, str) else "\n\n".join(b["text"] for b in system)
        lines = [
            f"# Task: {task}",
            "",
            f"Write one JSON document to `{task}.response.json` in this folder. It must follow "
            f"`{task}.schema.json`. The automatic checks described below run on it.",
            "",
            'A long string value (a source file) may be written to its own file in this folder and given as '
            '`{"$file": "<file name>"}` instead.',
        ]
        if self.path(task, "revision.md").is_file():
            lines += [
                "",
                f"Your response passed, and a reviewer asked for changes: make every change in `{task}.revision.md`, keeping "
                f"everything else as it is. Start from the files you wrote; `{task}.response.json` is the last response "
                f"(or the newest `{task}.response-<n>.json`, if a revision failed its checks). Then write the complete document again.",
            ]
        if self.path(task, "feedback.md").is_file():
            lines += ["", f"Your last response failed its checks: fix every problem in `{task}.feedback.md`, then write the complete document again."]
        if searching:
            lines += [
                "",
                f"Search the web for this task. Record every URL your searches returned in `{task}.searched.json`, "
                "as a JSON list of URLs. Cite only those URLs.",
            ]
        lines += ["", "## Instructions", "", instructions, "", "## Request", "", prompt, ""]
        self.path(task, "task.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
        _write_json(self.path(task, "schema.json"), schema)

    def _load(self, response: Path) -> tuple[dict[str, Any] | None, list[str]]:
        try:
            data = json.loads(response.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as e:
            return None, [f"{response.name} is not valid JSON: {e}"]
        if not isinstance(data, dict):
            return None, [f"{response.name} must hold a JSON object"]
        problems: list[str] = []
        return self._inline(data, problems), problems

    def _inline(self, value: Any, problems: list[str]) -> Any:
        """Replace every {"$file": name} with that file's text."""
        if isinstance(value, dict):
            if set(value) == {"$file"} and isinstance(value["$file"], str):
                file = (self.folder / value["$file"]).resolve()
                if not file.is_relative_to(self.folder.resolve()) or not file.is_file():
                    problems.append(f'{{"$file": "{value["$file"]}"}}: no such file in the job folder')
                    return ""
                return file.read_text(encoding="utf-8")
            return {k: self._inline(v, problems) for k, v in value.items()}
        if isinstance(value, list):
            return [self._inline(v, problems) for v in value]
        return value

    def _search_results(self, task: str) -> Any:
        """What Claude Code's searches returned, shaped like an API response's search result blocks."""
        file = self.path(task, "searched.json")
        urls = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else []
        results = [{"type": "web_search_result", "url": u["url"] if isinstance(u, dict) else u} for u in urls]
        return SimpleNamespace(content=[{"type": "web_search_tool_result", "content": results}], stop_reason="end_turn")


def _digest(data: Any) -> str:
    """A response's identity: its document with every $file inlined, so an edit to engine.py counts too."""
    import hashlib

    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
