"""run-pipeline: a whole run with Claude Code's documents, recorded where the server reads it."""

import json
from pathlib import Path

import pytest

from core.runs import RunStore
from games.builtins import open_library
from server.pipeline_cli import DONE, FAILED, REJECTED, WAITING, main
from conftest import SCREEN_DESIGN, example_files  # tests/ is on sys.path (its conftest.py)

ROOT = Path(__file__).resolve().parents[2]
GOLD_CONCEPTS = (ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8")
DUEL_PACK = (ROOT / "games/examples/punnett_duel/example-pack.json").read_text(encoding="utf-8")


@pytest.fixture
def data(tmp_path, monkeypatch):
    """The server's data folder, whose library has Punnett Duel's engine (approved) to build packs for."""
    monkeypatch.setenv("GAME_AGENT_DB", str(tmp_path / "game-agent.sqlite"))
    for name in ("GAME_AGENT_LIBRARY", "GAME_AGENT_JOBS"):
        monkeypatch.delenv(name, raising=False)
    manifest, files = example_files("punnett_duel")
    open_library(tmp_path / "library", tmp_path / "game-agent.sqlite").put_engine(manifest, "approved", files=files)
    return tmp_path


def new_job(*extra):
    return main(["new", "--section", "12.2", "--engine", "punnett-duel", "--title", "Island Genetics", *extra])


def test_a_whole_run(data, capsys):
    job = data / "skill-jobs/island-genetics"
    assert new_job() == DONE and json.loads((job / "request.json").read_text(encoding="utf-8"))["game_id"] == "island-genetics"
    assert main(["save", "island-genetics"]) == WAITING  # nothing written yet: no failed run is recorded
    assert main(["step", "island-genetics"]) == WAITING and "WAITING concepts" in capsys.readouterr().out
    (job / "concepts.response.json").write_text(GOLD_CONCEPTS, encoding="utf-8")
    assert main(["step", "island-genetics"]) == WAITING and "WAITING pack" in capsys.readouterr().out
    assert main(["concepts", "island-genetics"]) == DONE and "[x] test-cross" in capsys.readouterr().out
    (job / "pack.response.json").write_text('{"challenges": []}', encoding="utf-8")
    assert main(["step", "island-genetics"]) == REJECTED and "species" in capsys.readouterr().out
    (job / "pack.response.json").write_text(DUEL_PACK, encoding="utf-8")
    assert main(["step", "island-genetics"]) == DONE and "READY" in capsys.readouterr().out
    assert RunStore(data / "game-agent.sqlite").list("generate") == []  # rehearsals record nothing

    assert main(["save", "island-genetics"]) == DONE
    out = capsys.readouterr().out
    runs = RunStore(data / "game-agent.sqlite").list("generate")
    assert len(runs) == 1 and runs[0]["status"] == "succeeded" and f"/instructor/runs/{runs[0]['id']}" in out
    library = open_library(data / "library", data / "game-agent.sqlite")
    assert library.get("games", "island-genetics").status == "draft"  # the server sees it; approving stays a person's job


def test_edit_changes_the_request(data):
    new_job()
    assert main(["edit", "island-genetics", "--concepts", "test-cross,codominance", "--settings", "default@1"]) == DONE
    request = json.loads((data / "skill-jobs/island-genetics/request.json").read_text(encoding="utf-8"))
    assert request["concepts"] == ["test-cross", "codominance"] and request["settings"] == {"id": "default", "version": 1}
    assert main(["edit", "island-genetics", "--concepts", ""]) == DONE
    assert "concepts" not in json.loads((data / "skill-jobs/island-genetics/request.json").read_text(encoding="utf-8"))


def test_a_job_is_not_overwritten(data):
    new_job()
    with pytest.raises(SystemExit, match="already exists"):
        new_job()
    assert new_job("--replace") == DONE


def test_an_invalid_request_is_refused(data, capsys):
    assert main(["new", "--section", "12.2", "--engine", "Not An Id", "--title", "X"]) == FAILED
    assert "invalid request" in capsys.readouterr().out


def test_research_from_a_proposal(data, capsys):
    folder = data / "skill-jobs/research-chapter-12"
    folder.mkdir(parents=True)
    proposal = {
        "genre": "card game", "name": "Allele Cards", "description": "Play cards.", "content": {"fact_kinds": ["definition"], "calculators": []},
        "answers": "From facts.", "objectives": ["Explain."], "ui": "Cards.", "why": "Fits.", "sources": [{"title": "t", "url": "https://a.example"}],
    }
    (folder / "research.json").write_text(json.dumps({"proposals": [proposal]}), encoding="utf-8")
    assert main(["new", "--section", "12.2", "--research", "research-chapter-12", "--title", "Allele Cards"]) == DONE
    engine = json.loads((data / "skill-jobs/allele-cards/request.json").read_text(encoding="utf-8"))["engine"]["new"]
    assert engine["name"] == "Allele Cards" and engine["brief"]["genre"] == "card game"
    assert engine["brief"]["design"] == {"name": "Allele Cards", "description": "Play cards."}


def test_rank_without_claude_needs_no_document(data, capsys):
    assert main(["rank", "12.2"]) == DONE and "punnett-duel" in capsys.readouterr().out
    assert main(["rank", "12.2", "--claude"]) == WAITING and "WAITING fit" in capsys.readouterr().out


def test_reset_starts_a_task_over_with_the_ones_after_it(data, capsys):
    job = data / "skill-jobs/island-genetics"
    new_job()
    main(["step", "island-genetics"])
    (job / "concepts.response.json").write_text(GOLD_CONCEPTS, encoding="utf-8")
    main(["step", "island-genetics"])  # concepts pass; the pack task is written
    (job / "engine.py").write_text("# a source file the engine generator wrote", encoding="utf-8")
    assert main(["reset", "island-genetics", "concepts"]) == DONE
    assert not any(job.glob("concepts.*")) and not any(job.glob("pack.*"))
    assert (job / "engine.py").is_file() and (job / "request.json").is_file()  # only handoff files go
    capsys.readouterr()
    assert main(["step", "island-genetics"]) == WAITING and "WAITING concepts" in capsys.readouterr().out


EXAMPLE = ROOT / "skills/adapter-writer/examples"


def test_adapters_are_written_listed_and_reset(data, capsys, _own_adapters_dir):
    """§12.3: the concept map needs an adapter; step hands it over, `adapters` shows what awaits approval."""
    job = data / "skill-jobs/laws"
    assert main(["new", "--section", "12.3", "--engine", "punnett-duel", "--title", "Laws", "--job", "laws"]) == DONE
    (job / "concepts.response.json").write_text((EXAMPLE / "bio2e-12-3.concepts.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert main(["step", "laws"]) == WAITING and "WAITING adapter-two_gene_cross" in capsys.readouterr().out
    assert main(["concepts", "laws"]) == DONE and "needs adapter two_gene_cross (3 textbook checks)" in capsys.readouterr().out
    (job / "two_gene_cross.py").write_text((EXAMPLE / "two_gene_cross.py").read_text(encoding="utf-8"), encoding="utf-8")
    entry = json.loads((EXAMPLE / "registry.json").read_text(encoding="utf-8"))["adapters"][0]
    (job / "adapter-two_gene_cross.response.json").write_text(json.dumps({
        "name": "two_gene_cross", **{k: entry[k] for k in ("description", "asks", "inputs")}, "code": {"$file": "two_gene_cross.py"},
        "problem_templates": [
            {"concept": c, "id": "ratio", "ask": "phenotype_ratio", "prompt": "What does {parent1} x {parent2} give?"}
            for c in ("independent-assortment", "epistasis")
        ],
    }), encoding="utf-8")
    assert main(["step", "laws"]) == WAITING  # the adapter passed its gate; the pack is next
    out = capsys.readouterr().out
    assert "adapter two_gene_cross: accepted (awaiting approval), for independent-assortment, epistasis" in out
    assert "WAITING pack" in out
    assert main(["adapters", "laws"]) == DONE
    out = capsys.readouterr().out
    assert "two_gene_cross: awaiting approval" in out and '"approved": true' in out
    assert (_own_adapters_dir / "registry.json").is_file()

    assert main(["reset", "laws", "adapters"]) == DONE
    assert not (job / "adapter-two_gene_cross.response.json").exists() and (job / "two_gene_cross.py").exists()
    assert (job / "concepts.response.json").exists()


def test_a_new_kind_of_game_is_designed_first(data, capsys, design_doc):
    job = data / "skill-jobs/planner"
    assert main(["new", "--section", "12.2", "--new-engine", "Cross Planner", "--gameplay", "Plan crosses.", "--title", "Planner"]) == DONE
    (job / "concepts.response.json").write_text(GOLD_CONCEPTS, encoding="utf-8")
    assert main(["step", "planner"]) == WAITING and "WAITING design" in capsys.readouterr().out
    assert main(["save", "planner"]) == WAITING and "no design, screen-design, engine response yet" in capsys.readouterr().out
    (job / "design.response.json").write_text(json.dumps(design_doc("12.2")), encoding="utf-8")
    assert main(["step", "planner"]) == WAITING and "WAITING screen-design" in capsys.readouterr().out
    (job / "screen-design.response.json").write_text(json.dumps(SCREEN_DESIGN), encoding="utf-8")
    assert main(["step", "planner"]) == WAITING and "WAITING engine" in capsys.readouterr().out
    assert main(["design", "planner"]) == DONE
    out = capsys.readouterr().out
    assert "mechanic: genotype" in out and "scores: 8/10" in out and "level 3. Hidden genotypes [test-cross; calculator test_cross" in out
    assert main(["reset", "planner", "design"]) == DONE
    assert not (job / "design.response.json").exists() and (job / "concepts.response.json").exists()


def test_step_stops_after_a_stage_and_edits_are_protected(data, capsys):
    from server.pipeline_cli import EDITED

    job = data / "skill-jobs/island-genetics"
    new_job()
    (job / "concepts.response.json").write_text(GOLD_CONCEPTS, encoding="utf-8")
    assert main(["step", "island-genetics", "--stop-after", "concepts"]) == DONE
    assert "STOPPED after concepts" in capsys.readouterr().out and not (job / "pack.task.md").exists()

    edited = json.loads(GOLD_CONCEPTS)
    edited["concepts"][0]["summary"] = "A person's clearer summary of the concept."
    (job / "concepts.response.json").write_text(json.dumps(edited), encoding="utf-8")
    assert main(["step", "island-genetics"]) == WAITING
    assert "edited by a person (kept; no agent rewrites them): concepts" in capsys.readouterr().out

    edited["facts"][0]["quote"] = "words the book never says"
    (job / "concepts.response.json").write_text(json.dumps(edited), encoding="utf-8")
    assert main(["step", "island-genetics"]) == EDITED
    out = capsys.readouterr().out
    assert "EDITED concepts" in out and "don't hand the task to its agent" in out
    assert json.loads((job / "concepts.response.json").read_text(encoding="utf-8"))["facts"][0]["quote"] == "words the book never says"

    assert main(["reset", "island-genetics", "concepts"]) == FAILED and "REFUSED" in capsys.readouterr().out
    assert (job / "concepts.response.json").exists()
    assert main(["reset", "island-genetics", "concepts", "--discard-edits"]) == DONE
    assert not (job / "concepts.response.json").exists() and not (job / "concepts.passed.json").exists()


def test_the_screen_review_and_a_revision(data, capsys, design_doc):
    import sys

    from core.sandbox.ui_build import ui_build_unavailable_reason

    sys.path.insert(0, str(ROOT / "tests/sandbox"))
    from test_engine_gen import document

    ui = (ROOT / "games/examples/punnett_duel/ui/Game.tsx").read_text(encoding="utf-8")
    job = data / "skill-jobs/duel"
    assert main(["new", "--section", "12.2", "--new-engine", "Cross Duel", "--gameplay", "Pick a cross and predict.", "--title", "Duel"]) == DONE
    with pytest.raises(SystemExit, match="no engine yet"):
        main(["screen", "duel"])
    (job / "concepts.response.json").write_text(GOLD_CONCEPTS, encoding="utf-8")
    (job / "design.response.json").write_text(json.dumps(design_doc("12.2")), encoding="utf-8")
    (job / "screen-design.response.json").write_text(json.dumps(SCREEN_DESIGN), encoding="utf-8")
    (job / "engine.response.json").write_text(json.dumps(document(ui_game_tsx=ui)), encoding="utf-8")
    assert main(["step", "duel"]) == DONE and "READY" in capsys.readouterr().out
    assert (job / "rehearsal/engine/manifest.json").is_file() and (job / "rehearsal/engine/engine.py").is_file()

    if ui_build_unavailable_reason():
        assert main(["screen", "duel"]) == FAILED and "NO SCREEN" in capsys.readouterr().out
    else:
        assert main(["screen", "duel"]) == DONE
        out = capsys.readouterr().out
        assert "SCREEN Cross Duel: 7 snapshots" in out and " 0. Start" in out and "(game over)" in out
        assert "http://127.0.0.1:8765/" in out and (job / "screen/index.html").is_file() and (job / "screen/game/index.html").is_file()

    with pytest.raises(SystemExit, match="needs the reviewer's changes"):
        main(["revise", "duel", "engine"])
    assert main(["revise", "duel", "engine", "--notes", "Draw the crosses bigger."]) == DONE
    assert "revision 1 of 3 for engine" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="being revised"):
        main(["screen", "duel"])
    assert main(["step", "duel"]) == WAITING
    out = capsys.readouterr().out
    assert "WAITING engine" in out and "revise:" in out and "engine.revision.md" in (job / "engine.task.md").read_text(encoding="utf-8")

    (job / "engine.response.json").write_text(json.dumps(document(ui_game_tsx=ui + "\n// the crosses, drawn bigger\n")), encoding="utf-8")
    assert main(["step", "duel"]) == DONE
    out = capsys.readouterr().out
    assert "READY" in out and "edited by a person" not in out and not (job / "engine.revision.md").exists()

    assert main(["revise", "duel", "concepts", "--notes", "x"]) == DONE  # any passed task can be revised
    assert main(["revise", "duel", "pack", "--notes", "x"]) == FAILED and "hasn't passed yet" in capsys.readouterr().out


def test_a_task_is_revised_at_most_three_times(data, capsys):
    new_job()
    job = data / "skill-jobs/island-genetics"
    (job / "concepts.response.json").write_text(GOLD_CONCEPTS, encoding="utf-8")
    main(["step", "island-genetics"])
    for n in (1, 2, 3):
        assert main(["revise", "island-genetics", "concepts", "--notes", f"round {n}"]) == DONE
    assert main(["revise", "island-genetics", "concepts", "--notes", "again"]) == FAILED and "revised 3 times" in capsys.readouterr().out
    assert main(["revise", "island-genetics", "concepts", "--notes", "again", "--force"]) == DONE


def test_a_task_goes_back_to_its_agent_at_most_twice(data, capsys):
    new_job()
    assert main(["reset", "island-genetics", "pack"]) == DONE and "round trip 1 of 2" in capsys.readouterr().out
    assert main(["reset", "island-genetics", "pack"]) == DONE
    assert main(["reset", "island-genetics", "pack"]) == FAILED and "sent back 2 times" in capsys.readouterr().out
    assert main(["reset", "island-genetics", "pack", "--force"]) == DONE
