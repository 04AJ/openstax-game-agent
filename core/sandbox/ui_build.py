"""Build a generated engine's React UI (ui/*.tsx) into ui/dist with the web client's Vite.

The engine's components are copied, with the host in web/engine-host (index.html, main.tsx,
bridge.ts, the screen kit kit.tsx and kit.css, vite.config.mjs), into web/.engine-builds/<id>/ so they resolve React and Vite
from web/node_modules, then built into <engine dir>/ui/dist. Build errors come back as
problems for the engine generator to send to Claude. Needs Node.js and `npm install` in web/.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
HOST = WEB / "engine-host"
BUILDS = WEB / ".engine-builds"
VITE = WEB / "node_modules/vite/bin/vite.js"
TSC = WEB / "node_modules/typescript/bin/tsc"
NODE_CANDIDATES = (r"C:\Program Files\nodejs\node.exe", "/usr/local/bin/node", "/usr/bin/node", "/opt/homebrew/bin/node")
HOST_FILES = ("main.tsx", "bridge.ts", "kit.tsx")  # an engine's ui/ can't replace these (kit.css isn't copied: only *.ts*)
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def find_node() -> str | None:
    found = shutil.which("node")
    if found:
        return found
    return next((c for c in NODE_CANDIDATES if Path(c).is_file()), None)


def ui_build_unavailable_reason() -> str | None:
    if find_node() is None:
        return "Node.js is not installed, so engine UIs cannot be built"
    if not (VITE.is_file() and TSC.is_file()):
        return "web/node_modules is missing; run `npm install` in web/"
    return None


def build_ui(engine_dir: str | Path, timeout: float = 180.0) -> list[str]:
    """Build <engine dir>/ui into <engine dir>/ui/dist. Returns problems; [] means it built."""
    engine_dir = Path(engine_dir).resolve()
    ui = engine_dir / "ui"
    if not (ui / "Game.tsx").is_file():
        return ["the engine has no ui/Game.tsx"]
    reason = ui_build_unavailable_reason()
    if reason:
        return [reason]
    build = BUILDS / uuid.uuid4().hex[:12]
    try:
        shutil.copytree(HOST, build)
        for source in ui.glob("*.ts*"):
            if source.name not in HOST_FILES:  # the host's own files win
                shutil.copy2(source, build / source.name)
        env = {**os.environ, "ENGINE_UI_OUT": str(ui / "dist")}
        for secret in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            env.pop(secret, None)

        def node(*args: str) -> subprocess.CompletedProcess[str] | None:
            try:
                return subprocess.run(
                    [find_node(), *args], cwd=build, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
                )
            except subprocess.TimeoutExpired:
                return None

        def output(done: subprocess.CompletedProcess[str]) -> str:
            text = ANSI.sub("", (done.stdout or "") + (done.stderr or "")).strip()
            return text.replace(str(build) + os.sep, "").replace(str(build), "")[-2000:] or "no output"

        typed = node(str(TSC), "--noEmit", "-p", str(build / "tsconfig.json"))
        if typed is None:
            return [f"type-checking the UI took longer than {timeout:.0f}s"]
        if typed.returncode != 0:
            return [f"the UI has TypeScript errors: {output(typed)}"]
        built = node(str(VITE), "build", "--config", str(build / "vite.config.mjs"))
        if built is None:
            return [f"the UI build took longer than {timeout:.0f}s"]
        if built.returncode != 0 or not (ui / "dist/index.html").is_file():
            return [f"the UI did not build: {output(built)}"]
        return []
    finally:
        shutil.rmtree(build, ignore_errors=True)
