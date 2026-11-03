"""The generated calculator: adapters the adapter-writer agent wrote, as calculator operations.

A concept whose answers are a calculation no hand-written calculator offers is marked
`needs_adapter` in its concept map, with the results the book states as textbook checks. The
pipeline's adapters stage (core/pipeline/adapter_writer.py) has Claude write the adapter, and
keeps it only if it reproduces every one of those checks (core/validation/registry.py). The
adapters live in git, in packs/adapters/<book>/ (core/runtime), and each runs in its own
isolated process.

Every registered adapter is an operation here, so validation, the pipeline and engines use them
through core.calculators like any other. Running one a person hasn't approved yet is refused,
except inside `allow_unapproved()` (validation, the pipeline, and instructor previews of
drafts) or in a sandbox worker started that way. So students never get an unapproved one.

Results are cached by adapter code and inputs: simulated games ask the same question often.
"""

from __future__ import annotations

import json
import os
import re
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any, Iterator

from core.adapters import AdapterError
from core.runtime import REGISTRY, code_hash, load_registry, run_file

from . import REGISTRY as CALCULATORS
from . import CalculatorError, Operation, register

ROOT = Path(__file__).resolve().parents[2]
BOOK = "bio2e"
CACHE_SIZE = 4096
_allow: ContextVar[bool] = ContextVar("allow_unapproved_adapters", default=False)
_allow_process = False  # set once in a sandbox worker started for a draft (core/sandbox/worker.py)


def adapters_dir() -> Path:
    """packs/adapters/bio2e, or OPENSTAX_ADAPTERS_DIR (tests point it at a copy)."""
    return Path(os.environ.get("OPENSTAX_ADAPTERS_DIR") or ROOT / "packs/adapters" / BOOK)


@contextmanager
def allow_unapproved() -> Iterator[None]:
    """Run unapproved adapters inside this block: for validation, the pipeline and previews, never for students."""
    token = _allow.set(True)
    try:
        yield
    finally:
        _allow.reset(token)


def allow_unapproved_in_this_process() -> None:
    """For a sandbox worker started inside allow_unapproved()."""
    global _allow_process
    _allow_process = True


def unapproved_allowed() -> bool:
    return _allow_process or _allow.get()


class Generated:
    name = "generated"
    description = (
        "Adapters Claude wrote for this book (packs/adapters/bio2e/), each kept only because it reproduces every "
        "result the textbook states for the concepts it serves. Inputs and outputs are the adapter's own."
    )

    def __init__(self, directory: Path | None = None) -> None:
        self._directory = directory
        self._stamp: tuple[str, int, int] | None = None
        self._entries: dict[str, dict[str, Any]] = {}
        self._cache: dict[tuple[str, str, str], dict[str, Any]] = {}

    @property
    def directory(self) -> Path:
        return self._directory or adapters_dir()

    def entries(self) -> dict[str, dict[str, Any]]:
        """Every registered adapter, approved or not, reloaded when registry.json changes."""
        path = self.directory / REGISTRY
        stat = path.stat() if path.is_file() else None
        stamp = (str(path), stat.st_mtime_ns, stat.st_size) if stat else None
        if stamp != self._stamp:
            self._stamp = stamp
            try:
                self._entries = {e["name"]: e for e in load_registry(self.directory).get("adapters", [])} if stamp else {}
            except (AdapterError, ValueError, KeyError):
                self._entries = {}
        return self._entries

    @property
    def operations(self) -> dict[str, Operation]:
        taken = {op for c in CALCULATORS.values() if c is not self for op in c.operations}
        return {
            name: Operation(name, self.name, label(name), e["description"], signal(name))
            for name, e in self.entries().items()
            if name not in taken  # a hand-written calculator's operation wins; the gate rejects the clash
        }

    def approved(self, operation: str) -> bool:
        return bool(self.entries().get(operation, {}).get("approved"))

    def run(self, operation: str, inputs: dict[str, Any]) -> dict[str, Any]:
        entry = self.entries().get(operation)
        if entry is None:
            raise CalculatorError(f"unknown generated adapter {operation!r}")
        if not entry.get("approved") and not unapproved_allowed():
            raise CalculatorError(
                f"adapter {operation!r} is not approved yet: a person approves it in packs/adapters/{BOOK}/{REGISTRY}"
            )
        path = self.directory / entry["file"]
        try:
            key = (operation, code_hash(path.read_bytes()), json.dumps(inputs, sort_keys=True, default=str))
        except OSError:
            raise CalculatorError(f"adapter {operation!r}: {entry['file']} is missing") from None
        if key not in self._cache:
            try:
                result = run_file(path, inputs)
            except AdapterError as e:
                raise CalculatorError(f"adapter {operation!r} failed: {e}") from None
            if len(self._cache) >= CACHE_SIZE:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = result
        return json.loads(json.dumps(self._cache[key]))  # a copy: callers may change what they get

    def concept_issues(self, operation: str, concept: dict[str, Any]) -> Iterator[tuple[str, str]]:
        entry = self.entries()[operation]
        templates = concept.get("problem_templates") or []  # optional: they only guide pack builders
        if "example_gene" in concept:
            yield "example_gene", "only the genetics calculator uses example_gene; a generated adapter's inputs go in its checks"
        for j, template in enumerate(templates):
            if template["ask"] not in entry["asks"]:
                yield f"problem_templates[{j}].ask", f"adapter {operation!r} answers {entry['asks']}, not {template['ask']!r}"
            unknown = set(re.findall(r"\{(\w+)\}", template["prompt"])) - set(entry.get("inputs", []))
            if unknown:
                yield f"problem_templates[{j}].prompt", f"placeholders {sorted(unknown)} are not inputs of adapter {operation!r} ({entry.get('inputs', [])})"

    def describe(self) -> list[dict[str, Any]]:
        return [
            {
                "name": name,
                "label": op.label,
                "description": op.description,
                "asks": self.entries()[name]["asks"],
                "inputs": self.entries()[name].get("inputs", []),
                **({"sample_field": self.entries()[name]["sample_field"]} if "sample_field" in self.entries()[name] else {}),
                "approved": self.approved(name),
            }
            for name, op in self.operations.items()
        ]


def label(name: str) -> str:
    return name.replace("_", " ")


def signal(name: str) -> str:
    """Phrases that show a section teaches what the adapter computes: its name's words in order."""
    return r"\b" + r"[\s-]+".join(re.escape(w) for w in name.split("_")) + r"\w*"


GENERATED = register(Generated())

__all__ = ["GENERATED", "Generated", "adapters_dir", "allow_unapproved", "allow_unapproved_in_this_process", "unapproved_allowed"]
