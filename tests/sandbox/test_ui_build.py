"""Building generated engines' React UIs (needs Node.js and web/node_modules; skipped without them)."""

import shutil

import pytest

from core.pipeline import StructuredLLM
from core.pipeline.engine_gen import generate_engine
from core.sandbox.ui_build import build_ui, ui_build_unavailable_reason

from test_engine_gen import document, fake_client, request  # tests/sandbox is on sys.path (rootdir-relative)
from test_sandbox import CONCEPTS, EXAMPLE, EXTRACT

pytestmark = pytest.mark.skipif(ui_build_unavailable_reason() is not None, reason=str(ui_build_unavailable_reason()))


@pytest.fixture
def engine(tmp_path):
    folder = tmp_path / "engine"
    shutil.copytree(EXAMPLE, folder, ignore=shutil.ignore_patterns("dist"))
    return folder


def write_ui(engine, source):
    (engine / "ui/Game.tsx").write_text(source, encoding="utf-8")


def test_example_ui_builds(engine):
    assert build_ui(engine) == []
    html = (engine / "ui/dist/index.html").read_text(encoding="utf-8")
    assert './assets/' in html and list((engine / "ui/dist/assets").glob("*.js"))


def test_type_errors_are_reported(engine):
    write_ui(engine, 'import type { GameProps } from "./bridge";\nexport default function Game({ view }: GameProps) { return <b>{view.nope}{missingName}</b>; }\n')
    problems = build_ui(engine)
    assert len(problems) == 1 and "TypeScript errors" in problems[0]
    assert "Property 'nope'" in problems[0] and "Cannot find name 'missingName'" in problems[0]
    assert not (engine / "ui/dist").exists()


def test_syntax_errors_are_reported(engine):
    write_ui(engine, "export default function Game( { return <div>; }\n")
    assert "TypeScript errors" in build_ui(engine)[0]


def test_imports_outside_react_fail(engine):
    write_ui(engine, 'import axios from "axios";\nexport default function Game() { axios.get("/x"); return <div />; }\n')
    assert build_ui(engine)  # axios is not installed: the build refuses it


def test_missing_component(engine):
    (engine / "ui/Game.tsx").unlink()
    assert build_ui(engine) == ["the engine has no ui/Game.tsx"]


def test_host_files_cannot_be_replaced(engine):
    (engine / "ui/main.tsx").write_text("this is not the host", encoding="utf-8")
    assert build_ui(engine) == []


def test_engine_generation_builds_the_ui():
    client = fake_client(document(ui_game_tsx=(EXAMPLE / "ui/Game.tsx").read_text(encoding="utf-8")))
    result = generate_engine(StructuredLLM(client), request(), CONCEPTS, EXTRACT, "cross-duel", ui_builder=build_ui)
    assert "ui/dist/index.html" in result.files and any(path.startswith("ui/dist/assets/") for path in result.files)
