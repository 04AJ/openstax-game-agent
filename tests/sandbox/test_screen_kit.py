"""The screen kit: Founders' look for generated screens, given to the engine generator with Punnett
Duel's screen as the reference."""

import re
import shutil
from pathlib import Path

import pytest

from core.pipeline.engine_gen import SCREEN_KIT, _reference_block
from core.sandbox.ui_build import build_ui, ui_build_unavailable_reason

ROOT = Path(__file__).resolve().parents[2]
KIT_CSS = (ROOT / "web/engine-host/kit.css").read_text(encoding="utf-8")
FOUNDERS_CSS = (ROOT / "web/src/styles.css").read_text(encoding="utf-8")
REFERENCE_UI = (ROOT / "games/examples/punnett_duel/ui/Game.tsx").read_text(encoding="utf-8")
HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")


def tokens(css: str) -> tuple[dict[str, str], dict[str, str]]:
    """The --tokens of the first :root block (light) and of the dark-mode :root block."""
    light = re.search(r":root\s*\{(.*?)\n\}", css, re.S).group(1)
    dark = re.search(r"prefers-color-scheme:\s*dark\)\s*\{\s*:root\s*\{(.*?)\}", css, re.S).group(1)
    pick = lambda block: dict(re.findall(r"(--[\w-]+):\s*([^;]+);", block))  # noqa: E731
    return pick(light), pick(dark)


def test_the_kit_uses_founders_colors_in_light_and_dark():
    for kit, founders in zip(tokens(KIT_CSS), tokens(FOUNDERS_CSS)):
        shared = set(kit) & set(founders)
        assert {"--panel", "--ink", "--line"} <= shared
        assert {t: kit[t] for t in shared} == {t: founders[t] for t in shared}
    light, _ = tokens(KIT_CSS)
    assert {"--student", "--opponent", "--good", "--bad", "--tile", "--cat-1", "--cat-6"} <= set(light)


def test_every_screen_gets_the_kit():
    assert 'import "./kit.css"' in (ROOT / "web/engine-host/main.tsx").read_text(encoding="utf-8")


def test_the_generator_gets_the_kit_and_only_the_reference_screen():
    block = _reference_block()
    assert f'<screen_kit file="{SCREEN_KIT}">' in block and "export function CreatureShape" in block
    assert '<reference_engine name="punnett-duel" file="ui/Game.tsx">' in block
    assert '<reference_engine name="cycle-sprint" file="ui/Game.tsx">' in block  # both reference screens: the path race
    assert '<reference_engine name="cycle-sprint" file="engine.py">' in block


def test_the_reference_screen_is_built_with_the_kit():
    assert re.search(r'from "\./kit";', REFERENCE_UI)
    imports = re.findall(r'from "([^"]+)"', REFERENCE_UI)
    assert set(imports) <= {"react", "./bridge", "./kit"}
    assert not HEX.findall(REFERENCE_UI), "colors come from the kit (C.*, category(i)), never a hex value"
    for piece in ("<Screen", "<Hud", "<Board", "<Target", "<Coach", "<Legend", "<GameOver", "<Reasoning"):
        assert piece in REFERENCE_UI


def test_kit_colors_are_variables():
    kit = (ROOT / SCREEN_KIT).read_text(encoding="utf-8")
    block = kit[kit.index("export const C = {") : kit.index("} as const;")]
    assert not HEX.findall(block)


@pytest.mark.skipif(ui_build_unavailable_reason() is not None, reason="needs Node.js and web/node_modules")
def test_an_engine_cannot_replace_the_kit(tmp_path):
    engine = tmp_path / "engine"
    (engine / "ui").mkdir(parents=True)
    (engine / "ui/Game.tsx").write_text(
        'import type { GameProps } from "./bridge";\nimport { Panel, category } from "./kit";\n'
        'export default function Game({ view }: GameProps) { return <Panel title="Hi"><b style={{ color: category(1) }}>{view.round}</b></Panel>; }\n',
        encoding="utf-8",
    )
    (engine / "ui/kit.tsx").write_text("this is not TypeScript", encoding="utf-8")
    assert build_ui(engine) == []
    css = next((engine / "ui/dist/assets").glob("*.css")).read_text(encoding="utf-8")
    assert "--student" in css and ".k-panel" in css


@pytest.mark.skipif(ui_build_unavailable_reason() is not None, reason="needs Node.js and web/node_modules")
def test_the_reference_screen_builds(tmp_path):
    engine = tmp_path / "punnett"
    shutil.copytree(ROOT / "games/examples/punnett_duel/ui", engine / "ui", ignore=shutil.ignore_patterns("dist"))
    assert build_ui(engine) == []
