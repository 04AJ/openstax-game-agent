"""The instructor dashboard: a chapter's play, its most-missed topics, and whether play improves accuracy.

Everything is class-level and anonymous (no game records who played). `chapters()` lists the
chapters that have graded answers; `summary()` reports one chapter:

- overview: games, graded answers, accuracy, sections and games played, how many answers were tied
  to a topic, and how many came with complete claim-evidence-reasoning;
- topics: each topic's answers and misses, ranked by how sure we are that students miss it (the
  Wilson lower bound of its miss rate, so a topic missed once in two answers does not top the
  list), with its learning objectives and textbook passage (what to reteach), and a flag when
  practice is not fixing it (still under 60% from the third answer on);
- improvement: accuracy by the nth answer on the same topic within a game (the learning curve), each
  game's first half against its second half, and first-answer accuracy week by week. All three are
  correlations in play data, not a controlled study, and the page says so;
- sections: each section's games, plays, and accuracy.

Instructor previews (draft game data, or games started at a chosen level) are left out unless asked for.
"""

from __future__ import annotations

import math
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Callable, Iterable

from core.topic_colors import topic_colors

from .attempts import Attempt, GamePlay, Log, PackInfo, chapter_of, load, section_entry

LOW_DATA = 5  # a topic with fewer answers is flagged as too little to go on
STUCK_FROM = 3  # "practice isn't fixing it" looks at answers from the third on a topic in a game
STUCK_BELOW = 0.6
STUCK_MIN = 5
CURVE = ("1", "2", "3", "4", "5+")
HALVES_MIN = 4  # games with fewer answers can't be split into halves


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
        "improvement": {
            "curve": _curve(attempts),
            "halves": _halves(attempts),
            "weekly": _weekly(attempts),
        },
        "sections": _sections(games, attempts),
        "previews_hidden": _previews_hidden(log, include_previews, chapter),
        "unlinked": log.unlinked,
        "latest": log.latest,
    }


# --------------------------------------------------------------------------- parts


def _overview(games: list[GamePlay], attempts: list[Attempt]) -> dict[str, Any]:
    n = len(attempts)
    return {
        "games": len(games),
        "answers": n,
        "accuracy": _rate(sum(a.correct for a in attempts), n),
        "sections": len({g.section for g in games}),
        "game_titles": sorted({g.title for g in games}),
        "mapped": _rate(sum(a.concept is not None for a in attempts), n),
        "reasoning": _rate(sum(a.reasoning for a in attempts), n),
    }


def _topics(log: Log, attempts: list[Attempt]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[Attempt]] = defaultdict(list)
    for a in attempts:
        if a.concept is not None:
            groups[(a.section, a.concept)].append(a)
    rows = []
    for (section, concept), group in groups.items():
        info = log.packs[group[0].pack]
        n, misses = len(group), sum(not a.correct for a in group)
        late = [a for a in group if a.n_in_game >= STUCK_FROM]
        late_rate = _rate(sum(a.correct for a in late), len(late))
        rows.append(
            {
                "section": section,
                "concept": concept,
                **_describe(info, concept),
                "answers": n,
                "misses": misses,
                "miss_rate": misses / n,
                "rank_score": _wilson_low(misses, n),
                "low_data": n < LOW_DATA,
                "stuck": len(late) >= STUCK_MIN and late_rate is not None and late_rate < STUCK_BELOW,
                "late_accuracy": late_rate,
                "curve": _curve(group),
            }
        )
    rows.sort(key=lambda r: (r["low_data"], -r["rank_score"], -r["misses"], r["name"]))
    return rows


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
        "summary": concept.get("summary"),
        "color": color,
        "objectives": texts,
        "passage": {"id": passage_id, "text": passage.get("text"), "heading_path": passage.get("heading_path", [])} if passage else None,
    }


def _curve(attempts: Iterable[Attempt]) -> list[dict[str, Any]]:
    buckets: dict[str, list[bool]] = {k: [] for k in CURVE}
    for a in attempts:
        buckets[CURVE[min(a.n_in_game, len(CURVE)) - 1]].append(a.correct)
    return [{"attempt": k, "answers": len(v), "accuracy": _rate(sum(v), len(v))} for k, v in buckets.items()]


def _halves(attempts: list[Attempt]) -> dict[str, Any]:
    by_game: dict[str, list[Attempt]] = defaultdict(list)
    for a in attempts:
        by_game[a.game].append(a)
    firsts, seconds, better, worse = [], [], 0, 0
    for answers in by_game.values():
        if len(answers) < HALVES_MIN:
            continue
        answers.sort(key=lambda a: a.position)
        mid = len(answers) // 2
        first = sum(a.correct for a in answers[:mid]) / mid
        second = sum(a.correct for a in answers[mid:]) / (len(answers) - mid)
        firsts.append(first)
        seconds.append(second)
        better += second > first
        worse += second < first
    n = len(firsts)
    return {
        "games": n,
        "first_half": sum(firsts) / n if n else None,
        "second_half": sum(seconds) / n if n else None,
        "improved": _rate(better, n),
        "worse": _rate(worse, n),
        "min_answers": HALVES_MIN,
    }


def _weekly(attempts: list[Attempt]) -> list[dict[str, Any]]:
    weeks: dict[date, list[bool]] = defaultdict(list)
    for a in attempts:
        if a.n_in_game == 1:
            weeks[_week(a.created)].append(a.correct)
    return [{"week": w.isoformat(), "answers": len(v), "accuracy": _rate(sum(v), len(v))} for w, v in sorted(weeks.items())]


def _sections(games: list[GamePlay], attempts: list[Attempt]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for g in games:
        entry = section_entry(g.section) or {}
        row = rows.setdefault(g.section, {"section": g.section, "title": entry.get("title"), "games": set(), "plays": 0, "answers": 0, "right": 0})
        row["games"].add(g.title)
        row["plays"] += 1
    for a in attempts:
        rows[a.section]["answers"] += 1
        rows[a.section]["right"] += a.correct
    return [
        {**{k: v for k, v in r.items() if k not in ("games", "right")}, "games": sorted(r["games"]), "accuracy": _rate(r["right"], r["answers"])}
        for r in sorted(rows.values(), key=lambda r: _section_key(r["section"]))
    ]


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


def _wilson_low(k: int, n: int, z: float = 1.96) -> float:
    """The lower end of the 95% Wilson interval of k/n: a miss rate we are fairly sure of."""
    if n == 0:
        return 0.0
    p = k / n
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (centre - spread) / (1 + z * z / n))


def _week(created: str) -> date:
    try:
        day = datetime.fromisoformat(created).date()
    except ValueError:
        day = date.today()
    return day - timedelta(days=day.weekday())


def _section_key(section: str) -> tuple[int, ...]:
    return tuple(int(p) if p.isdigit() else 0 for p in section.split("."))
