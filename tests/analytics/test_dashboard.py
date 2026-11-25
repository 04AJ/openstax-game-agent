"""The instructor dashboard's analytics (core/analytics): tying answers to topics for any engine,
reading the event log, and the per-chapter summary. Packs and logs here are synthetic, so no
engine's field names are assumed."""

import json
import sqlite3

import pytest

from core.analytics.attempts import PackInfo, TopicIndex, chapter_of, load
from core.analytics.dashboard import _wilson_low, chapters, summary
from server.db import SCHEMA

CONCEPTS = {
    "learning_objectives": ["Explain A", "Explain B", "Explain C"],
    "concepts": [
        {"id": "a", "name": "Topic A", "objectives": [0], "passages": ["p1"]},
        {"id": "b", "name": "Topic B", "objectives": [1]},
        {"id": "c", "name": "Topic C", "objectives": [2]},
    ],
    "facts": [{"id": "f1", "concept": "b"}],
}
PACK = {
    "section": "12.2",
    "habitats": [{"id": "h1", "concept": "a"}],  # a topic on the object (Founders' habitats, Punnett Duel's challenges)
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


def test_founders_breeds_are_graded_by_their_evaluation():
    conn = db(("g1", [started(), ("student", "breed", {"habitat": "h1", "evaluation": {"correct": False}}, "2026-11-02T10:01:00+00:00")]))
    [attempt] = load(conn, packs).attempts
    assert (attempt.concept, attempt.correct) == ("a", False)


# --------------------------------------------------------------------------- the summary


def week(n, minute=0):
    return f"2026-11-{2 + 7 * n:02d}T10:{minute:02d}:00+00:00"


def test_chapter_summary():
    games = []
    # Three games in week 0 and one in week 1. Topic A is missed early and learned; B is missed throughout.
    for g in range(3):
        games.append(
            (
                f"w0-{g}",
                [
                    started(when=week(0)),
                    answer(False, week(0, 1), habitat="h1"),
                    answer(False, week(0, 2), space="s1"),
                    answer(True, week(0, 3), habitat="h1"),
                    answer(False, week(0, 4), space="s1"),
                    answer(True, week(0, 5), habitat="h1"),
                    answer(True, week(0, 6), habitat="h1"),
                ],
            )
        )
    games.append(("w1", [started(when=week(1)), answer(True, week(1, 1), habitat="h1"), answer(False, week(1, 2), space="s1")]))
    games.append(("preview", [started("draft", week(1)), answer(True, week(1, 1), habitat="h1")]))
    conn = db(*games)

    listed = chapters(conn, packs)
    assert [(c["number"], c["games"], c["answers"]) for c in listed["chapters"]] == [(12, 4, 20)]
    assert listed["previews_hidden"] == 1

    s = summary(conn, packs, 12)
    assert s["chapter"] == {"number": 12, "title": chapter_of("12.2")["title"]}
    assert s["overview"]["games"] == 4 and s["overview"]["answers"] == 20 and s["overview"]["mapped"] == 1.0
    assert s["previews_hidden"] == 1
    [b, a] = s["topics"]  # B (7 of 7 missed) ranks above A (3 of 13)
    assert (b["concept"], b["misses"], b["answers"], b["low_data"]) == ("b", 7, 7, False)
    assert (a["concept"], a["misses"], a["answers"]) == ("a", 3, 13)
    assert a["objectives"] == ["Explain A"] and a["name"] == "Topic A" and a["color"]
    assert a["curve"][0] == {"attempt": "1", "answers": 4, "accuracy": 0.25}
    assert a["curve"][3] == {"attempt": "4", "answers": 3, "accuracy": 1.0}
    assert not a["stuck"]

    curve = s["improvement"]["curve"]
    assert curve[0] == {"attempt": "1", "answers": 8, "accuracy": 0.125}
    halves = s["improvement"]["halves"]
    assert halves["games"] == 3 and halves["first_half"] == pytest.approx(1 / 3) and halves["second_half"] == pytest.approx(2 / 3)
    assert halves["improved"] == 1.0
    assert [(w["week"], w["answers"]) for w in s["improvement"]["weekly"]] == [("2026-11-02", 6), ("2026-11-09", 2)]
    assert s["sections"][0]["section"] == "12.2" and s["sections"][0]["plays"] == 4

    with_previews = summary(conn, packs, 12, include_previews=True)
    assert with_previews["overview"]["games"] == 5 and with_previews["previews_hidden"] == 0


def test_a_topic_still_missed_after_practice_is_flagged():
    answers = [answer(i == 0, week(0, i), space="s1") for i in range(8)]  # right once, then wrong 7 times
    s = summary(db(("g", [started(), *answers])), packs, 12)
    assert s["topics"][0]["stuck"] and s["topics"][0]["late_accuracy"] == 0.0


def test_an_empty_chapter():
    s = summary(db(), packs, 12)
    assert s["overview"]["answers"] == 0 and s["topics"] == [] and s["improvement"]["halves"]["games"] == 0


def test_wilson_lower_bound_trusts_more_answers():
    assert _wilson_low(0, 10) == 0
    assert 0 < _wilson_low(1, 1) < _wilson_low(10, 10) < 1
    assert _wilson_low(3, 4) < _wilson_low(30, 40)
