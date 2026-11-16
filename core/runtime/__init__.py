"""Generated adapters: load them from packs/adapters/<book>/, check their code, and run them sandboxed.

A book's adapters live in one directory, in git:

    packs/adapters/bio2e/
        registry.json            name, file, asks, inputs, which concepts use it, approval
        dihybrid_cross.py        def run(inputs: dict) -> dict
        concepts/                the concept maps whose textbook checks gate them

The adapter-writer agent writes them (core/pipeline/adapter_writer.py); core/validation
(registry.py) accepts one only if it reproduces every textbook check of the concepts it
serves. Each run happens in a separate isolated Python process with a timeout, and the code
is scanned first: only the maths modules in ALLOWED_IMPORTS (the standard library's, plus
numpy and scipy), and no file, network, or dynamic-code access. An adapter that simulates
(`random`, `numpy.random`) must seed itself so the same inputs always give the same result;
the gate runs each check twice to confirm. Results must be plain JSON, so convert numpy
values with `.item()` or `.tolist()`.

Unapproved adapters are hidden unless `include_unapproved` is set. Only a person approves
one, by setting `"approved": true` in registry.json; students never get an unapproved one.
"""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

from core.adapters import AdapterError, AdapterInfo

REGISTRY = "registry.json"
RUNNER = Path(__file__).with_name("_runner.py")
TIMEOUT_SECONDS = 10.0  # numpy and scipy take a second or two to import on a cold start
ALLOWED_IMPORTS = frozenset(
    {
        "__future__", "collections", "dataclasses", "fractions", "functools", "itertools", "math", "random",
        "re", "statistics", "typing",
        "numpy", "scipy",  # for statistics and simulation
    }
)
BANNED_NAMES = frozenset(
    {
        "__import__", "breakpoint", "compile", "delattr", "eval", "exec", "exit", "getattr", "globals",
        "help", "input", "locals", "memoryview", "open", "quit", "setattr", "vars",
    }
)


def scan_source(source: str) -> list[str]:
    """Every reason this adapter code may not run; empty means it passed the scan."""
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return [f"syntax error on line {e.lineno}: {e.msg}"]
    problems = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""] if node.level == 0 else ["(relative import)"]
        else:
            modules = []
        for module in modules:
            if module.split(".")[0] not in ALLOWED_IMPORTS:
                problems.append(f"line {node.lineno}: import {module!r} is not allowed; allowed: {sorted(ALLOWED_IMPORTS)}")
        if isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            problems.append(f"line {node.lineno}: {node.id!r} is not allowed")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__") and node.attr.endswith("__"):
            problems.append(f"line {node.lineno}: dunder attribute {node.attr!r} is not allowed")
    runs = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run"]
    if not runs:
        problems.append("no top-level `def run(inputs)`")
    elif len(runs[0].args.args) != 1:
        problems.append("`run` must take exactly one argument, the inputs dict")
    return problems


def load_registry(directory: str | Path) -> dict[str, Any]:
    path = Path(directory) / REGISTRY
    if not path.is_file():
        raise AdapterError(f"{path} does not exist")
    return json.loads(path.read_text(encoding="utf-8"))


def empty_registry(book: str) -> dict[str, Any]:
    return {"kind": "adapter-registry", "schema_version": "0.1", "book": book, "adapters": []}


def code_hash(source: str | bytes) -> str:
    data = source.encode("utf-8") if isinstance(source, str) else source
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def run_file(path: str | Path, inputs: Mapping[str, Any], timeout: float = TIMEOUT_SECONDS) -> dict[str, Any]:
    """Scan and run one adapter file on `inputs`, in its own isolated process. Raises AdapterError."""
    path = Path(path)
    if not path.is_file():
        raise AdapterError(f"{path.name} is missing")
    problems = scan_source(path.read_text(encoding="utf-8"))
    if problems:
        raise AdapterError("refused to run: " + "; ".join(problems))
    try:
        done = subprocess.run(
            [sys.executable, "-I", str(RUNNER), str(path)],
            input=json.dumps(dict(inputs)),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise AdapterError(f"timed out after {timeout:g}s") from None
    if done.returncode != 0:
        tail = (done.stderr.strip().splitlines() or ["no output"])[-1]
        raise AdapterError(f"crashed: {tail}")
    try:
        reply = json.loads(done.stdout)
    except json.JSONDecodeError:
        raise AdapterError("printed something other than its JSON result") from None
    if "error" in reply:
        raise AdapterError(reply["error"])
    if not isinstance(reply.get("result"), dict):
        raise AdapterError("run() must return a dict")
    return reply["result"]


class RuntimeProvider:
    """An AdapterProvider over one book's generated adapters."""

    def __init__(self, directory: str | Path, include_unapproved: bool = False, timeout: float = TIMEOUT_SECONDS):
        self.directory = Path(directory)
        self.timeout = timeout
        registry = load_registry(self.directory)
        self.entries = {
            e["name"]: e for e in registry.get("adapters", []) if include_unapproved or e.get("approved")
        }
        self._scanned: dict[str, list[str]] = {}

    def list(self) -> Mapping[str, AdapterInfo]:
        return {
            name: AdapterInfo(name, e["description"], tuple(e["asks"]), tuple(e.get("inputs", [])))
            for name, e in self.entries.items()
        }

    def problems(self, name: str) -> list[str]:
        """Scan results for one adapter's code (cached)."""
        if name not in self._scanned:
            path = self.directory / self.entries[name]["file"]
            self._scanned[name] = scan_source(path.read_text(encoding="utf-8")) if path.is_file() else [f"{path.name} is missing"]
        return self._scanned[name]

    def run(self, name: str, inputs: Mapping[str, Any]) -> dict[str, Any]:
        if name not in self.entries:
            raise AdapterError(f"unknown adapter {name!r}")
        problems = self.problems(name)
        if problems:
            raise AdapterError("refused to run: " + "; ".join(problems))
        return run_file(self.directory / self.entries[name]["file"], inputs, self.timeout)


__all__ = ["ALLOWED_IMPORTS", "REGISTRY", "RuntimeProvider", "code_hash", "empty_registry", "load_registry", "run_file", "scan_source"]
