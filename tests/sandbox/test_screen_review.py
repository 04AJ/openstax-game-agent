"""The screen review: a generated engine's screen at every move of an example game."""

import json
import shutil
from pathlib import Path

import pytest

from core.sandbox.screen_review import FRAME, PAGE, record_game, write_review

from test_sandbox import EXAMPLE, PACK  # tests/sandbox is on sys.path (rootdir-relative)

ROOT = Path(__file__).resolve().parents[2]
CONCEPTS = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))
EXTRACT = json.loads((ROOT / "content/extracted/bio2e-12-2.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def shots():
    return record_game(EXAMPLE, PACK, CONCEPTS, EXTRACT, seed=3)


def test_a_game_is_recorded_from_the_start_to_the_end(shots):
    assert shots[0]["label"] == "Start" and shots[0]["action"] is None
    assert shots[-1]["view"]["over"] and shots[-1]["label"].endswith("(game over)")
    assert len(shots) == shots[-1]["view"]["rounds"] + 1  # Punnett Duel: one student move a round
    for before, after in zip(shots, shots[1:]):
        assert after["action"] in before["view"]["student_moves"]  # every move was a legal one
        assert after["action"]["type"] in ("predict", "square")  # real moves before passing (squares from round square_from)
        name = {"predict": "Predict", "square": "Check square"}[after["action"]["type"]]
        assert after["label"].startswith(f"After move {shots.index(after)}: {name}")  # named as on the screen


def test_the_same_seed_records_the_same_game(shots):
    again = record_game(EXAMPLE, PACK, CONCEPTS, EXTRACT, seed=3)
    assert [s["action"] for s in again] == [s["action"] for s in shots]


def test_the_review_folder(tmp_path, shots):
    engine = tmp_path / "engine"
    shutil.copytree(EXAMPLE, engine, ignore=shutil.ignore_patterns("dist", "__pycache__"))
    with pytest.raises(FileNotFoundError, match="isn't built"):
        write_review(tmp_path / "review", engine, shots, EXTRACT)
    (engine / "ui/dist/assets").mkdir(parents=True)
    (engine / "ui/dist/index.html").write_text("<p>the screen</p>", encoding="utf-8")
    (tmp_path / "review").mkdir()
    (tmp_path / "review/stale.txt").write_text("from the last review", encoding="utf-8")
    out = write_review(tmp_path / "review", engine, shots, EXTRACT)
    assert (out / "game/index.html").read_text(encoding="utf-8") == "<p>the screen</p>"
    assert not (out / "stale.txt").exists()
    script = (out / "review.js").read_text(encoding="utf-8")
    assert script.startswith("window.REVIEW = ") and "</" not in script.replace("<\\/", "")
    review = json.loads(script.removeprefix("window.REVIEW = ").rstrip().rstrip(";").replace("<\\/", "</"))
    assert review["engine"] == "Punnett Duel" and review["frame"] == FRAME == {"width": 1100, "height": 780}
    assert review["move_names"]["predict"] == "Predict" and len(review["shots"]) == len(shots)
    passage = EXTRACT["passages"][0]
    assert review["passages"][passage["id"]]["text"] == passage["text"]
    assert (out / "index.html").read_text(encoding="utf-8") == PAGE


def test_the_page_plays_the_play_pages_part():
    assert 'frame.setAttribute("sandbox", "allow-scripts")' in PAGE and 'params.get("sandbox") !== "off"' in PAGE
    for message in ('type: "view"', 'type: "status"', 'type: "passage"', 'msg.type === "act"', 'msg.type === "ready"'):
        assert message in PAGE
    assert "NOT a legal move" in PAGE


def test_the_page_fills_the_width_and_keeps_the_details_closed_until_feedback():
    assert 'Number(params.get("width")) > 0 ? Number(params.get("width")) : "full"' in PAGE  # full width unless ?width=<px>
    assert '<aside id="panel"' in PAGE and '<aside id="panel" class="open"' not in PAGE  # the details start closed
    assert '<button id="notice" hidden>' in PAGE and "notice.hidden = false" in PAGE  # a checked action shows the notice
