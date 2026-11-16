"""Claude calls for the pipeline: one JSON document per call, checked and retried.

`StructuredLLM.generate` asks for a JSON document that follows a JSON Schema, then runs the
caller's checks (schema plus core/validation). If anything fails, the problems go back to
the model as the next user turn and it tries again, up to `max_retries` times.

Structured outputs (`output_config.format`) are used when the schema can be expressed in
the subset the API accepts (see `api_schema`). Schemas it cannot express, like objects
used as maps, fall back to asking for a JSON object in the text. The full schema is always
checked locally, so both paths end in the same validation.

The client is injected (anthropic.Anthropic() in production, a fake in tests). Requests use
streaming, because pipeline documents are long, and server-side refusal fallbacks.

Callers may add server tools (web search, for game research). A response that stops with
`pause_turn` (the server's tool loop hit its limit) is sent back as is so the server resumes it.
"""

from __future__ import annotations

import copy
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "high"  # building content packs is intelligence-sensitive work
DEFAULT_MAX_TOKENS = 64000
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_CONTINUATIONS = 5  # pause_turn resumptions per attempt

# Schema keywords the structured-outputs API accepts. Everything else (length and number
# limits, array constraints, minProperties, if/then, titles, ...) is left out of the schema
# sent to the API and still enforced by the local check. allOf and oneOf are rewritten.
SUPPORTED = {"type", "properties", "required", "items", "enum", "const", "anyOf", "$ref", "$defs", "description", "additionalProperties", "format"}
FORMATS = {"date-time", "time", "date", "duration", "email", "hostname", "uri", "ipv4", "ipv6", "uuid"}


class GenerationError(RuntimeError):
    """The model did not produce a document that passed its checks."""

    def __init__(self, message: str, attempts: list[Attempt]):
        self.attempts = attempts
        last = attempts[-1].issues if attempts else []
        super().__init__(message + "".join(f"\n  {i}" for i in last[:20]))


@dataclass
class Attempt:
    number: int
    issues: list[str]
    stop_reason: str | None
    usage: dict[str, int] = field(default_factory=dict)


@dataclass
class Generated:
    data: dict[str, Any]
    attempts: list[Attempt]
    structured: bool  # True if output_config.format constrained the response

    @property
    def usage(self) -> dict[str, int]:
        total: dict[str, int] = {}
        for attempt in self.attempts:
            for key, value in attempt.usage.items():
                total[key] = total.get(key, 0) + value
        return total


def api_schema(schema: dict[str, Any]) -> dict[str, Any] | None:
    """The schema reduced to what structured outputs accept, or None if it cannot be expressed.

    Unsupported keywords are dropped, oneOf becomes anyOf, and every object gets
    additionalProperties: false. A "$ref" may not sit beside other constraints, so object
    schemas composed with allOf (an object that extends a $defs object) are flattened: the
    referenced properties and required keys are merged into the object. Free-form values ({}),
    free-form objects, and objects used as maps (additionalProperties with a schema, or
    patternProperties) cannot be expressed, so the whole schema returns None.
    """
    expressible = True

    def walk(node: Any) -> Any:
        nonlocal expressible
        if isinstance(node, list):
            return [walk(n) for n in node]
        if not isinstance(node, dict):
            return node
        out = {}
        for key, value in node.items():
            if key == "patternProperties" or (key == "additionalProperties" and value is not False):
                expressible = False
                continue
            if key in ("properties", "$defs"):
                out[key] = {name: walk(sub) for name, sub in value.items()}
            elif key in ("oneOf", "allOf"):
                out["anyOf" if key == "oneOf" else key] = walk(value)  # allOf is flattened below
            elif key in SUPPORTED and not (key == "format" and value not in FORMATS):
                out[key] = walk(value)
        if isinstance(out.get("type"), list):  # ["string", "null"] -> anyOf of single types
            types = out.pop("type")
            out["anyOf"] = [{"type": t} for t in types]
        if not set(out) & {"type", "$ref", "anyOf", "allOf", "enum", "const", "$defs"}:
            expressible = False  # {} accepts any value, which structured outputs cannot express
        if out.get("type") == "object" and "properties" not in out and "allOf" not in out and node.get("additionalProperties") is not False:
            expressible = False  # a free-form object would become "must be empty"
        if out.get("type") == "object" or "properties" in out:
            out["additionalProperties"] = False
        return out

    reduced = walk(copy.deepcopy(schema))
    defs = reduced.get("$defs", {})

    def flatten(node: Any) -> Any:
        if isinstance(node, list):
            return [flatten(n) for n in node]
        if not isinstance(node, dict):
            return node
        node = {k: flatten(v) for k, v in node.items()}
        if "allOf" in node and ("properties" in node or node.get("type") == "object"):
            for part in node.pop("allOf"):
                if "$ref" in part:
                    part = defs[part["$ref"].split("/")[-1]]
                node["properties"] = {**part.get("properties", {}), **node.get("properties", {})}
                node["required"] = list(dict.fromkeys([*part.get("required", []), *node.get("required", [])]))
        return node

    reduced = flatten(reduced)
    return reduced if expressible else None


class StructuredLLM:
    def __init__(self, client: Any, model: str = DEFAULT_MODEL, effort: str = DEFAULT_EFFORT, max_tokens: int = DEFAULT_MAX_TOKENS):
        self.client = client
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens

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
        """One JSON document that passes `check` (which returns problems; [] means it passed).

        `check` may also fill in fields the pipeline sets itself (it receives the parsed
        document and may modify it). Raises GenerationError after the last failed attempt,
        or at once on a refusal.

        `tools` are server tools to offer (e.g. web search). `structured=False` always asks for
        JSON in the text (search results come back with citations, which structured output
        does not allow). `on_response` sees every raw response, including paused ones, before
        `check` runs. `task` names the agent ("concepts", "pack", ...); the API ignores it, and
        core.pipeline.handoff uses it to name the files Claude Code reads and writes.
        """
        constrained = api_schema(schema) if structured else None
        system_blocks = _system_blocks(system, json_in_text=constrained is None)
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        attempts: list[Attempt] = []
        for number in range(1, max_retries + 2):
            response = self._request(system_blocks, messages, constrained, tools)
            usage = _usage(response)
            blocks = list(response.content)  # the whole assistant turn, across pause_turn resumptions
            for _ in range(MAX_CONTINUATIONS):
                if getattr(response, "stop_reason", None) != "pause_turn":
                    break
                if on_response:
                    on_response(response)
                response = self._request(system_blocks, [*messages, {"role": "assistant", "content": blocks}], constrained, tools)
                blocks += list(response.content)
                usage = _add(usage, _usage(response))
            if on_response:
                on_response(response)
            stop = getattr(response, "stop_reason", None)
            if stop == "refusal":
                attempts.append(Attempt(number, ["the model declined this request (refusal)"], stop, usage))
                raise GenerationError("the model declined to generate this document", attempts)
            data, issues = _parse(response)
            if stop == "max_tokens":
                issues = [f"the response hit the {self.max_tokens}-token limit and was cut off; keep text fields shorter"]
            elif stop == "pause_turn":
                issues = [f"the turn was still paused after {MAX_CONTINUATIONS} resumptions; search less and answer"]
            elif data is not None:
                issues = check(data)
            attempt = Attempt(number, issues, stop, usage)
            attempts.append(attempt)
            if on_attempt:
                on_attempt(attempt)
            if not issues and data is not None:
                return Generated(data, attempts, structured=constrained is not None)
            messages.append({"role": "assistant", "content": blocks})
            messages.append({"role": "user", "content": _feedback(issues)})
        raise GenerationError(f"no valid document after {len(attempts)} attempts", attempts)

    def _request(
        self, system: list[dict[str, Any]], messages: list[dict[str, Any]], schema: dict[str, Any] | None, tools: list[dict[str, Any]] | None = None
    ) -> Any:
        output_config: dict[str, Any] = {"effort": self.effort}
        if schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        extra = {"tools": tools} if tools else {}
        try:
            with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=messages,
                output_config=output_config,
                betas=[FALLBACK_BETA],
                fallbacks="default",
                **extra,
            ) as stream:
                return stream.get_final_message()
        except Exception as err:  # API errors (bad request, auth, rate limit, network) end the stage cleanly
            raise GenerationError(f"the Claude API request failed: {type(err).__name__}: {err}", []) from err


def pipeline_unavailable_reason() -> str | None:
    """Why the pipeline cannot call Claude on this machine, or None if it can."""
    if os.environ.get("FOUNDERS_PIPELINE", "1") == "0":
        return "The pipeline is turned off (FOUNDERS_PIPELINE=0)."
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return 'The anthropic package is not installed: pip install -e ".[llm]"'
    has_profile = (Path.home() / ".config/anthropic").is_dir()
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or has_profile):
        return "No Anthropic credentials: set ANTHROPIC_API_KEY (or run `ant auth login`) and restart the server."
    return None


def create_pipeline_llm() -> StructuredLLM:
    """A StructuredLLM on the real API (FOUNDERS_PIPELINE_MODEL, FOUNDERS_PIPELINE_EFFORT override the defaults)."""
    import anthropic

    client = anthropic.Anthropic(timeout=900.0, max_retries=2)  # documents are long; streaming keeps the connection alive
    return StructuredLLM(
        client,
        model=os.environ.get("FOUNDERS_PIPELINE_MODEL", DEFAULT_MODEL),
        effort=os.environ.get("FOUNDERS_PIPELINE_EFFORT", DEFAULT_EFFORT),
    )


def _system_blocks(system: str | list[dict[str, Any]], json_in_text: bool) -> list[dict[str, Any]]:
    blocks = [{"type": "text", "text": system}] if isinstance(system, str) else [dict(b) for b in system]
    if json_in_text:
        blocks.append({"type": "text", "text": "Reply with only the JSON document: no prose and no code fences."})
    blocks[-1]["cache_control"] = {"type": "ephemeral"}  # retries resend the same system prompt
    return blocks


def _parse(response: Any) -> tuple[dict[str, Any] | None, list[str]]:
    text = "".join(getattr(b, "text", "") for b in response.content if getattr(b, "type", None) == "text").strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return None, ["the response did not contain a JSON object"]
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        return None, [f"the response was not valid JSON: {e}"]
    if not isinstance(data, dict):
        return None, ["the response must be a JSON object"]
    return data, []


def _feedback(issues: list[str]) -> str:
    listed = "\n".join(f"- {i}" for i in issues[:60])
    more = f"\n- ...and {len(issues) - 60} more" if len(issues) > 60 else ""
    return (
        "That document failed validation. Fix every problem below and send the complete corrected "
        f"document again.\n\n{listed}{more}"
    )


def _usage(response: Any) -> dict[str, int]:
    usage = getattr(response, "usage", None)
    keys = ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
    out = {k: v for k in keys if isinstance(v := getattr(usage, k, None), int)}
    searches = getattr(getattr(usage, "server_tool_use", None), "web_search_requests", None)
    if isinstance(searches, int) and searches:
        out["web_search_requests"] = searches
    return out


def _add(a: dict[str, int], b: dict[str, int]) -> dict[str, int]:
    return {k: a.get(k, 0) + b.get(k, 0) for k in {*a, *b}}
