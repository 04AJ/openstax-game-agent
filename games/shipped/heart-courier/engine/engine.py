"""Heart Courier: steer one cell around a closed loop of stops, one small question at a time.

The board is a loop of stops chained from the pack's facts (for section 40.3, the circulation:
the heart's chambers, the lungs, the aorta, the arteries, the capillary beds, the veins and back
to the heart). Every stretch of the loop is one the textbook states: two stops next to each other
in an ordering fact, or two stops a fact's quote joins ("the aorta that branches into major
arteries"); a fact whose quote names two names of one place makes them one stop. The student's
cell sits at a stop and the student answers one question about it: with two or three choices,
which stop the blood reaches next, which it came from, what a part does, which part fits a
description, or the missing words of a textbook sentence; or, with no choices, the missing words
typed in (type), or two to four parts each matched to what the textbook says of them (match).
A right answer moves the cell along the
loop (one stop, or on to the next stop the level asks about) and lights the stretches it travels;
a stop is labeled once the cell has reached it. A wrong answer leaves the cell where it is and
moves the rival's cell RULES["wrong_steps"] stops (one) along the same loop.

The loop race is counted in answers, not stops, so a right answer that carries the student's cell
past stops the level asks nothing about doesn't outrun the rival: both cells start a loop at the
same stop, and the loop's goal is the number of right answers the student's cell needs to get
round it in the current level (its right answers so far in this loop, plus the moves still to go;
at least the rival's count plus one, and never less than two). The student wins the loop when the
cell gets back round; the rival wins it when its wrong-answer steps reach the goal, so one wrong
answer never wins a loop by itself. Both then start a new loop from the student's stop. A
reasoning bonus pushes the rival's cell back. The game ends after RULES["rounds"] answers, or when
the student clears the last level; more loops won wins, then whoever has more of the current
loop's goal.

Levels come from the pack, in order, each a mix of these questions. Each
question is about the stop where the cell is: one of the level's questions placed there (or
placed nowhere in particular), else the stop's own "where next?" question, which moves the cell
on but doesn't count for the level.
    streak levels   unlock after `streak` right answers in a row, each to a different question
                    of the level (after a mistake the same question comes again, and then it
                    doesn't count), once every `need` question was answered right first time
    walk            the level opens with a worked walk of `walk` stops (true: the whole loop),
                    where next? at each one (not graded)
    loop levels     a run once round the whole loop from the cell's stop: at each stop its own
                    questions, then where next?; the level unlocks after a run with at most
                    `misses` mistakes, otherwise a new run starts where the cell is
    opens           the question the level asks first, wherever the cell is (a level can open
                    with a typed or match question); after it, questions come as above
Claim-evidence-reasoning follows each level's `cer`: none, end (only on the question that would
clear the level, as a look back) or each.

A route may name a diagram: the kind of picture the screen draws the loop as (for section 40.3,
the circulation: a heart with four chambers, the lungs and the body's vessels), and the place in it
of each stop. A question may name a picture of what its own words describe (an unnamed vessel's
wall, cut across). Both only say what to draw: the screen still shows a stop's name only once the
cell has reached it.

Every answer is read from the textbook facts the pack names (self.pack.facts); wrong choices are
the same field of other facts the pack names, or other stops of the loop that no ordering fact
puts on that side of the stop. A typed answer is right when it is the fact's words, ignoring case,
punctuation, a leading "the"/"a"/"an", and plural endings; student_moves offers it among the wrong
choices (so simulated games can play), and the view never shows them. A match's answer is each
fact's `field` in the order of their `by`, shown shuffled. Every answer is explained with core.grounding.fact_request, which
quotes the textbook; the quotes also go in view_state's `last`.
"""

from __future__ import annotations

import re
from itertools import permutations
from typing import Any

from core.engine_base import BaseGame
from core.facts import normalize, quote_supports
from core.grounding import ExplanationRequest, fact_request

FLOW = ("next", "from")  # questions about the order of the loop
ASKS = FLOW + ("choose", "fill", "type", "match")
BLANKS = ("fill", "type")  # the fact's field blanked out of its quote: picked from choices, or typed
MAX_TYPED = 120  # characters in a typed answer

# (fact kind, the field asked for) -> the question, worded from the fact's other fields
PROMPTS = {
    ("function", "function"): "What is the job of the {structure}?",
    ("function", "structure"): "Which one has this job: {function}?",
    ("location", "item"): "Which one is found {place}?",
    ("location", "place"): "Where is the {item}?",
    ("classification", "category"): "What is the {item}?",
    ("classification", "item"): "Which one is the {category}?",
    ("definition", "term"): "Which term means: {meaning}?",
    ("definition", "meaning"): "What is a {term}?",
    ("property", "property"): "Which is true of {subject}?",
    ("property", "subject"): "Which one does this describe: {property}?",
    ("comparison", "subject"): "Which one does this describe: {difference}?",
    ("cause_effect", "cause"): "What causes this: {effect}?",
    ("cause_effect", "effect"): "What follows from this: {cause}?",
    ("example", "example"): "Which is one of the {of}?",
}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalize(str(text))).strip("-")


def stem(text: str) -> str:
    """A name with plural endings dropped, for comparing names (arteries ~ artery)."""
    words = []
    for w in normalize(str(text)).split():
        w = re.sub(r"ies$", "y", w)
        w = re.sub(r"(?<!s)s$", "", w)
        words.append(w)
    return " ".join(words)


def soft(value: Any) -> str:
    """A field value inside a sentence: a capital first letter dropped ("Capillaries" -> "capillaries")."""
    text = str(value)
    return text[0].lower() + text[1:] if len(text) > 1 and text[0].isupper() and text[1].islower() else text


def blank_span(quote: str, value: str) -> tuple[int, int] | None:
    found = re.search(re.escape(str(value)), quote, flags=re.IGNORECASE)
    return found.span() if found else None


def same_words(typed: str, answer: str) -> bool:
    """Whether a typed answer is the textbook's words: case, punctuation, a leading article and plural endings aside."""

    def key(text: str) -> str:
        words = re.sub(r"[^a-z0-9 ]+", " ", normalize(str(text))).split()
        if words and words[0] in ("the", "a", "an"):
            words = words[1:]
        return stem(" ".join(words))

    return bool(key(typed)) and key(typed) == key(answer)


def match_facts(q: dict[str, Any]) -> list[str]:
    """A match question's facts: its `fact`, then its `pairs`."""
    return [q["fact"], *q.get("pairs", [])]


# --------------------------------------------------------------------------- the loop


def build_route(pack: Any, route: dict[str, Any]) -> dict[str, Any]:
    """A route's closed loop of stops, chained from its legs in order. Raises ValueError if they don't chain.

    A leg is one fact:
        ordering fact   its items (up to `until`), starting at a stop already on the loop
        {same: [a, b]}  a fact whose quote names both: b is another name of stop a (the loop's
                        last stop); if b is the loop's first stop, the two are one and the loop closes
        {from, to}      any other fact whose quote names both: the stretch from a (the loop's last
                        stop) to b
    Returns {"id", "stops": [name], "names": [set of slugs], "stretches": [{"fact", "from", "to", "also"}]},
    where stretch i runs from stop i to stop i + 1 (the last one back to stop 0), "from"/"to" are the
    names its fact uses, and "also" the facts that make those names the stop's.
    """
    stops: list[str] = []
    names: list[set[str]] = []
    aliases: dict[str, str] = {}  # alias slug -> the fact that makes it a stop's name
    found: dict[tuple[int, int], list[tuple[int, str, str, str]]] = {}
    closed = False

    def find(name: str) -> int | None:
        k = slug(name)
        return next((i for i, ns in enumerate(names) if k in ns), None)

    def add(name: str) -> int:
        stops.append(name)
        names.append({slug(name)})
        return len(stops) - 1

    def named(fact: dict[str, Any], *xs: str) -> None:
        for x in xs:
            if not quote_supports(fact["quote"], x):
                raise ValueError(f"{x!r} is not in the quote of fact {fact['id']!r}")

    for n, leg in enumerate(route["legs"]):
        where = f"legs[{n}]"
        fid = leg["fact"]
        if fid not in pack.facts:
            raise ValueError(f"{where}: unknown fact {fid!r}")
        if closed:
            raise ValueError(f"{where}: the loop is already closed")
        fact = pack.facts.get(fid)
        last = len(stops) - 1
        if "same" in leg:
            a, b = leg["same"]
            named(fact, a, b)
            if not stops or find(a) != last:
                raise ValueError(f"{where}: same must start with the loop's last stop so far ({stops[-1] if stops else None!r})")
            j = find(b)
            if j is None:
                names[last].add(slug(b))
                aliases[slug(b)] = fid
            elif j == 0 and last >= 2:  # the last stop is the first: the loop closes
                names[0] |= names[last]
                for k in names[last]:
                    aliases.setdefault(k, fid)
                for key in [k for k in found if k[1] == last]:
                    found[(key[0], 0)] = found.pop(key)
                stops.pop()
                names.pop()
                closed = True
            else:
                raise ValueError(f"{where}: {a!r} and {b!r} are two different stops of the loop")
        elif fact["kind"] == "ordering":
            items = list(fact["fields"]["items"])
            if leg.get("until") is not None:
                keys = [slug(x) for x in items]
                if slug(leg["until"]) not in keys:
                    raise ValueError(f"{where}: until {leg['until']!r} is not an item of fact {fid!r}")
                items = items[: keys.index(slug(leg["until"])) + 1]
            if len(items) < 2:
                raise ValueError(f"{where}: an ordering leg needs at least two items")
            if not stops:
                add(items[0])
            pos = find(items[0])
            if pos is None:
                raise ValueError(f"{where}: fact {fid!r} does not start at a stop of the loop so far")
            for t, item in enumerate(items[1:], 1):
                if closed:
                    raise ValueError(f"{where}: fact {fid!r} goes on past the stop that closes the loop")
                j = find(item)
                if pos + 1 < len(stops):
                    if j != pos + 1:
                        raise ValueError(f"{where}: fact {fid!r} disagrees with the loop so far at {item!r}")
                elif j is None:
                    j = add(item)
                elif j == 0 and len(stops) >= 3:
                    closed = True
                else:
                    raise ValueError(f"{where}: the loop passes {item!r} twice")
                found.setdefault((pos, j), []).append((len(items), fid, items[t - 1], item))
                pos = j
        else:
            a, b = leg.get("from"), leg.get("to")
            if not a or not b:
                raise ValueError(f"{where}: a {fact['kind']} fact joins two stops: give from and to")
            named(fact, a, b)
            if not stops:
                add(a)
            i = find(a)
            if i != len(stops) - 1:
                raise ValueError(f"{where}: from must be the loop's last stop so far ({stops[-1]!r})")
            j = find(b)
            if j is None:
                j = add(b)
            elif j == 0 and len(stops) >= 3:
                closed = True
            else:
                raise ValueError(f"{where}: the loop passes {b!r} twice")
            found.setdefault((i, j), []).append((2, fid, a, b))
    if not closed:
        raise ValueError("the route doesn't close into a loop: its last leg must lead back to its first stop")
    n = len(stops)
    stretches = []
    for i in range(n):
        j = (i + 1) % n
        if (i, j) not in found:
            raise ValueError(f"no fact joins {stops[i]!r} to {stops[j]!r}")
        _, fid, a, b = min(found[(i, j)], key=lambda x: x[0])
        also = [aliases[slug(x)] for x in (a, b) if slug(x) in aliases and aliases[slug(x)] != fid]
        stretches.append({"fact": fid, "from": a, "to": b, "also": list(dict.fromkeys(also))})
    return {"id": route["id"], "stops": stops, "names": names, "stretches": stretches}


def route_diagram(spec: dict[str, Any], route: dict[str, Any]) -> dict[str, Any] | None:
    """A route's optional picture: {"kind", "places": [place per stop]}, where each stop is drawn on
    the screen's picture of that kind (a shape, never a name). Raises ValueError if it doesn't fit the loop."""
    diagram = spec.get("diagram")
    if not diagram:
        return None
    places: list[str | None] = [None] * len(route["stops"])
    for name, place in diagram["places"].items():
        i = stop_index(route, name)
        if i is None:
            raise ValueError(f"diagram places {name!r}, which is not a stop of the loop ({route['stops']})")
        if places[i] is not None:
            raise ValueError(f"diagram places stop {route['stops'][i]!r} twice")
        places[i] = place
    missing = [route["stops"][i] for i, p in enumerate(places) if p is None]
    if missing:
        raise ValueError(f"diagram gives no place for {missing}")
    if len(set(places)) != len(places):
        raise ValueError("diagram puts two stops in one place")
    return {"kind": diagram["kind"], "places": places}


def stop_index(route: dict[str, Any], name: str | None) -> int | None:
    if name is None:
        return None
    k = slug(name)
    return next((i for i, ns in enumerate(route["names"]) if k in ns), None)


def reach(pack: Any, keys: set[str], ask: str) -> set[str]:
    """Every item any ordering fact puts after (next) or before (from) one of these names: never a wrong choice."""
    out: set[str] = set()
    for fact in pack.facts.of_kind("ordering"):
        items = [slug(i) for i in fact["fields"]["items"]]
        for p, k in enumerate(items):
            if k in keys:
                out.update(items[p + 1:] if ask == "next" else items[:p])
    return out


def flow_pool(pack: Any, route: dict[str, Any], here: str, answer: str, ask: str, items: list[str]) -> list[str]:
    """Wrong choices for a next/from question: items and stops on neither the answer's nor here's side."""

    def keys(name: str) -> set[str]:
        i = stop_index(route, name)
        return set(route["names"][i]) if i is not None else {slug(name)}

    avoid = keys(here) | keys(answer)
    avoid |= reach(pack, keys(here), ask)
    pool = []
    for s in list(items) + route["stops"]:
        ks = keys(s)
        if ks & avoid or stem(s) == stem(answer):
            continue
        avoid |= ks
        i = stop_index(route, s)
        pool.append(route["stops"][i] if i is not None else s)
    return pool


def route_question(route: dict[str, Any], ask: str, i: int) -> dict[str, Any]:
    """The loop's own question about stretch i: next (asked at its start) or from (asked at its end)."""
    n = len(route["stops"])
    at = i if ask == "next" else (i + 1) % n
    return {"id": f"{ask}-{slug(route['stops'][at])}", "ask": ask, "fact": route["stretches"][i]["fact"], "at": slug(route["stops"][at]), "stretch": i}


def level_questions(level: dict[str, Any], route: dict[str, Any]) -> list[dict[str, Any]]:
    """The level's questions: the loop's own next/from questions (its `flow`, at `flow_stops`), then the pack's."""
    out = []
    only = level.get("flow_stops")
    n = len(route["stops"])
    for i in range(n):
        for ask in FLOW:
            q = route_question(route, ask, i)
            if ask in level.get("flow", []) and (only is None or stop_index(route, q["at"]) in {stop_index(route, s) for s in only}):
                out.append(q)
    return out + list(level.get("questions", []))


def question_parts(pack: Any, route: dict[str, Any], q: dict[str, Any]) -> dict[str, Any]:
    """A question read from its fact: its wording, its answer, wrong choices, and the facts that explain it."""
    fact = pack.facts.get(q["fact"])
    fields = fact["fields"]
    if q["ask"] in FLOW:
        if "stretch" in q:
            st = route["stretches"][q["stretch"]]
            here, answer = (st["from"], st["to"]) if q["ask"] == "next" else (st["to"], st["from"])
            items, facts = [], [q["fact"], *st["also"]]
        else:
            items = list(fields["items"])
            keys = [slug(i) for i in items]
            i = keys.index(slug(q["at"])) if slug(q["at"]) in keys else next(k for k, s in enumerate(keys) if s in route["names"][stop_index(route, q["at"])])
            j = i + 1 if q["ask"] == "next" else i - 1
            if not 0 <= j < len(items):
                raise ValueError(f"question {q['id']!r}: no stop {'after' if q['ask'] == 'next' else 'before'} {items[i]!r} in fact {q['fact']!r}")
            here, answer, facts = items[i], items[j], [q["fact"]]
        pool = flow_pool(pack, route, here, answer, q["ask"], items)
        prompt = f"The blood is at the {soft(here)}. Where does it go next?" if q["ask"] == "next" else f"The blood has just reached the {soft(here)}. Where did it come from?"
        return {"prompt": prompt, "answer": answer, "pool": pool, "facts": facts}
    field = q["field"]
    if q["ask"] == "match":
        ids = match_facts(q)
        left = [str(pack.facts.value(f, q["by"])) for f in ids]
        right = [str(pack.facts.value(f, field)) for f in ids]
        prompt = f"Match each {q['by'].replace('_', ' ')} to its {field.replace('_', ' ')}."
        return {"prompt": prompt, "left": left, "answer": right, "pool": [], "facts": ids}
    answer = str(fields[field])
    if fact["kind"] == "comparison" and field == "subject":
        pool = [str(fields["other"])]  # which of the two compared things it describes
    elif q.get("wrong"):
        pool = [str(pack.facts.value(w, field)) for w in q["wrong"]]
    else:
        pool = [str(f["fields"][field]) for f in pack.facts.of_kind(fact["kind"]) if f["id"] != fact["id"] and isinstance(f["fields"].get(field), str)]
        pool = [v for v in pool if stem(answer) not in stem(v) and stem(v) not in stem(answer)]
    pool = list(dict.fromkeys(v for v in pool if normalize(v) != normalize(answer)))
    if q["ask"] in BLANKS:
        start, end = blank_span(fact["quote"], answer)
        return {"before": fact["quote"][:start], "after": fact["quote"][end:], "answer": answer, "pool": pool, "facts": [q["fact"]]}
    words = {k: soft(v) for k, v in fields.items() if k != field}
    return {"prompt": PROMPTS[(fact["kind"], field)].format(**words), "answer": answer, "pool": pool, "facts": [q["fact"]]}


class Game(BaseGame):
    ENGINE_ID = "heart-courier"
    RULES = {"rounds": 120, "wrong_steps": 1}

    def setup(self) -> None:
        self.routes = {r["id"]: build_route(self.pack, r) for r in self.pack.data["routes"]}
        self.diagrams = {r["id"]: route_diagram(r, self.routes[r["id"]]) for r in self.pack.data["routes"]}
        self.levels = list(self.pack.data["levels"])
        self.loops = {"student": 0, "opponent": 0}
        self.steps = {"student": 0, "opponent": 0}  # stops each cell has moved in the current loop
        self.answers = {"student": 0, "opponent": 0}  # the race in this loop: right answers that moved the cell, the rival's steps
        self.owed = 0
        self.history: list[dict[str, Any]] = []
        self.last: dict[str, Any] | None = None
        self.done = False
        self.route: dict[str, Any] | None = None
        self.cell = 0
        self.loop_start = 0
        self.enter_level(0)

    # ----------------------------------------------------------------------- levels

    @property
    def lvl(self) -> dict[str, Any]:
        return self.levels[self.level]

    @property
    def n(self) -> int:
        return len(self.route["stops"])

    def enter_level(self, i: int) -> None:
        self.level = i
        route = self.routes[self.lvl["route"]]
        if route is not self.route:  # a new loop: both cells start at its first stop
            self.route = route
            self.cell = self.loop_start = 0
            self.new_race()
        self.pool = {q["id"]: q for q in level_questions(self.lvl, self.route)}
        self.streak: list[str] = []
        self.right: set[str] = set()  # level questions answered right first time
        n = len(self.route["stops"])
        trip = {(self.loop_start + t) % n for t in range(self.steps["student"] + 1)}
        self.known: set[int] = {self.cell} | trip  # stops labeled: reached by the cell in this level or this loop
        self.passed: set[str] = set()  # gate questions answered right
        self.run: dict[str, Any] | None = None
        self.asked_last: str | None = None
        self.missed: str | None = None
        self.opening: str | None = self.lvl.get("opens")  # asked first, wherever the cell is
        if self.lvl.get("walk"):
            walk = self.lvl["walk"]
            self.start_run("walk", self.n if walk is True else int(walk))
        elif self.lvl.get("loop"):
            self.start_run("loop", self.n)
        self.ask_next()

    def start_run(self, kind: str, stops: int) -> None:
        self.run = {"kind": kind, "left": stops, "misses": 0, "done": set()}
        if kind == "loop":  # from memory: a fresh loop of the race, and the labels of earlier loops cleared
            self.loop_start = self.cell
            self.new_race()
            self.known = {self.cell}

    def at_cell(self, q: dict[str, Any]) -> bool:
        return q.get("at") is None or stop_index(self.route, q["at"]) == self.cell

    def ask_next(self) -> None:
        """Choose the question at the cell's stop and draw its choices."""
        filler = False
        own = route_question(self.route, "next", self.cell)
        opening, self.opening = self.opening, None
        if opening in self.pool:
            q = self.pool[opening]
        elif self.run is not None and self.run["kind"] == "walk":
            q = self.pool.get(own["id"], own)
        elif self.run is not None:
            here = [x for x in self.lvl.get("questions", []) if x["ask"] not in FLOW and x.get("at") and self.at_cell(x) and x["id"] not in self.run["done"]]
            q = here[0] if here else self.pool.get(own["id"], own)
        else:
            cands = [x for x in self.pool.values() if self.at_cell(x)]
            if self.missed in self.pool and self.at_cell(self.pool[self.missed]):
                q = self.pool[self.missed]  # asked again after the textbook's sentence: it doesn't count
            elif cands:
                q = self.pick(cands)
            else:
                q, filler = own, True
        parts = question_parts(self.pack, self.route, q)
        if q["ask"] == "match":
            choices = list(parts["answer"])
            while len(choices) > 1 and choices == parts["answer"]:  # never shown already matched
                self.rng.shuffle(choices)
        else:
            wrong = self.rng.sample(parts["pool"], min(len(parts["pool"]), int(self.lvl["choices"]) - 1))
            choices = wrong + [parts["answer"]]
            self.rng.shuffle(choices)
        retry = q["id"] == self.missed
        self.current = {"q": q, "parts": parts, "choices": choices, "filler": filler, "retry": retry}
        self.asked_last = q["id"]

    def pick(self, cands: list[dict[str, Any]]) -> dict[str, Any]:
        """Streak levels: not the question just asked if there is another; needed ones first, then
        ones not yet answered right, then ones not in the current streak."""
        ids = [x["id"] for x in cands]
        fresh = [i for i in ids if i != self.asked_last] or ids
        need = [i for i in fresh if i in self.lvl.get("need", []) and i not in self.right]
        new = [i for i in fresh if i not in self.right]
        unstreaked = [i for i in fresh if i not in self.streak]
        tier = need or new or unstreaked or fresh
        return self.pool[self.rng.choice(tier)]

    def counts(self) -> bool:
        """Whether a right answer to the current question counts for a streak level."""
        return not self.current["filler"] and not self.current["retry"]

    def clears_level(self) -> bool:
        """Whether a right answer to the current question would clear the level."""
        q = self.current["q"]
        if self.run is not None:
            moves = self.run["kind"] == "loop" and q["ask"] == "next" and q.get("at") is not None
            return moves and self.run["left"] == 1 and self.run["misses"] <= int(self.lvl.get("misses", 0))
        if not self.counts():
            return False
        have = len(self.streak) + (0 if q["id"] in self.streak else 1)
        missing = set(self.lvl.get("need", [])) - self.right - {q["id"]}
        return have >= int(self.lvl["streak"]) and not missing

    def reasoning_asked(self, action: dict[str, Any] | None = None) -> bool:
        """CER by level: never (none), on the question that would clear the level (end), or always (each)."""
        mode = self.lvl.get("cer", "none")
        return mode == "each" or (mode == "end" and self.clears_level())

    def reasoning_prompt(self) -> str | None:
        if self.lvl.get("cer") == "end":
            return f"This answer can clear the level “{self.lvl['title']}”: explain the rule you used in this level."
        return None

    def finished(self) -> bool:
        return self.done

    def winner(self) -> str | None:
        for key in (self.loops, self.answers):
            if key["student"] != key["opponent"]:
                return max(key, key=key.get)
        return "tie"

    # ----------------------------------------------------------------------- student

    def student_moves(self) -> list[dict[str, Any]]:
        if self.done:
            return []
        q = self.current["q"]
        if q["ask"] == "match":  # every way to match the parts (2 to 4 of them: at most 24)
            return [{"type": "answer", "question": q["id"], "matches": list(m)} for m in permutations(self.current["choices"])]
        return [{"type": "answer", "question": q["id"], "choice": c} for c in self.current["choices"]]

    def apply_student(self, action: dict[str, Any]) -> ExplanationRequest | None:
        if action["type"] != "answer":
            raise ValueError(f"unknown action type {action['type']!r}; the only move is answer")
        if self.done:
            raise ValueError("every level is cleared")
        q, parts = self.current["q"], self.current["parts"]
        if action.get("question") != q["id"]:
            raise ValueError("answer the question about the stop where your cell is")
        if q["ask"] == "match":
            choice = action.get("matches")
            if not isinstance(choice, list) or sorted(map(str, choice)) != sorted(self.current["choices"]):
                raise ValueError(f"give matches: each of {self.current['choices']} once, in the order of {parts['left']}")
            choice = [str(c) for c in choice]
        elif q["ask"] == "type":
            choice = action.get("choice")
            if not isinstance(choice, str) or not choice.strip() or len(choice) > MAX_TYPED:
                raise ValueError(f"type the missing words (at most {MAX_TYPED} characters)")
            choice = choice.strip()
        else:
            choice = action.get("choice")
            if choice not in self.current["choices"]:
                raise ValueError(f"choose one of {self.current['choices']}")
        bonus = self.reasoning_bonus(action)  # first: it may refuse the action

        correct = same_words(choice, parts["answer"]) if q["ask"] == "type" else choice == parts["answer"]
        level_title = self.lvl["title"]
        reasoning = action.get("reasoning") or {}
        self.log_event(
            "student",
            "answer",
            {"question": q["id"], "level": self.lvl["id"], "choice": choice, "correct": correct, "bonus": bonus, "reasoning": {k: str(reasoning.get(k, "")) for k in ("claim", "evidence", "reasoning")}},
        )
        request = fact_request(self.pack, q["id"], parts["facts"], kind=q["ask"], lead=self.lead(q, parts, correct))
        quotes = [{"text": self.pack.facts.get(f)["quote"], "passage": self.pack.facts.get(f)["passage"]} for f in parts["facts"]]
        self.moved = 0
        cleared = self.grade(q, correct, bonus)
        self.history.append({"level": self.level, "correct": correct})
        self.last = {"correct": correct, "ask": q["ask"], "cleared": cleared, "level_title": level_title, "quote": quotes, "moved": self.moved}
        if not self.done:
            self.ask_next()
        return request

    def grade(self, q: dict[str, Any], correct: bool, bonus: int) -> bool:
        """Move the cells, and track the level's mastery. True if the level was cleared."""
        counts = self.counts()
        own = self.run is not None and self.run["kind"] == "loop" and q["ask"] != "next"  # a stop's own question in a loop run
        if correct:
            if q.get("gate"):
                self.passed.add(q["id"])
            if own:
                self.run["done"].add(q["id"])
            else:
                self.moved = self.distance()
                self.answers["student"] += 1
                for _ in range(self.moved):
                    self.move_student()
                if self.steps["student"] >= self.n:  # back round: the next loop starts where the cell stopped
                    self.win_loop("student")
            self.missed = None
        else:
            self.owed += int(self.rules["wrong_steps"])  # one stop for the rival, whatever a right answer would have moved
            self.streak = []
            self.missed = q["id"]
        if bonus:
            self.steps["opponent"] = max(0, self.steps["opponent"] - bonus)
            self.answers["opponent"] = max(0, self.answers["opponent"] - bonus)

        if self.run is not None:
            if not correct:
                self.run["misses"] += self.run["kind"] == "loop"
                return False
            if own:
                return False
            self.run["left"] -= 1
            if self.run["left"] > 0:
                return False
            if self.run["kind"] == "walk":
                self.run = None  # the worked walk is over: graded questions start
                return False
            if self.run["misses"] <= int(self.lvl.get("misses", 0)):
                return self.clear_level()
            self.start_run("loop", self.n)
            return False

        if correct and counts:
            self.right.add(q["id"])
            if q["id"] not in self.streak:
                self.streak.append(q["id"])
            if len(self.streak) >= int(self.lvl["streak"]) and set(self.lvl.get("need", [])) <= self.right:
                return self.clear_level()
        return False

    def distance(self, cell: int | None = None) -> int:
        """How far a right answer moves the cell (from `cell`, else the cell's stop): one stop in a walk
        or a loop run; in a streak level, on to the next stop where the level has a question (one stop
        if no other stop has one)."""
        cell = self.cell if cell is None else cell
        if self.run is not None or any(q.get("at") is None for q in self.pool.values()):
            return 1
        stops = {stop_index(self.route, q["at"]) for q in self.pool.values()}
        return next((d for d in range(1, self.n) if (cell + d) % self.n in stops), 1)

    def to_go(self) -> int:
        """Right answers the student's cell still needs to get round the current loop, in this level."""
        left, cell, k = self.n - self.steps["student"], self.cell, 0
        while left > 0:
            d = self.distance(cell)
            cell, left, k = (cell + d) % self.n, left - d, k + 1
        return k

    def goal(self) -> int:
        """The current loop's goal in answers: what the student needs to get round, and at least one
        more step than the rival has (a level change can shorten the student's way round)."""
        return max(2, self.answers["student"] + self.to_go(), self.answers["opponent"] + 1)

    def new_race(self) -> None:
        self.steps = {"student": 0, "opponent": 0}
        self.answers = {"student": 0, "opponent": 0}

    def move_student(self) -> None:
        self.cell = (self.cell + 1) % self.n
        self.known.add(self.cell)
        self.steps["student"] += 1

    def clear_level(self) -> bool:
        self.log_event("system", "level_up", {"level": self.lvl["id"]})
        if self.level + 1 >= len(self.levels):
            self.done = True
        else:
            self.enter_level(self.level + 1)
        return True

    def win_loop(self, who: str) -> None:
        self.loops[who] += 1
        self.log_event("system", "loop", {"winner": who})
        self.loop_start = self.cell  # both cells start the next loop at the student's stop
        self.new_race()
        self.owed = 0

    @staticmethod
    def lead(q: dict[str, Any], parts: dict[str, Any], correct: bool) -> str:
        verdict = "Right!" if correct else "Not quite."
        if q["ask"] == "next":
            return f"{verdict} The blood goes next to the {soft(parts['answer'])}."
        if q["ask"] == "from":
            return f"{verdict} The blood came from the {soft(parts['answer'])}."
        if q["ask"] in BLANKS:
            return f"{verdict} The missing words are “{parts['answer']}”."
        if q["ask"] == "match":
            return f"{verdict} " + "; ".join(f"{a}: {b}" for a, b in zip(parts["left"], parts["answer"])) + "."
        return f"{verdict} The answer is “{parts['answer']}”."

    # ----------------------------------------------------------------------- rival

    def opponent_moves(self) -> list[dict[str, Any]]:
        moves = [{"id": f"move:{self.owed}", "steps": self.owed, "score": self.owed}] if self.owed else []
        return moves + [{"id": "pass", "score": 0}]

    def apply_opponent_move(self, move_id: str, source: str) -> None:
        if move_id == "pass":
            self.log_event("opponent", "pass", {}, source=source)
            return
        if not self.owed or move_id != f"move:{self.owed}":
            raise ValueError(f"{move_id!r} is not a legal move this turn")
        steps = self.owed
        goal = self.goal()  # before the step: what the rival needs to win the loop
        self.steps["opponent"] += steps
        self.answers["opponent"] += steps
        self.owed = 0
        self.log_event("opponent", "move", {"steps": steps, "goal": goal}, source=source)
        if self.answers["opponent"] >= goal:
            self.win_loop("opponent")

    def end_round(self) -> None:
        self.owed = 0  # steps the rival didn't take this round are gone

    # ----------------------------------------------------------------------- view

    def scores(self) -> dict[str, int]:
        return dict(self.loops)

    def view_state(self) -> dict[str, Any]:
        q, parts = self.current["q"], self.current["parts"]
        fact = self.pack.facts.get(q["fact"])
        ask = q["ask"]
        n = self.n
        travelled = {(self.loop_start + t) % n for t in range(self.steps["student"] + 1)}

        def hidden(i: int) -> bool:
            """Labels that would give this question's answer away: for next, every stop the cell hasn't
            reached in this loop and the one after it; for from, every stop but the cell's; otherwise any
            stop named like the answer."""
            if ask == "next":
                return i not in travelled or i == (self.cell + 1) % n
            if ask == "from":
                return i != self.cell
            answers = parts["answer"] if isinstance(parts["answer"], list) else [parts["answer"]]
            names = [self.route["stops"][i]] + [k.replace("-", " ") for k in self.route["names"][i]]
            return any(stem(a) in stem(s) or stem(s) in stem(a) for a in answers for s in names)

        gates = []
        for g in (x for x in self.pool.values() if x.get("gate")):
            at = stop_index(self.route, g["at"])
            current = g["id"] == q["id"]
            label = question_parts(self.pack, self.route, g)["answer"] if g["id"] in self.passed and not current else None
            gates.append({"id": g["id"], "at": at, "label": label, "current": current, "concept": self.pack.facts.get(g["fact"])["concept"]})

        mastery = (
            {"kind": "loop", "misses": self.run["misses"], "max_misses": int(self.lvl.get("misses", 0)), "left": self.run["left"]}
            if self.run is not None and self.run["kind"] == "loop"
            else {"kind": "walk", "left": self.run["left"]}
            if self.run is not None
            else {"kind": "streak", "have": len(self.streak), "need": int(self.lvl["streak"])}
        )
        question = {
            "id": q["id"],
            "ask": ask,
            "concept": fact["concept"],
            "choices": [] if ask == "type" else list(self.current["choices"]),  # a typed answer has none to see
            "reasoning": self.reasoning_asked(),
            "gate": bool(q.get("gate")),
            "counts": self.run is not None or self.counts(),
            "again": self.current["retry"],
        }
        question |= {k: parts[k] for k in ("prompt", "before", "after", "left") if k in parts}  # never the answer
        if q.get("picture"):
            question["picture"] = q["picture"]  # a drawing of what the question's words describe
        diagram = self.diagrams[self.route["id"]]
        return {
            "levels": [{"id": lv["id"], "title": lv["title"], "concept": lv["concept"]} for lv in self.levels],
            "level": self.level,
            "cleared": self.level + (1 if self.done else 0),
            "cer": self.lvl.get("cer", "none"),
            "mastery": mastery,
            "route": {
                "stops": [
                    {"name": s if i in self.known and not hidden(i) else None, "reached": i in self.known, "place": diagram["places"][i] if diagram else None}
                    for i, s in enumerate(self.route["stops"])
                ],
                "diagram": diagram["kind"] if diagram else None,
                "lit": [(self.loop_start + t) % n for t in range(self.steps["student"])],
                "gates": gates,
                "concept": self.lvl["concept"],
            },
            "cell": self.cell,
            "rival": (self.loop_start + self.steps["opponent"]) % n,
            "loop_start": self.loop_start,
            "question": question,
            "race": {"loop": n, "steps": dict(self.steps), "answers": dict(self.answers), "goal": self.goal(), "loops": dict(self.loops)},
            "last": self.last,
            "history": self.history[-12:],
            "done": self.done,
        }


def validate_pack(pack: Any) -> list[str]:
    """Problems only this engine can find: routes close into loops, every question reads its answer
    and enough wrong choices from its facts, and every level can be cleared."""
    problems: list[str] = []
    routes: dict[str, dict[str, Any]] = {}
    for r in pack.data["routes"]:
        try:
            routes[r["id"]] = build_route(pack, r)
        except (ValueError, KeyError) as err:
            problems.append(f"routes[{r['id']}]: {err}")
            continue
        route = routes[r["id"]]
        try:
            route_diagram(r, route)
        except (ValueError, KeyError) as err:
            problems.append(f"routes[{r['id']}].diagram: {err}")
        if len(route["stops"]) < 3:
            problems.append(f"routes[{r['id']}]: a loop needs at least three stops")
        for i in range(len(route["stops"])):
            for ask in FLOW:
                q = route_question(route, ask, i)
                if not question_parts(pack, route, q)["pool"]:
                    problems.append(f"routes[{r['id']}]: no wrong choice for {q['id']}")
    level_ids = [lv["id"] for lv in pack.data["levels"]]
    if len(level_ids) != len(set(level_ids)):
        problems.append("level ids must be unique")
    for lv in pack.data["levels"]:
        where = f"levels[{lv['id']}]"
        if lv["route"] not in routes:
            problems.append(f"{where}: unknown or broken route {lv['route']!r}")
            continue
        route = routes[lv["route"]]
        stops = [slug(s) for s in route["stops"]]
        for s in lv.get("flow_stops", []):
            if stop_index(route, s) is None:
                problems.append(f"{where}: flow_stops names {s!r}, which is not a stop of route {lv['route']!r} ({stops})")
        questions = level_questions(lv, route)
        ids = [q["id"] for q in questions]
        if len(ids) != len(set(ids)):
            problems.append(f"{where}: question ids must be unique (loop questions are named next-<stop> and from-<stop>)")
        if not lv.get("loop") and len(ids) < int(lv.get("streak", 0)) + 1:
            problems.append(f"{where}: a streak of {lv.get('streak')} needs at least {int(lv.get('streak', 0)) + 1} questions; has {len(ids)}")
        for nid in lv.get("need", []):
            if nid not in ids:
                problems.append(f"{where}: need names {nid!r}, which is not one of the level's questions")
        if lv.get("opens") is not None:
            opener = next((q for q in questions if q["id"] == lv["opens"]), None)
            if opener is None:
                problems.append(f"{where}: opens names {lv['opens']!r}, which is not one of the level's questions")
            elif opener.get("gate"):
                problems.append(f"{where}: opens names {lv['opens']!r}, a gate: a level opens with a question asked wherever the cell is")
        for q in questions:
            qw = f"{where}.{q['id']}"
            if q["fact"] not in pack.facts:
                problems.append(f"{qw}: unknown fact {q['fact']!r}")
                continue
            fact = pack.facts.get(q["fact"])
            if q.get("at") and stop_index(route, q["at"]) is None:
                problems.append(f"{qw}: at {q['at']!r} is not a stop of route {lv['route']!r} ({stops})")
                continue
            if q["ask"] in FLOW and "stretch" not in q:
                keys = [slug(i) for i in fact["fields"].get("items", [])] if fact["kind"] == "ordering" else []
                if not q.get("at") or not set(keys) & route["names"][stop_index(route, q["at"])]:
                    problems.append(f"{qw}: a {q['ask']} question needs an ordering fact that names its stop (at)")
                    continue
            elif q["ask"] == "match":
                ids = match_facts(q)
                by, field = q.get("by"), q.get("field")
                if not 2 <= len(ids) <= 4:
                    problems.append(f"{qw}: a match question has two to four facts (fact and pairs); has {len(ids)}")
                    continue
                missing = [f for f in ids if f not in pack.facts]
                if missing:
                    problems.append(f"{qw}: unknown facts {missing}")
                    continue
                if not by or not field or by == field:
                    problems.append(f"{qw}: a match question needs by (the side shown) and field (the side to match), two different fields")
                    continue
                facts = [pack.facts.get(f) for f in ids]
                bad = [f["id"] for f in facts if f["kind"] != fact["kind"] or not isinstance(f["fields"].get(by), str) or not isinstance(f["fields"].get(field), str)]
                if bad:
                    problems.append(f"{qw}: facts {bad} must be {fact['kind']} facts with text {by!r} and {field!r}")
                    continue
                for side in (by, field):
                    values = [normalize(f["fields"][side]) for f in facts]
                    if len(set(values)) != len(values):
                        problems.append(f"{qw}: two of its facts have the same {side!r}, so they can't be told apart")
                if q.get("gate"):
                    problems.append(f"{qw}: a match question can't be a gate (a gate is named by one answer)")
                continue
            elif q["ask"] not in FLOW:
                field = q.get("field")
                value = fact["fields"].get(field) if field else None
                if not isinstance(value, str):
                    problems.append(f"{qw}: field {field!r} must be a text field of fact {q['fact']!r}")
                    continue
                if q["ask"] == "choose" and (fact["kind"], field) not in PROMPTS:
                    problems.append(f"{qw}: can't ask for the {field!r} of a {fact['kind']} fact; ask one of {sorted(k for k in PROMPTS if k[0] == fact['kind'])}")
                    continue
                if q["ask"] in BLANKS and blank_span(fact["quote"], value) is None:
                    problems.append(f"{qw}: {value!r} is not in the fact's quote, so it can't be blanked out")
                    continue
                bad = [w for w in q.get("wrong", []) if w not in pack.facts or pack.facts.get(w)["kind"] != fact["kind"] or not isinstance(pack.facts.get(w)["fields"].get(field), str)]
                if bad:
                    problems.append(f"{qw}: wrong choices {bad} must be {fact['kind']} facts with a text {field!r}")
                    continue
            if q.get("gate") and not q.get("at"):
                problems.append(f"{qw}: a gate sits on the stretch after its stop, so it needs an at")
            try:
                parts = question_parts(pack, route, q)
            except (ValueError, KeyError, StopIteration) as err:
                problems.append(f"{qw}: {err}")
                continue
            if not parts["pool"] and q["ask"] != "type":  # a typed answer needs none
                problems.append(f"{qw}: no wrong choice to offer beside the answer")
        walk = lv.get("walk")
        if walk is not None and walk is not True and walk is not False and int(walk) < 1:
            problems.append(f"{where}: walk is true (the whole loop) or a number of stops")
        if not 2 <= int(lv.get("choices", 0)) <= 3:
            problems.append(f"{where}: choices must be 2 or 3")
    return problems
