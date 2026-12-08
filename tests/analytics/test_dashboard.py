"""The instructor dashboard's analytics (core/analytics): tying answers to topics for any engine,
reading the event log, and the per-chapter summary. Packs and logs here are synthetic, so no
engine's field names are assumed."""

import json
import sqlite3

import pytest

from core.analytics.attempts import PackInfo, TopicIndex, chapter_of, given_answer, load
from core.analytics.dashboard import chapters, summary
from server.db import SCHEMA

CONCEPTS = {
    "learning_objectives": ["Explain A", "Explain B", "Explain C"],
    "concepts": [
        {"id": "a", "name": "Topic A", "objectives": [0], "passages": ["p1"]},
        {"id": "b", "name": "Topic B", "objectives": [1], "adapter": "some_calculator"},  # answers computed, not quoted
        {"id": "c", "name": "Topic C", "objectives": [2]},
    ],
    "facts": [{"id": "f1", "concept": "b"}],
}
PACK = {
    "section": "12.2",
    "habitats": [{"id": "h1", "name": "Tall Grass", "concept": "a"}],  # a topic on the object (Punnett Duel's challenges)
    "track": [{"id": "s1", "fact": "f1"}],  # a fact, whose topic the concept map gives (Cycle Sprint's spaces)
    "levels": [
        {"id": "L1", "concept": "a", "region": "r1"},
        {"id": "L2", "concept": "c", "region": "r1"},
        {"id": "L3", "concept": "b", "region": "r2"},
    ],
    "regions": [{"id": "r1", "cells": [{"id": "x1"}]}, {"id": "r2", "cells": [{"id": "x2"}]}],
    "genes": [{"id": "g1", "name": "no topic here"}],
}


@pytest.fixture
def index():
    return TopicIndex(PACK, CONCEPTS)


# --------------------------------------------------------------------------- topics


def test_an_answer_naming_its_concept_keeps_it(index):
    assert index.resolve({"concept": "c", "habitat": "h1"}) == "c"


def test_an_id_with_a_topic_or_a_fact_gives_the_topic(index):
    assert index.resolve({"habitat": "h1", "correct": True}) == "a"
    assert index.resolve({"space": "s1"}) == "b"
    assert index.resolve({"level": "L2"}) == "c"


def test_a_level_number_counts_from_one(index):
    assert index.resolve({"puzzle": "made-up", "level": 3}) == "b"
    assert index.level_at(0) is None and index.level_at(4) is None


def test_an_id_inside_what_a_level_refers_to(index):
    assert index.resolve({"hex": "x2"}) == "b"  # only L3 refers to region r2
    assert index.resolve({"hex": "x1"}, level="L2") == "c"  # L1 and L2 both refer to r1: the current level decides
    assert index.resolve({"hex": "x1"}) is None


def test_otherwise_the_current_level_or_nothing(index):
    assert index.resolve({"answer": "1/3"}, level="L1") == "a"
    assert index.resolve({"answer": "1/3", "gene": "g1"}) is None


# --------------------------------------------------------------------------- the log


def db(*games):
    """An event log holding these games: (game id, [(actor, kind, data, created), ...])."""
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    for game_id, events in games:
        conn.execute("INSERT INTO games VALUES (?, 1, 'x', ?)", (game_id, events[0][3] if events else "2026-11-02T10:00:00+00:00"))
        conn.executemany(
            "INSERT INTO events VALUES (?, ?, 1, ?, ?, ?, ?)",
            [(game_id, seq, actor, kind, json.dumps(data), when) for seq, (actor, kind, data, when) in enumerate(events)],
        )
    return conn


def started(status="approved", when="2026-11-02T10:00:00+00:00"):
    data = {"id": "demo", "version": 1, "title": "Demo game", "status": status, "pack": {"id": "p", "version": 1}}
    return ("system", "game_data", data, when)


def answer(right, when="2026-11-02T10:01:00+00:00", **data):
    return ("student", "answer", {"correct": right, **data}, when)


def packs(pack_id, version):
    return PackInfo(key=(pack_id, version), section="12.2", concepts=CONCEPTS, index=TopicIndex(PACK, CONCEPTS)) if pack_id == "p" else None


REASONED = {"claim": "c", "evidence": "e", "reasoning": "r"}


def test_answers_are_numbered_per_topic_and_previews_marked():
    conn = db(
        ("g1", [started(), answer(False, habitat="h1"), answer(True, space="s1", reasoning=REASONED), answer(True, habitat="h1")]),
        ("g2", [started("draft"), answer(True, habitat="h1")]),
        ("g3", [started(), ("system", "start_level", {"level": "L3"}, "2026-11-02T10:00:00+00:00"), answer(True, answer="x")]),
        ("g4", [answer(True, habitat="h1")]),  # from before game_data was logged
        ("g5", [("system", "game_data", {"status": "approved", "pack": {"id": "gone", "version": 1}}, "2026-11-02T10:00:00+00:00")]),
        ("g6", [started(), ("student", "pass", {}, "2026-11-02T10:01:00+00:00")]),
    )
    log = load(conn, packs)
    assert log.unlinked == 2  # g4 and g5 (its pack is no longer in the library)
    by_game = {g.id: g for g in log.games}
    assert [by_game[g].preview for g in ("g1", "g2", "g3", "g6")] == [False, True, True, False]
    g1 = [a for a in log.attempts if a.game == "g1"]
    assert [(a.concept, a.n_in_game, a.position, a.correct) for a in g1] == [("a", 1, 0, False), ("b", 1, 1, True), ("a", 2, 2, True)]
    assert [a.reasoning for a in g1] == [False, True, False]
    assert [a.concept for a in log.attempts if a.game == "g3"] == ["b"]  # the level it started at
    assert by_game["g6"].answers == 0


def test_only_a_true_or_false_correct_grades_an_answer():
    at = "2026-11-02T10:01:00+00:00"
    conn = db(("g1", [started(), ("student", "breed", {"habitat": "h1", "evaluation": {"correct": False}}, at), ("student", "pick", {"habitat": "h1", "correct": "no"}, at), ("student", "pick", {"habitat": "h1", "correct": False}, at)]))
    [attempt] = load(conn, packs).attempts
    assert (attempt.concept, attempt.correct) == ("a", False)


# --------------------------------------------------------------------------- answers


def test_the_answer_given_as_short_text():
    assert given_answer({"choice": "right ventricle", "correct": False}) == "right ventricle"
    assert given_answer({"predict": {"phenotype": {"long legs": 3, "short legs": 1}}}) == "long legs 3, short legs 1"
    assert given_answer({"chance": {"long tail": "1/2", "short tail": "1/2"}}) == "long tail 1/2, short tail 1/2"
    assert given_answer({"evaluation": {"predicted": "3:1"}, "correct": True}) is None  # only the engines' answer keys
    assert given_answer({"answer": ["G1", "S", "G2"]}) == "G1, S, G2"
    assert given_answer({"correct": True}) is None


def test_each_answer_keeps_its_question_and_what_was_answered():
    conn = db(("g1", [started(), answer(False, habitat="h1", choice="1:1"), answer(False, space="s1", choice="x")]))
    first, second = load(conn, packs).attempts
    assert (first.item, first.answer, second.item) == ("h1", "1:1", "s1")
    index = TopicIndex(PACK, CONCEPTS)
    assert index.label("h1") == "Tall Grass" and index.label("no-such-id") == "No such id"


# --------------------------------------------------------------------------- the summary


def week(n, minute=0):
    return f"2026-11-{2 + 7 * n:02d}T10:{minute:02d}:00+00:00"


def session(game_id, answers, status="approved"):
    """A game whose answers are (topic item, right?, given answer)."""
    return (game_id, [started(status, week(0)), *(answer(r, week(0, i + 1), **{key: item}, choice=given) for i, (key, item, r, given) in enumerate(answers))])


def h1(right, given="1:1"):
    return ("habitat", "h1", right, given)


def s1(right, given="x"):
    return ("space", "s1", right, given)


def test_chapter_summary():
    games = [
        # Topic A is learned: every session ends with three right. Topic B ends wrong in every session.
        *(session(f"g{g}", [h1(False), s1(False), h1(True), s1(True), h1(True), s1(False), h1(True)]) for g in range(3)),
        session("short", [h1(True), s1(False, "y")]),
        session("preview", [h1(True)], status="draft"),
    ]
    conn = db(*games)

    listed = chapters(conn, packs)
    assert [(c["number"], c["games"], c["answers"]) for c in listed["chapters"]] == [(12, 4, 23)]
    assert listed["previews_hidden"] == 1

    s = summary(conn, packs, 12)
    assert s["chapter"] == {"number": 12, "title": chapter_of("12.2")["title"]}
    assert s["overview"] == {"sessions": 4, "answers": 23, "accuracy": pytest.approx(13 / 23), "mapped": 1.0}
    assert [x["section"] for x in s["sections"]] == ["12.2"] and s["sections"][0]["title"]
    [b, a] = s["topics"]  # the topic needing reteaching first
    assert (b["concept"], b["status"], b["sessions"], b["mastered"], b["mastery"]) == ("b", "reteach", 4, 0, 0.0)
    assert (a["concept"], a["status"], a["sessions"], a["mastered"], a["mastery"]) == ("a", "mastered", 4, 4, 1.0)
    assert a["objectives"] == ["Explain A"] and a["name"] == "Topic A" and a["color"]
    assert a["curve"][0] == {"attempt": "1", "answers": 4, "accuracy": 0.25}
    assert a["curve"][3] == {"attempt": "4", "answers": 3, "accuracy": 1.0}
    # No question was logged with these answers: each names what its question tests instead.
    assert b["wrong_answers"][0] == {"question": "S1", "asked": False, "answer": "x", "expected": None, "count": 6, "share": pytest.approx(6 / 7)}
    assert b["wrong_answers"][1]["answer"] == "y"
    assert a["wrong_answers"] == [{"question": "Tall Grass", "asked": False, "answer": "1:1", "expected": None, "count": 3, "share": 1.0}]
    assert s["mastery_rule"]["last"] == 3

    with_previews = summary(conn, packs, 12, include_previews=True)
    assert with_previews["overview"]["sessions"] == 5 and with_previews["previews_hidden"] == 0


def test_a_topic_needs_a_few_sessions_before_it_gets_a_status():
    s = summary(db(session("g1", [h1(True), h1(True), h1(True)]), session("g2", [h1(False)])), packs, 12)
    [a] = s["topics"]
    assert (a["status"], a["sessions"], a["mastery"]) == ("not_enough", 2, 0.5)


def test_a_session_with_few_answers_is_judged_on_all_of_them():
    s = summary(db(*(session(f"g{g}", [h1(True)]) for g in range(2)), session("g2", [h1(False), h1(True)])), packs, 12)
    [a] = s["topics"]
    # g2 ended right, but its last answers (both of them) weren't all right: 2 of 3 sessions, under the 70% for mastered
    assert (a["status"], a["mastered"], a["mastery"]) == ("developing", 2, pytest.approx(2 / 3))


def test_an_empty_chapter():
    s = summary(db(), packs, 12)
    assert s["overview"]["answers"] == 0 and s["topics"] == []


def test_wrong_answers_show_the_question_asked_and_the_right_answer():
    """From the answer event itself (as new engines log it), or from the server's system/asked event."""
    own = ("student", "answer", {"correct": False, "habitat": "h1", "choice": "1:1", "prompt": "Cross A x a?", "expected": "3:1"}, week(0, 1))
    later = [
        ("student", "answer", {"correct": False, "habitat": "h1", "choice": "1:1"}, week(0, 2)),
        ("system", "asked", {"answer": 2, "prompt": "Cross A x a?", "expected": "3:1"}, week(0, 2)),
    ]
    s = summary(db(("g1", [started(), own, *later])), packs, 12)
    [a] = s["topics"]
    assert a["wrong_answers"] == [{"question": "Cross A x a?", "asked": True, "answer": "1:1", "expected": "3:1", "count": 2, "share": 1.0}]


def test_a_calculated_topic_reports_tries_to_its_first_right_answer():
    s = summary(
        db(
            session("g1", [s1(False), s1(False), s1(True)]),  # right on the 3rd try
            session("g2", [s1(True)]),  # right at once
            session("g3", [s1(False), s1(False)]),  # never right
        ),
        packs,
        12,
    )
    [b] = s["topics"]
    assert b["calculated"] and b["tries"] == {"median": 2.0, "sessions": 2, "never_right": 1}


def test_a_fact_topic_is_not_calculated():
    [a] = summary(db(session("g1", [h1(True)])), packs, 12)["topics"]
    assert not a["calculated"] and a["tries"] == {"median": 1, "sessions": 1, "never_right": 0}
