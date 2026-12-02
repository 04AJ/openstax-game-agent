"""The instructor dashboard: one chapter's topics, which ones to reteach, and what students get wrong.

Everything is class-level and anonymous (no game records who played), so a *session* (one game a
student started) stands in for a student. `chapters()` lists the chapters that have graded answers;
`summary()` reports one chapter:

- overview: practice sessions and accuracy (plus how many answers could be tied to a topic);
- topics, each with three measures from the learning analytics literature:
  - mastery: the share of sessions whose most recent answers on the topic (the last MASTERY_LAST,
    or all of them if it answered fewer) were all right: the "success on the last N attempts" rule
    mastery-learning systems use. The games keep asking after a student gets a topic right, so a
    session's latest answers, not its best streak, say where it ended up;
  - the most common wrong answers, each with the question students saw and the right answer
    (core/analytics/asked.py records them when the engine doesn't); for a calculated topic (one a
    calculator answers), the page shows tries to the first right answer instead: the median number
    of answers sessions took to get it right once, and how many never did;
  - a learning curve: the share right on the 1st, 2nd, 3rd... answer on the topic within a session
    (rising means students learn with practice; flat and low means practice isn't helping). The
    literature plots the error rate, which falls; this is the same curve upside down, to match Accuracy;
  and a status from mastery: needs reteaching, developing, mastered, or not enough data yet
  (fewer than MIN_SESSIONS sessions answered it). The thresholds are this dashboard's
  choices, not values from the literature. Topics are listed most in need first, each with its
  learning objectives and textbook passage (what to reteach);
- sections: each section's title, for grouping the topics.

Instructor previews (draft game data, or games started at a chosen level) are left out unless asked for.
"""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from statistics import median
from typing import Any, Callable, Iterable

from core.topic_colors import topic_colors

from .attempts import Attempt, GamePlay, Log, PackInfo, chapter_of, load, section_entry

MASTERY_LAST = 3  # a session has mastered a topic when its last answers on it (up to this many) were all right
MIN_SESSIONS = 3  # sessions that answered a topic before it gets a status
MASTERED_AT = 0.7  # share of those sessions that mastered the topic
DEVELOPING_AT = 0.4
CURVE = ("1", "2", "3", "4", "5+")
WRONG_SHOWN = 3
STATUSES = ("reteach", "developing", "mastered", "not_enough")


def chapters(conn: sqlite3.Connection, pack_info: Callable[[str, int], PackInfo | None], include_previews: bool = False) -> dict[str, Any]:
    log = load(conn, pack_info)
    games, attempts = _kept(log, include_previews)
    by_chapter: dict[int, dict[str, Any]] = {}
    for game in games:
        chapter = chapter_of(game.section)
        row = by_chapter.setdefault(chapter["number"], {**chapter, "games": 0, "answers": 0, "right": 0, "sections": set()})
        row["games"] += 1
        row["sections"].add(game.section)
    for a in attempts:
        row = by_chapter[chapter_of(a.section)["number"]]
        row["answers"] += 1
        row["right"] += a.correct
    rows = []
    for number in sorted(by_chapter):
        row = by_chapter[number]
        rows.append(
            {
                "number": number,
                "title": row["title"],
                "games": row["games"],
                "answers": row["answers"],
                "accuracy": _rate(row["right"], row["answers"]),
                "sections": sorted(row["sections"], key=_section_key),
            }
        )
    return {"chapters": rows, "previews_hidden": _previews_hidden(log, include_previews), "unlinked": log.unlinked, "latest": log.latest}


def summary(
    conn: sqlite3.Connection, pack_info: Callable[[str, int], PackInfo | None], chapter: int, include_previews: bool = False
) -> dict[str, Any]:
    log = load(conn, pack_info)
    games, attempts = _kept(log, include_previews)
    games = [g for g in games if chapter_of(g.section)["number"] == chapter]
    ids = {g.id for g in games}
    attempts = [a for a in attempts if a.game in ids]
    title = next((chapter_of(g.section)["title"] for g in games), None)
    return {
        "chapter": {"number": chapter, "title": title},
        "overview": _overview(games, attempts),
        "topics": _topics(log, attempts),
        "sections": _sections(games),
        "mastery_rule": {"last": MASTERY_LAST, "min_sessions": MIN_SESSIONS, "mastered_at": MASTERED_AT, "developing_at": DEVELOPING_AT},
        "previews_hidden": _previews_hidden(log, include_previews, chapter),
        "unlinked": log.unlinked,
        "latest": log.latest,
    }


# --------------------------------------------------------------------------- parts


def _overview(games: list[GamePlay], attempts: list[Attempt]) -> dict[str, Any]:
    n = len(attempts)
    return {
        "sessions": len(games),
        "answers": n,
        "accuracy": _rate(sum(a.correct for a in attempts), n),
        "mapped": _rate(sum(a.concept is not None for a in attempts), n),
    }


def _topics(log: Log, attempts: list[Attempt]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[Attempt]] = defaultdict(list)
    for a in attempts:
        if a.concept is not None:
            groups[(a.section, a.concept)].append(a)
    rows = []
    for (section, concept), group in groups.items():
        info = log.packs[group[0].pack]
        mastery = _mastery(group)
        rows.append(
            {
                "section": section,
                "concept": concept,
                **_describe(info, concept),
                "answers": len(group),
                "accuracy": _rate(sum(a.correct for a in group), len(group)),
                **mastery,
                "status": _status(mastery),
                "curve": _curve(group),
                "tries": _tries(group),
                "wrong_answers": _wrong_answers(log, group),
            }
        )
    rows.sort(key=lambda r: (STATUSES.index(r["status"]), r["mastery"] if r["mastery"] is not None else 2, r["accuracy"] or 0, r["name"]))
    return rows


def _mastery(group: list[Attempt]) -> dict[str, Any]:
    """Sessions that answered the topic, and the share whose last answers on it (up to MASTERY_LAST) were all right."""
    by_game: dict[str, list[Attempt]] = defaultdict(list)
    for a in group:
        by_game[a.game].append(a)
    mastered = sum(all(a.correct for a in sorted(answers, key=lambda a: a.position)[-MASTERY_LAST:]) for answers in by_game.values())
    return {"sessions": len(by_game), "mastered": mastered, "mastery": _rate(mastered, len(by_game))}


def _tries(group: list[Attempt]) -> dict[str, Any]:
    """How many answers sessions took to get the topic right the first time: the median over the
    sessions that did, and how many never did. Shown instead of the wrong answers for calculated
    topics, whose wrong answers (ratios, chances) differ with every problem and rarely repeat."""
    by_game: dict[str, list[Attempt]] = defaultdict(list)
    for a in group:
        by_game[a.game].append(a)
    firsts = []
    for answers in by_game.values():
        ordered = sorted(answers, key=lambda a: a.position)
        first = next((i + 1 for i, a in enumerate(ordered) if a.correct), None)
        if first is not None:
            firsts.append(first)
    return {"median": median(firsts) if firsts else None, "sessions": len(firsts), "never_right": len(by_game) - len(firsts)}


def _status(mastery: dict[str, Any]) -> str:
    if mastery["sessions"] < MIN_SESSIONS or mastery["mastery"] is None:
        return "not_enough"
    if mastery["mastery"] >= MASTERED_AT:
        return "mastered"
    return "developing" if mastery["mastery"] >= DEVELOPING_AT else "reteach"


def _wrong_answers(log: Log, group: list[Attempt]) -> list[dict[str, Any]]:
    """The most common wrong answers on a topic, each with the question students saw and the right answer.

    Answers logged before questions were recorded have no prompt: they are labelled with what the
    question tests (the pack item: a fact's statement, a habitat, a level), marked `"asked": False`."""
    wrong = [a for a in group if not a.correct and a.answer]
    index = log.packs[group[0].pack].index
    counts: Counter[tuple[str | None, bool, str]] = Counter()
    expected: dict[tuple[str | None, bool, str], Counter[str]] = defaultdict(Counter)
    for a in wrong:
        key = (a.prompt, True, a.answer) if a.prompt else ((index.label(a.item) if a.item else None), False, a.answer)
        counts[key] += 1
        if a.expected:
            expected[key][a.expected] += 1
    return [
        {
            "question": question,
            "asked": asked,
            "answer": answer,
            "expected": expected[(question, asked, answer)].most_common(1)[0][0] if expected[(question, asked, answer)] else None,
            "count": n,
            "share": n / len(wrong),
        }
        for (question, asked, answer), n in counts.most_common(WRONG_SHOWN)
    ]


def _describe(info: PackInfo, concept_id: str) -> dict[str, Any]:
    concepts = info.concepts.get("concepts", [])
    concept = next((c for c in concepts if c.get("id") == concept_id), {})
    objectives = info.concepts.get("learning_objectives", [])
    texts = []
    for o in concept.get("objectives", []):
        if isinstance(o, int) and 0 <= o < len(objectives):
            texts.append(str(objectives[o]))
        elif isinstance(o, str):
            texts.append(o)
    passage_id = concept.get("primary_passage") or next(iter(concept.get("passages") or []), None)
    passage = info.passage(passage_id) if passage_id else None
    color = topic_colors(concepts).get(concept_id, {}).get("color")
    return {
        "name": str(concept.get("name") or concept_id),
        "calculated": bool(concept.get("adapter")),  # a calculator computes its answers (else they are textbook facts)
        "color": color,
        "objectives": texts,
        "passage": {"id": passage_id, "text": passage.get("text"), "heading_path": passage.get("heading_path", [])} if passage else None,
    }


def _curve(attempts: Iterable[Attempt]) -> list[dict[str, Any]]:
    """The share right on the nth answer on a topic within a session (a DataShop learning curve, flipped to accuracy)."""
    buckets: dict[str, list[bool]] = {k: [] for k in CURVE}
    for a in attempts:
        buckets[CURVE[min(a.n_in_game, len(CURVE)) - 1]].append(a.correct)
    return [{"attempt": k, "answers": len(v), "accuracy": _rate(sum(v), len(v))} for k, v in buckets.items()]


def _sections(games: list[GamePlay]) -> list[dict[str, Any]]:
    sections = sorted({g.section for g in games}, key=_section_key)
    return [{"section": s, "title": (section_entry(s) or {}).get("title")} for s in sections]


# --------------------------------------------------------------------------- helpers


def _kept(log: Log, include_previews: bool) -> tuple[list[GamePlay], list[Attempt]]:
    games = [g for g in log.games if include_previews or not g.preview]
    ids = {g.id for g in games}
    return games, [a for a in log.attempts if a.game in ids]


def _previews_hidden(log: Log, include_previews: bool, chapter: int | None = None) -> int:
    if include_previews:
        return 0
    return sum(1 for g in log.games if g.preview and (chapter is None or chapter_of(g.section)["number"] == chapter))


def _rate(part: float, whole: int) -> float | None:
    return part / whole if whole else None


def _section_key(section: str) -> tuple[int, ...]:
    return tuple(int(p) if p.isdigit() else 0 for p in section.split("."))
