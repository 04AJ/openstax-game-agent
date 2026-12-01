"""Graded answers out of the event log, each tied to its section, chapter, and topic (concept).

Every game's events are in SQLite (server/db.py: `games`, `events`). A *graded answer* is a
student event whose data says whether it was right: `correct` (every engine) or
`evaluation.correct` (Founders' breed). Nothing about a game or a student's identity is needed:
the dashboard is class-level and anonymous.

Which game data, engine, and pack version a game played comes from its `system/game_data`
event (logged when the server starts a game). A game is an instructor's *preview* when that
game data was not approved or it started at a chosen level (`start_level`). Games older than the
`game_data` event, or whose pack is no longer in the library, are counted as unlinked and left out.

Events don't name their topic, so the topic is found in the pack the game played, for any engine
(no engine's field names are assumed). The rules, in order:

1. the event's own `concept`, when it is one of the concept map's concepts;
2. a value of the event that is the `id` of a pack object carrying a `concept`, or a `fact` /
   `facts` (the concept map gives each fact's concept): a habitat, a question, a track space, a challenge;
3. an integer `level`: the pack's `levels[level - 1]` (engines count levels from 1);
4. a value that is the id of an object that a topic-bearing object refers to (or of anything
   inside it): a hex inside a region that a level names. When several topics refer to it, the
   level the game is on decides;
5. the topic of the level the game is on: its `start_level`, its last `level_up`, or the last
   event (answer or system) that named a `level`. A game made of levels asks about its level's topic;
6. otherwise no topic. The dashboard reports how many answers it could tie to a topic.
"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path
from typing import Any, Callable, Iterable

from core.pipeline.book_index import load_index


@dataclass(frozen=True)
class Attempt:
    """One graded student answer."""

    game: str
    event: int  # the event's rowid: newer events have larger ones
    created: str  # UTC ISO time the answer was logged
    pack: tuple[str, int]  # library pack id and version
    section: str  # "12.2"
    concept: str | None
    correct: bool
    reasoning: bool  # all three claim-evidence-reasoning parts written
    n_in_game: int  # 1 for the game's first answer on this topic, 2 for its second, ...
    position: int  # 0 for the game's first graded answer, 1 for its second, ...
    item: str | None = None  # the pack id the answer was about (a question, habitat, level...), when known
    answer: str | None = None  # what the student answered, as short text, when the event says
    seq: int = 0  # the answer event's seq within its game
    prompt: str | None = None  # the question as the student saw it (the event's, or the server's system/asked)
    expected: str | None = None  # the right answer, as short text, when known


@dataclass
class GamePlay:
    """One game, as the event log has it."""

    id: str
    created: str
    title: str
    game_data: dict[str, Any]  # {id, version, title, status}
    pack: tuple[str, int]
    section: str
    preview: bool
    answers: int = 0


@dataclass
class PackInfo:
    """What the dashboard needs from one pack version: its section, concept map, and topic index."""

    key: tuple[str, int]
    section: str
    concepts: dict[str, Any]  # the concept map
    index: "TopicIndex"
    root: Path | None = None  # the version's directory, for its extract

    def passage(self, passage_id: str) -> dict[str, Any] | None:
        if self.root is None:
            return None
        extract = _extract(self.root)
        return next((p for p in extract.get("passages", []) if p.get("id") == passage_id), None)


@dataclass
class Log:
    """The games, their graded answers, and what was left out."""

    games: list[GamePlay] = field(default_factory=list)
    attempts: list[Attempt] = field(default_factory=list)
    packs: dict[tuple[str, int], PackInfo] = field(default_factory=dict)
    unlinked: int = 0  # games with no game_data event, or whose pack is gone
    latest: int = 0  # the newest event's rowid (changes whenever anything is logged)


class TopicIndex:
    """Ties a pack's ids to the topics (concepts) of its concept map."""

    def __init__(self, pack: dict[str, Any], concepts: dict[str, Any]):
        self.concepts = {c["id"] for c in concepts.get("concepts", []) if isinstance(c, dict) and "id" in c}
        self.fact_concept = {f["id"]: f.get("concept") for f in concepts.get("facts", []) if isinstance(f, dict) and "id" in f}
        self.direct: dict[str, list[str]] = defaultdict(list)  # id -> topics of objects with that id
        self.referred: dict[str, list[str]] = defaultdict(list)  # id -> topics of objects referring to it (or its container)
        levels = pack.get("levels")
        self.levels: list[dict[str, Any]] = [lv for lv in levels if isinstance(lv, dict)] if isinstance(levels, list) else []
        self.level_concept = {lv["id"]: self.topic_of(lv) for lv in self.levels if isinstance(lv.get("id"), str)}
        self.fact_statement = {f["id"]: f.get("statement") for f in concepts.get("facts", []) if isinstance(f, dict) and "id" in f}
        self.labels: dict[str, str] = {}  # id -> what to call it on the dashboard

        objects: dict[str, Any] = {}
        inside: dict[str, set[str]] = defaultdict(set)  # id -> ids of objects nested in it

        def walk(node: Any, ancestors: tuple[str, ...]) -> None:
            if isinstance(node, dict):
                own = node.get("id") if isinstance(node.get("id"), str) else None
                if own:
                    objects.setdefault(own, node)
                    self.labels.setdefault(own, self._label(node))
                    for a in ancestors:
                        inside[a].add(own)
                    topic = self.topic_of(node)
                    if topic:
                        _add(self.direct[own], topic)
                for value in node.values():
                    walk(value, ancestors + ((own,) if own else ()))
            elif isinstance(node, list):
                for value in node:
                    walk(value, ancestors)

        walk(pack, ())
        for own, node in objects.items():
            topic = self.topic_of(node)
            if not topic:
                continue
            for key, value in node.items():
                if key == "id":
                    continue
                for ref in _strings(value):
                    if ref in objects and ref != own:
                        for target in (ref, *inside.get(ref, ())):
                            _add(self.referred[target], topic)

    def topic_of(self, node: dict[str, Any]) -> str | None:
        concept = node.get("concept")
        if isinstance(concept, str) and concept in self.concepts:
            return concept
        facts = [node["fact"]] if isinstance(node.get("fact"), str) else node.get("facts")
        if isinstance(facts, list):
            for fact in facts:
                topic = self.fact_concept.get(fact) if isinstance(fact, str) else None
                if topic in self.concepts:
                    return topic
        return None

    def _label(self, node: dict[str, Any]) -> str:
        for key in ("name", "title"):
            if isinstance(node.get(key), str) and node[key].strip():
                return node[key].strip()
        statement = self.fact_statement.get(node.get("fact")) if isinstance(node.get("fact"), str) else None
        if isinstance(statement, str) and statement.strip():
            return _clip(statement.strip())
        return _readable(node["id"])

    def label(self, item_id: str) -> str:
        return self.labels.get(item_id) or _readable(item_id)

    def item_of(self, data: dict[str, Any], level: str | None = None) -> str | None:
        """The pack id an answer was about: a value of the event that names a pack object, else its level."""
        for key, value in data.items():
            if key in ("reasoning", "concept") or not isinstance(value, str):
                continue
            if value in self.direct or value in self.referred:
                return value
        for key in ("question", "space", "challenge", "puzzle", "item"):
            if isinstance(data.get(key), str):
                return data[key]
        return self.level_at(data.get("level")) or level

    def level_at(self, level: Any) -> str | None:
        """The level id for a `level` value: an id, or a number counted from 1."""
        if isinstance(level, str) and level in self.level_concept:
            return level
        if isinstance(level, int) and not isinstance(level, bool) and 1 <= level <= len(self.levels):
            found = self.levels[level - 1].get("id")
            return found if isinstance(found, str) else None
        return None

    def resolve(self, data: dict[str, Any], level: str | None = None) -> str | None:
        """The topic one answer's event data is about, or None (see the module docstring)."""
        own = data.get("concept")
        if isinstance(own, str) and own in self.concepts:
            return own
        current = self.level_concept.get(level) if level else None
        values = [v for k, v in data.items() if k not in ("reasoning", "concept") and isinstance(v, str)]
        found = [t for v in values for t in self.direct.get(v, ())]
        if found:
            return _pick(found, current)
        at = self.level_at(data.get("level"))
        if at and self.level_concept.get(at):
            return self.level_concept[at]
        found = [t for v in values for t in self.referred.get(v, ())]
        if found:
            return _pick(found, current, strict=True)
        return current


def load(conn: sqlite3.Connection, pack_info: Callable[[str, int], PackInfo | None]) -> Log:
    """Every game in the log and its graded answers. `pack_info(id, version)` loads a pack (None if it is gone)."""
    log = Log()
    log.latest = conn.execute("SELECT COALESCE(MAX(rowid), 0) FROM events").fetchone()[0]
    created = dict(conn.execute("SELECT id, created FROM games").fetchall())
    rows = conn.execute(
        "SELECT rowid, game_id, seq, actor, kind, data, created FROM events WHERE actor IN ('student', 'system') ORDER BY game_id, seq"
    )
    games: dict[str, GamePlay | None] = {}
    state: dict[str, dict[str, Any]] = {}
    by_seq: dict[tuple[str, int], int] = {}  # (game, answer seq) -> index in log.attempts, for system/asked
    for rowid, game_id, seq, actor, kind, raw, when in rows:
        data = _json(raw)
        if game_id not in games:
            games[game_id] = None
            state[game_id] = {"level": None, "position": 0, "seen": defaultdict(int)}
        st = state[game_id]
        if actor == "system":
            if kind == "game_data" and games[game_id] is None:
                games[game_id] = _game(game_id, created.get(game_id, when), data, pack_info, log)
                play = games[game_id]
                if play and play.pack in log.packs and log.packs[play.pack].index.levels:
                    st["level"] = st["level"] or log.packs[play.pack].index.levels[0].get("id")
            elif kind == "start_level" and games[game_id] is not None:
                games[game_id].preview = True
                st["level"] = data.get("level") or st["level"]
            elif kind == "asked":
                found = by_seq.get((game_id, data.get("answer")))
                if found is not None:
                    a = log.attempts[found]
                    log.attempts[found] = replace(
                        a,
                        prompt=a.prompt or _text(data.get("prompt")),
                        expected=a.expected or (_clip(_as_text(data["expected"])) if data.get("expected") else None),
                    )
            elif kind == "level_up":
                nxt = data.get("next", data.get("level"))
                st["level"] = nxt if isinstance(nxt, str) else st["level"]
            elif games[game_id] is not None and "level" in data:
                st["level"] = log.packs[games[game_id].pack].index.level_at(data["level"]) or st["level"]
            continue
        play = games[game_id]
        correct = graded_correct(data)
        if play is None or correct is None:
            continue
        info = log.packs[play.pack]
        at = info.index.level_at(data.get("level"))
        if at:
            st["level"] = at
        concept = info.index.resolve(data, st["level"])
        st["seen"][concept] += 1
        log.attempts.append(
            Attempt(
                game=game_id,
                event=rowid,
                created=when,
                pack=play.pack,
                section=play.section,
                concept=concept,
                correct=correct,
                reasoning=_reasoned(data.get("reasoning")),
                n_in_game=st["seen"][concept],
                position=st["position"],
                item=info.index.item_of(data, st["level"]),
                answer=given_answer(data),
                seq=seq,
                prompt=_text(data.get("prompt")),
                expected=_clip(_as_text(data["expected"])) if data.get("expected") not in (None, "", [], {}) else None,
            )
        )
        by_seq[(game_id, seq)] = len(log.attempts) - 1
        st["position"] += 1
        play.answers += 1
    log.games = [g for g in games.values() if g is not None]
    log.unlinked = len(set(created) | set(games)) - len(log.games)
    return log


def library_packs(library: Any) -> Callable[[str, int], PackInfo | None]:
    """A cached pack loader over a core.library.Library (pack versions never change)."""
    cache: dict[tuple[str, int], PackInfo | None] = {}

    def info(pack_id: str, version: int) -> PackInfo | None:
        key = (pack_id, version)
        if key not in cache:
            try:
                entry = library.get("packs", pack_id, version)
            except Exception:  # noqa: BLE001 - a pack deleted from the library: its games are unlinked
                cache[key] = None
            else:
                cache[key] = pack_from_dir(entry.path, key)
        return cache[key]

    return info


def pack_from_dir(root: Path, key: tuple[str, int]) -> PackInfo:
    pack = json.loads((root / "pack.json").read_text(encoding="utf-8"))
    concepts = json.loads((root / str(pack.get("concepts") or "concepts.json")).read_text(encoding="utf-8"))
    return PackInfo(key=key, section=str(pack.get("section", "")), concepts=concepts, index=TopicIndex(pack, concepts), root=root)


def chapter_of(section: str) -> dict[str, Any]:
    """{number, title} of a section's chapter, from the book index."""
    found = section_entry(section)
    if found:
        return {"number": found["chapter"]["number"], "title": found["chapter"]["title"]}
    head = section.split(".")[0]
    return {"number": int(head) if head.isdigit() else 0, "title": None}


def section_entry(section: str) -> dict[str, Any] | None:
    return _sections().get(section)


@cache
def _sections() -> dict[str, dict[str, Any]]:
    return {s["number"]: s for s in load_index().get("sections", [])}


# --------------------------------------------------------------------------- helpers


def _game(game_id: str, created: str, data: dict[str, Any], pack_info: Callable[[str, int], PackInfo | None], log: Log) -> GamePlay | None:
    ref = data.get("pack") or {}
    pack_id, version = ref.get("id"), ref.get("version")
    if not isinstance(pack_id, str) or not isinstance(version, int):
        return None
    key = (pack_id, version)
    if key not in log.packs:
        info = pack_info(pack_id, version)
        if info is None:
            return None
        log.packs[key] = info
    return GamePlay(
        id=game_id,
        created=created,
        title=str(data.get("title") or data.get("id") or pack_id),
        game_data={k: data.get(k) for k in ("id", "version", "title", "status")},
        pack=key,
        section=log.packs[key].section,
        preview=data.get("status") != "approved",
    )


# Where engines put the student's answer, most specific first. Founders keeps its prediction in evaluation.
ANSWER_KEYS = ("choice", "answer", "guess", "word", "chance", "predict", "prediction", "items", "meanings", "matches", "boxes", "reading")


def given_answer(data: dict[str, Any]) -> str | None:
    """What the student answered, as short text, or None when the event doesn't say."""
    for key in ANSWER_KEYS:
        if key in data and data[key] not in (None, "", [], {}):
            return _clip(_as_text(data[key]))
    evaluation = data.get("evaluation")
    if isinstance(evaluation, dict) and evaluation.get("predicted"):
        return _clip(_as_text(evaluation["predicted"]))
    return None


def _as_text(value: Any) -> str:
    """A value as text: lists joined, nested objects flattened to "key value" pairs (single wrapper keys dropped)."""
    if isinstance(value, dict):
        if len(value) == 1 and isinstance(next(iter(value.values())), dict):
            return _as_text(next(iter(value.values())))
        return ", ".join(f"{k}: {_as_text(v)}" if isinstance(v, (dict, list)) else f"{k} {v}" for k, v in value.items())
    if isinstance(value, list):
        return ", ".join(_as_text(v) for v in value)
    return str(value)


def _text(value: Any) -> str | None:
    return _clip(value.strip(), 160) if isinstance(value, str) and value.strip() else None


def _clip(text: str, limit: int = 90) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _readable(item_id: str) -> str:
    text = item_id.replace("-", " ").replace("_", " ").strip()
    return text[:1].upper() + text[1:]


def graded_correct(data: dict[str, Any]) -> bool | None:
    value = data.get("correct")
    if isinstance(value, bool):
        return value
    evaluation = data.get("evaluation")
    if isinstance(evaluation, dict) and isinstance(evaluation.get("correct"), bool):
        return evaluation["correct"]
    return None


def _reasoned(reasoning: Any) -> bool:
    return isinstance(reasoning, dict) and all(str(reasoning.get(k) or "").strip() for k in ("claim", "evidence", "reasoning"))


def _json(raw: str) -> dict[str, Any]:
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _strings(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for v in value:
            if isinstance(v, str):
                yield v


def _add(items: list[str], topic: str) -> None:
    if topic not in items:
        items.append(topic)


def _pick(found: list[str], current: str | None, strict: bool = False) -> str | None:
    distinct = list(dict.fromkeys(found))
    if len(distinct) == 1:
        return distinct[0]
    if current in distinct:
        return current
    return None if strict else distinct[0]


_extract_cache: dict[Path, dict[str, Any]] = {}


def _extract(root: Path) -> dict[str, Any]:
    if root not in _extract_cache:
        pack = json.loads((root / "pack.json").read_text(encoding="utf-8"))
        name = (pack.get("source") or {}).get("extract") or "extract.json"
        path = root / name
        _extract_cache[root] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return _extract_cache[root]
