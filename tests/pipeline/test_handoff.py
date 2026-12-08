"""HandoffLLM: Claude Code writes each agent's document as a file, and the same checks run on it."""

import copy
import json
from pathlib import Path

import pytest

from core.pipeline import GenerationError, Runner
from core.pipeline.extract import extract_section
from core.pipeline.game_research import searched_urls
from core.pipeline.handoff import AwaitingDocument, DocumentRejected, HandoffLLM
from games.builtins import open_library
from conftest import SCREEN_DESIGN, seed_example_game  # tests/ is on sys.path (its conftest.py)

ROOT = Path(__file__).resolve().parents[2]
GOLD_CONCEPTS = json.loads((ROOT / "packs/concepts/bio2e-12-2.concepts.json").read_text(encoding="utf-8"))
DUEL_PACK = json.loads((ROOT / "games/examples/punnett_duel/example-pack.json").read_text(encoding="utf-8"))
SCHEMA = {"type": "object", "required": ["n"], "properties": {"n": {"type": "integer"}}}


def positive(doc):
    if doc.get("n", 0) <= 0:
        return ["n must be positive"]
    doc["filled"] = True  # checks fill in fields, as the pipeline's do
    return []


def ask(llm, **extra):
    return llm.generate(system=[{"type": "text", "text": "SYSTEM TEXT"}], prompt="PROMPT TEXT", schema=SCHEMA, check=positive, task="demo", **extra)


def answer(folder, document, task="demo"):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{task}.response.json").write_text(json.dumps(document), encoding="utf-8")


# --------------------------------------------------------------------------- the handoff


def test_no_response_writes_the_task(tmp_path):
    with pytest.raises(AwaitingDocument) as err:
        ask(HandoffLLM(tmp_path))
    assert err.value.task == "demo" and isinstance(err.value, GenerationError)
    task = (tmp_path / "demo.task.md").read_text(encoding="utf-8")
    assert "SYSTEM TEXT" in task and "PROMPT TEXT" in task and "demo.response.json" in task
    assert json.loads((tmp_path / "demo.schema.json").read_text(encoding="utf-8")) == SCHEMA


def test_a_passing_response_runs_the_check_and_returns_the_document(tmp_path):
    answer(tmp_path, {"n": 3})
    done = ask(HandoffLLM(tmp_path))
    assert done.data == {"n": 3, "filled": True} and not done.structured
    assert [a.issues for a in done.attempts] == [[]] and done.usage == {}


def test_a_failing_response_is_set_aside_with_its_problems(tmp_path):
    llm = HandoffLLM(tmp_path)
    answer(tmp_path, {"n": -1})
    with pytest.raises(DocumentRejected):
        ask(llm)
    assert not (tmp_path / "demo.response.json").exists() and (tmp_path / "demo.response-1.json").is_file()
    assert "n must be positive" in (tmp_path / "demo.feedback.md").read_text(encoding="utf-8")
    assert "demo.feedback.md" in (tmp_path / "demo.task.md").read_text(encoding="utf-8")
    with pytest.raises(AwaitingDocument):  # waiting for the corrected document
        ask(llm)
    answer(tmp_path, {"n": 2})
    done = ask(llm)
    assert [a.issues for a in done.attempts] == [["n must be positive"], []] and not (tmp_path / "demo.feedback.md").exists()
    assert [a.issues for a in ask(llm).attempts] == [["n must be positive"], []]  # asking again counts nothing new


def test_attempts_run_out(tmp_path):
    llm = HandoffLLM(tmp_path)
    answer(tmp_path, {"n": -1})
    with pytest.raises(DocumentRejected):
        ask(llm, max_retries=1)
    answer(tmp_path, {"n": -2})
    with pytest.raises(GenerationError, match="no valid document after 2 attempts") as err:
        ask(llm, max_retries=1)
    assert not isinstance(err.value, (DocumentRejected, AwaitingDocument)) and len(err.value.attempts) == 2
    with pytest.raises(GenerationError, match="after 2 attempts") as again:
        ask(llm, max_retries=1)
    assert not isinstance(again.value, AwaitingDocument)


def test_invalid_json_is_a_problem_to_fix(tmp_path):
    (tmp_path / "demo.response.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(DocumentRejected) as err:
        ask(HandoffLLM(tmp_path))
    assert "not valid JSON" in err.value.attempts[0].issues[0]


def test_file_references_are_inlined(tmp_path):
    (tmp_path / "engine.py").write_text("print('hi')\n", encoding="utf-8")
    answer(tmp_path, {"n": 1, "code": {"$file": "engine.py"}})
    assert ask(HandoffLLM(tmp_path)).data["code"] == "print('hi')\n"


def test_file_references_stay_in_the_job_folder(tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    (tmp_path / "secret.txt").write_text("x", encoding="utf-8")
    answer(job, {"n": 1, "code": {"$file": "../secret.txt"}})
    with pytest.raises(DocumentRejected) as err:
        ask(HandoffLLM(job))
    assert "no such file in the job folder" in err.value.attempts[0].issues[0]


def test_research_sees_the_urls_claude_code_searched(tmp_path):
    seen = []
    answer(tmp_path, {"n": 1})
    (tmp_path / "demo.searched.json").write_text(json.dumps(["https://a.example/x", {"url": "https://b.example/y"}]), encoding="utf-8")
    ask(HandoffLLM(tmp_path), tools=[{"type": "web_search_20260209", "name": "web_search"}], structured=False, on_response=seen.append)
    assert searched_urls(seen[0]) == ["https://a.example/x", "https://b.example/y"]
    with pytest.raises(AwaitingDocument):
        HandoffLLM(tmp_path / "other").generate(system="s", prompt="p", schema=SCHEMA, check=positive, task="research", tools=[{}])
    assert "searched.json" in (tmp_path / "other/research.task.md").read_text(encoding="utf-8")


def test_a_task_name_is_required(tmp_path):
    with pytest.raises(ValueError, match="task name"):
        HandoffLLM(tmp_path).generate(system="s", prompt="p", schema=SCHEMA, check=positive)


# --------------------------------------------------------------------------- the runner


def request(**extra):
    return {"schema_version": "0.1", "section": "12.2", "engine": {"existing": "punnett-duel"}, "game_id": "demo", "title": "Demo", **extra}


@pytest.fixture
def handoff_runner(tmp_path):
    library = open_library(tmp_path / "library", tmp_path / "db.sqlite")
    seed_example_game(library)  # Punnett Duel, the engine the requests build for
    job = tmp_path / "job"
    runner = Runner(library, HandoffLLM(job), tmp_path / "runs", tmp_path / "db.sqlite", extract=lambda s, r=None: extract_section(s, r, fetch=False))
    return runner, library, job


def test_rehearsal_walks_the_stages_one_document_at_a_time(handoff_runner, tmp_path):
    runner, library, job = handoff_runner
    report, err = runner.rehearse(request(), tmp_path / "rehearsal")
    assert isinstance(err, AwaitingDocument) and err.task == "concepts"
    assert [(s["name"], s["status"]) for s in report["stages"]] == [("extract", "ok"), ("concepts", "failed")]
    answer(job, GOLD_CONCEPTS, "concepts")
    report, err = runner.rehearse(request(), tmp_path / "rehearsal")
    assert isinstance(err, AwaitingDocument) and err.task == "pack"
    answer(job, DUEL_PACK, "pack")
    report, err = runner.rehearse(request(), tmp_path / "rehearsal")
    assert err is None and [s["name"] for s in report["stages"]] == ["extract", "concepts", "pack"]
    assert not library.exists("packs", "demo") and runner.list() == []  # a rehearsal saves nothing and records no run
    assert (tmp_path / "rehearsal/concepts.json").is_file()


def test_a_saved_run_replays_the_documents(handoff_runner, tmp_path):
    runner, library, job = handoff_runner
    answer(job, GOLD_CONCEPTS, "concepts")
    broken = copy.deepcopy(DUEL_PACK)
    broken["challenges"][0]["gene"] = "nope"
    answer(job, broken, "pack")
    _, err = runner.rehearse(request(), tmp_path / "rehearsal")
    assert isinstance(err, DocumentRejected) and any("unknown gene 'nope'" in i for i in err.attempts[-1].issues)
    answer(job, DUEL_PACK, "pack")
    run = runner.submit(request())
    assert run["status"] == "succeeded" and run["report"]["outputs"] == {"pack": {"id": "demo", "version": 1}, "game": {"id": "demo", "version": 1}}
    pack_stage = run["report"]["stages"][2]
    assert len(pack_stage["attempts"]) == 2 and pack_stage["usage"] == {}  # the failed attempt is on the run page, with no cost
    assert library.get("games", "demo").status == "draft" and runner.runs.run_for("games", "demo", 1) == run["id"]


DUEL = ROOT / "games/examples/punnett_duel"
UI = "export default function Game({ view }: { view: any }) {\n  return <pre>{JSON.stringify(view.state, null, 2)}</pre>;\n}\n" + "// " + "x" * 80 + "\n"


def engine_document(job):
    """Punnett Duel, written the way Claude Code would: engine.py in its own file."""
    job.mkdir(parents=True, exist_ok=True)
    (job / "engine.py").write_text((DUEL / "engine.py").read_text(encoding="utf-8"), encoding="utf-8")
    manifest = json.loads((DUEL / "manifest.json").read_text(encoding="utf-8"))
    return {
        "score_field": "score",
        "engine_py": {"$file": "engine.py"},
        "pack_schema": json.loads((DUEL / "pack.schema.json").read_text(encoding="utf-8")),
        "example_pack": json.loads((DUEL / "example-pack.json").read_text(encoding="utf-8")),
        "ui_game_tsx": UI,
        **{k: manifest[k] for k in ("how_to_play", "tips", "move_names", "gameplay_loop", "win_condition")},
    }


def test_a_new_kind_of_game_through_the_handoff(handoff_runner, tmp_path, design_doc):
    runner, library, job = handoff_runner
    runner.ui_builder = None
    new = request(engine={"new": {"name": "Cross Duel", "description": "Pick a cross and predict a phenotype's probability."}}, game_id="cross-duel")
    answer(job, GOLD_CONCEPTS, "concepts")
    _, err = runner.rehearse(new, tmp_path / "rehearsal")
    assert isinstance(err, AwaitingDocument) and err.task == "design"
    assert "concept-game-mapper" in (job / "design.task.md").read_text(encoding="utf-8")  # the skill, sent unchanged
    answer(job, design_doc("12.2"), "design")
    _, err = runner.rehearse(new, tmp_path / "rehearsal")
    assert isinstance(err, AwaitingDocument) and err.task == "screen-design"
    assert "Cross Duel" in (job / "screen-design.task.md").read_text(encoding="utf-8")
    answer(job, SCREEN_DESIGN, "screen-design")
    _, err = runner.rehearse(new, tmp_path / "rehearsal")
    assert isinstance(err, AwaitingDocument) and err.task == "engine"
    task = (job / "engine.task.md").read_text(encoding="utf-8")
    assert "Hidden genotypes" in task and "Mastery evidence:" in task  # the design's levels, in the engine brief
    answer(job, engine_document(job), "engine")
    report, err = runner.rehearse(new, tmp_path / "rehearsal")
    stages = {s["name"]: s for s in report["stages"]}
    assert err is None and stages["engine"]["detail"]["engine_id"] == "cross-duel"
    assert stages["design"]["detail"]["mechanic"] == "genotype" and stages["design"]["detail"]["levels"] == ["dominance", "in-between", "hidden-genotype"]
    assert not library.exists("engines", "cross-duel")
    run = runner.submit(new)
    assert run["status"] == "succeeded" and run["report"]["outputs"]["engine"] == {"id": "cross-duel", "version": 1}
    assert library.get("engines", "cross-duel").status == "draft"


def test_rehearsal_rejects_a_bad_request(handoff_runner, tmp_path):
    from core.pipeline import RequestError

    runner, _, _ = handoff_runner
    with pytest.raises(RequestError):
        runner.rehearse({"section": "12.2"}, tmp_path / "rehearsal")


# --------------------------------------------------------------------------- a person's edits


def test_a_persons_edit_after_passing_is_kept_and_marked(tmp_path):
    from core.pipeline.handoff import EditRejected

    llm = HandoffLLM(tmp_path)
    answer(tmp_path, {"n": 1})
    assert ask(llm).data["n"] == 1 and llm.passed("demo")["edited"] is False and llm.edited() == []
    answer(tmp_path, {"n": 5})  # a person changes it after it passed
    assert ask(llm).data["n"] == 5 and llm.edited() == ["demo"]
    assert ask(llm).data["n"] == 5 and llm.edited() == ["demo"]  # stays theirs

    answer(tmp_path, {"n": -1})  # their next edit is wrong
    with pytest.raises(EditRejected) as err:
        ask(llm)
    assert err.value.attempts[-1].issues == ["n must be positive"]
    assert json.loads((tmp_path / "demo.response.json").read_text(encoding="utf-8")) == {"n": -1}  # not moved aside
    assert llm.attempts("demo") == []  # and it cost the agent no attempt
    assert "its agent must not rewrite the file" in (tmp_path / "demo.feedback.md").read_text(encoding="utf-8")


def test_an_edit_inside_a_file_reference_counts(tmp_path):
    llm = HandoffLLM(tmp_path)
    (tmp_path / "code.py").write_text("print(1)\n", encoding="utf-8")
    answer(tmp_path, {"n": 1, "code": {"$file": "code.py"}})
    ask(llm)
    (tmp_path / "code.py").write_text("print(2)\n", encoding="utf-8")
    ask(llm)
    assert llm.edited() == ["demo"]


def test_the_agents_own_fixes_before_passing_are_not_edits(tmp_path):
    llm = HandoffLLM(tmp_path)
    answer(tmp_path, {"n": 0})
    with pytest.raises(DocumentRejected):
        ask(llm)
    answer(tmp_path, {"n": 2})
    ask(llm)
    assert llm.edited() == []


# --------------------------------------------------------------------------- a reviewer's revisions


def test_a_revision_sends_a_passed_response_back_to_its_agent(tmp_path):
    llm = HandoffLLM(tmp_path)
    with pytest.raises(ValueError, match="hasn't passed"):
        llm.request_revision("demo", "Make it bigger.")
    answer(tmp_path, {"n": 1})
    ask(llm)
    llm.request_revision("demo", "Make it bigger.")
    assert "Make it bigger." in (tmp_path / "demo.revision.md").read_text(encoding="utf-8")
    with pytest.raises(AwaitingDocument):  # unchanged: still waiting for the agent
        ask(llm)
    assert "demo.revision.md" in (tmp_path / "demo.task.md").read_text(encoding="utf-8")

    answer(tmp_path, {"n": 4})  # the agent's revision
    done = ask(llm)
    assert done.data == {"n": 4, "filled": True} and done.attempts[-1].stop_reason == "end_turn"
    assert llm.edited() == [] and not llm.passed("demo").get("revising")  # the agent's, not a person's edit
    assert not (tmp_path / "demo.revision.md").exists()
    answer(tmp_path, {"n": 6})  # a change after the revision passed is a person's again
    ask(llm)
    assert llm.edited() == ["demo"]


def test_a_revision_that_fails_is_an_attempt(tmp_path):
    llm = HandoffLLM(tmp_path)
    answer(tmp_path, {"n": 1})
    ask(llm)
    llm.request_revision("demo", "Use a negative number.")
    answer(tmp_path, {"n": -3})
    with pytest.raises(DocumentRejected):
        ask(llm)
    assert (tmp_path / "demo.response-1.json").is_file() and (tmp_path / "demo.revision.md").is_file()
    assert "n must be positive" in (tmp_path / "demo.feedback.md").read_text(encoding="utf-8")
    with pytest.raises(AwaitingDocument):
        ask(llm)
    answer(tmp_path, {"n": 3})
    assert ask(llm).data["n"] == 3 and llm.edited() == [] and not (tmp_path / "demo.revision.md").exists()


def test_a_persons_edit_is_not_sent_for_revision(tmp_path):
    llm = HandoffLLM(tmp_path)
    answer(tmp_path, {"n": 1})
    ask(llm)
    answer(tmp_path, {"n": 2})
    ask(llm)
    with pytest.raises(ValueError, match="a person edited"):
        llm.request_revision("demo", "Change it.")
    assert not (tmp_path / "demo.revision.md").exists()


# --------------------------------------------------------------------------- stop and resume


def test_a_rehearsal_can_stop_after_a_stage(handoff_runner, tmp_path):
    runner, _, job = handoff_runner
    answer(job, GOLD_CONCEPTS, "concepts")
    report, err = runner.rehearse(request(), tmp_path / "rehearsal", stop_after="concepts")
    assert err is None and report["stopped_after"] == "concepts"
    assert [s["name"] for s in report["stages"]] == ["extract", "concepts"] and not (job / "pack.task.md").exists()
    report, err = runner.rehearse(request(), tmp_path / "rehearsal")  # resuming checks every earlier document again
    assert isinstance(err, AwaitingDocument) and err.task == "pack" and report["stages"][1]["status"] == "ok"
