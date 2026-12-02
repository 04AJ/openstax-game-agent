"""Cycle Sprint: a fact-based race along a path, written the way generated engines are written.

The board is one path of question spaces from Start to Finish, through the section's topics in
order. The student and the rival each have a token. On their turn the student answers the
question on the space ahead: a right answer moves their token onto it; a wrong one leaves it
where it is and gives the rival an extra step. The rival's token moves one space every
RULES["rival_pace"] rounds, plus those extra steps. Whoever reaches Finish first wins; if the
rounds run out first, whoever is further along wins. After each answer the rival explains it by
quoting the textbook.

Every space names textbook facts from the concept map, and the engine reads the answer from
those facts (self.pack.facts), never from the pack. A space asks one of four kinds of question:

    choose  pick the answer to one question            a definition fact (the term for a
                                                       meaning) or a classification fact
                                                       (where an item is found)
    fill    fill in the blank in the textbook's own    any fact, and the field whose value is
            sentence from a word bank                  blanked out of its quote
    match   match terms to their meanings              two to four definition facts
    order   put a sequence in order                    an ordering fact (two to five items)

Wrong choices come from the same field of other facts of the same kind, so they are textbook
words too. Claim-evidence-reasoning is tiered by difficulty: the harder match and order spaces
ask for it, the easier choose and fill spaces don't.

It is the reference for the engine generator alongside Punnett Duel (whose answers come from
the genetics calculator), and a test fixture for core/sandbox. It uses everything a
fact-based engine must: BaseGame, self.pack.facts for every answer, core.grounding.fact_request
for every explanation, CER by question (reasoning_asked), finished() and winner() for a race,
and validate_pack.
"""

from __future__ import annotations

import re
from itertools import permutations
from typing import Any

from core.engine_base import BaseGame
from core.grounding import ExplanationRequest, fact_request

KINDS = {"choose": ("definition", "classification"), "match": ("definition",), "order": ("ordering",)}  # fact kinds each ask needs (fill: any)
ASKED = {"definition": "term", "classification": "category"}  # what a choose space asks for
HARD = {"match", "order"}  # the spaces that ask for claim-evidence-reasoning
KEY = {"choose": "choice", "fill": "word", "match": "meanings", "order": "items"}  # where each kind of answer goes in an action


def facts_of(space: dict[str, Any]) -> list[str]:
    return list(space["facts"]) if "facts" in space else [space["fact"]]


def blank_span(quote: str, value: str) -> tuple[int, int] | None:
    """Where a field's value first appears in a fact's quote (ignoring case), or None."""
    found = re.search(re.escape(str(value)), quote, flags=re.IGNORECASE)
    return found.span() if found else None


def same_field_values(pack: Any, fact: dict[str, Any], field: str) -> list[str]:
    """The values of `field` in other facts of the same kind, among the concepts this pack uses:
    the textbook's own words, for wrong choices."""
    concepts = {pack.facts.get(f)["concept"] for s in pack.data["track"] for f in facts_of(s) if f in pack.facts}
    values = [f["fields"][field] for f in pack.facts.of_kind(fact["kind"]) if f["concept"] in concepts and isinstance(f["fields"].get(field), str)]
    right = str(fact["fields"][field])
    return sorted({v for v in values if v.lower() != right.lower()}, key=str.lower)


class Game(BaseGame):
    ENGINE_ID = "cycle-sprint"
    RULES = {"rounds": 16, "rival_pace": 2, "wrong_steps": 1, "max_choices": 4}

    def setup(self) -> None:
        self.track = list(self.pack.data["track"])
        self.pos = {"student": 0, "opponent": 0}  # spaces each token has moved; len(track) is Finish
        self.owed = 0  # extra steps the rival gets from the student's last wrong answer
        self.history: list[dict[str, Any]] = []
        self.questions = [self.make_question(s) for s in self.track]

    # ----------------------------------------------------------------------- questions from facts

    def make_question(self, space: dict[str, Any]) -> dict[str, Any]:
        """A space's question and its answer, read from its facts (choices drawn once, with the game's seed)."""
        facts = [self.pack.facts.get(f) for f in facts_of(space)]
        fact = facts[0]
        if space["ask"] == "choose":
            field = ASKED[fact["kind"]]
            prompt = f"Which term means: {fact['fields']['meaning']}?" if fact["kind"] == "definition" else f"Where is the {fact['fields']['item']} found?"
            return {"prompt": prompt, "choices": self.with_distractors(fact, field), "answer": str(fact["fields"][field])}
        if space["ask"] == "fill":
            value = str(fact["fields"][space["field"]])
            start, end = blank_span(fact["quote"], value)
            return {"before": fact["quote"][:start], "after": fact["quote"][end:], "words": self.with_distractors(fact, space["field"]), "answer": value}
        if space["ask"] == "match":
            meanings = [f["fields"]["meaning"] for f in facts]
            shown = meanings[:]
            self.rng.shuffle(shown)
            return {"terms": [f["fields"]["term"] for f in facts], "meanings": shown, "answer": meanings}
        items = list(fact["fields"]["items"])
        shown = items[:]
        while len(shown) > 1 and shown == items:  # never shown already in order
            self.rng.shuffle(shown)
        return {"sequence": fact["fields"]["sequence"], "items": shown, "answer": items}

    def with_distractors(self, fact: dict[str, Any], field: str) -> list[str]:
        others = same_field_values(self.pack, fact, field)
        picked = self.rng.sample(others, min(len(others), int(self.rules["max_choices"]) - 1)) + [str(fact["fields"][field])]
        return sorted(picked, key=str.lower)

    # ----------------------------------------------------------------------- the race

    def next_space(self) -> int | None:
        """The space ahead of the student's token, or None at Finish."""
        return self.pos["student"] if self.pos["student"] < len(self.track) else None

    def finished(self) -> bool:
        return max(self.pos.values()) >= len(self.track)

    def winner(self) -> str | None:
        """First to Finish; when the rounds run out, whoever is further along."""
        if self.pos["student"] >= len(self.track):
            return "student"
        if self.pos["opponent"] >= len(self.track):
            return "opponent"
        if self.pos["student"] == self.pos["opponent"]:
            return "tie"
        return max(self.pos, key=self.pos.get)

    # ----------------------------------------------------------------------- student

    def answers_for(self, i: int) -> list[Any]:
        """Every answer the student can give on a space (so student_moves lists every legal action)."""
        q, ask = self.questions[i], self.track[i]["ask"]
        if ask == "choose":
            return q["choices"]
        if ask == "fill":
            return q["words"]
        return [list(p) for p in permutations(q["meanings"] if ask == "match" else q["items"])]

    def student_moves(self) -> list[dict[str, Any]]:
        i = self.next_space()
        moves = [] if i is None else [{"type": self.track[i]["ask"], "space": self.track[i]["id"], KEY[self.track[i]["ask"]]: a} for a in self.answers_for(i)]
        return moves + [{"type": "pass"}]

    def reasoning_asked(self, action: dict[str, Any] | None = None) -> bool:
        """CER by difficulty: only on the harder match and order spaces."""
        i = self.next_space()
        return i is not None and self.track[i]["ask"] in HARD

    def apply_student(self, action: dict[str, Any]) -> ExplanationRequest | None:
        if action["type"] == "pass":
            self.log_event("student", "pass", {})
            return None
        if action["type"] not in KEY:
            raise ValueError(f"unknown action type {action['type']!r}; use choose, fill, match, order or pass")
        i = self.next_space()
        if i is None or action.get("space") != self.track[i]["id"]:
            raise ValueError("answer the question on the space ahead of your token")
        space, q = self.track[i], self.questions[i]
        if action["type"] != space["ask"]:
            raise ValueError(f"the space ahead asks you to {space['ask']}, not {action['type']}")
        given = action.get(KEY[space["ask"]])
        if given not in self.answers_for(i):
            raise ValueError(f"that is not an answer this space offers ({KEY[space['ask']]})")
        bonus = self.reasoning_bonus(action)  # first: it may refuse the action

        correct = given == q["answer"]
        if correct:
            self.pos["student"] = min(len(self.track), self.pos["student"] + 1 + bonus)  # a reasoning bonus is an extra step
        else:
            self.owed += int(self.rules["wrong_steps"])
        reasoning = action.get("reasoning") or {}
        self.history.append({"space": space["id"], "ask": space["ask"], "correct": correct})
        self.log_event(
            "student",
            action["type"],
            {
                "space": space["id"],
                "answer": given,
                "correct": correct,
                # What was asked and the right answer, for the instructor dashboard's common wrong answers.
                "prompt": q.get("prompt") or (f"{q['before']}___{q['after']}" if "before" in q else f"{space['ask'].capitalize()}: {space['id']}"),
                "expected": q["answer"],
                "bonus": bonus,
                "reasoning": {k: str(reasoning.get(k, "")) for k in ("claim", "evidence", "reasoning")},
            },
        )
        return fact_request(self.pack, space["id"], facts_of(space), kind=space["ask"], lead=self.lead(space, q, correct))

    @staticmethod
    def lead(space: dict[str, Any], q: dict[str, Any], correct: bool) -> str:
        verdict = "Right!" if correct else "Not quite."
        if space["ask"] == "choose":
            return f"{verdict} The answer is {q['answer']}."
        if space["ask"] == "fill":
            return f"{verdict} The missing words are {q['answer']}."
        if space["ask"] == "match":
            return f"{verdict} " + "; ".join(f"{t}: {m}" for t, m in zip(q["terms"], q["answer"])) + "."
        return f"{verdict} The order is " + ", then ".join(q["answer"]) + "."

    # ----------------------------------------------------------------------- rival

    def rival_steps(self) -> int:
        """This round's steps for the rival: one every rival_pace rounds, plus any owed for a wrong answer."""
        return (1 if self.round % int(self.rules["rival_pace"]) == 0 else 0) + self.owed

    def opponent_moves(self) -> list[dict[str, Any]]:
        steps = self.rival_steps()
        moves = [{"id": f"move:{steps}", "steps": steps, "score": steps}] if steps and not self.finished() else []
        return moves + [{"id": "pass", "score": 0}]

    def apply_opponent_move(self, move_id: str, source: str) -> None:
        if move_id == "pass":
            self.log_event("opponent", "pass", {}, source=source)
            return
        steps = self.rival_steps()
        if move_id != f"move:{steps}" or not steps or self.finished():
            raise ValueError(f"{move_id!r} is not a legal move this turn")
        self.pos["opponent"] = min(len(self.track), self.pos["opponent"] + steps)
        self.owed = 0
        self.log_event("opponent", "move", {"steps": steps, "to": self.pos["opponent"]}, source=source)

    # ----------------------------------------------------------------------- view

    def scores(self) -> dict[str, int]:
        return dict(self.pos)  # spaces moved: the race's score

    def view_state(self) -> dict[str, Any]:
        i = self.next_space()
        zone_of = [self.pack.facts.get(facts_of(s)[0])["concept"] for s in self.track]
        return {
            "track": [{"id": s["id"], "ask": s["ask"], "zone": z, "reasoning": s["ask"] in HARD} for s, z in zip(self.track, zone_of)],
            "zones": [{"id": z, "name": self.pack.concepts[z].get("name", z)} for z in dict.fromkeys(zone_of)],
            "position": dict(self.pos),
            "next": None
            if i is None
            else {
                "space": self.track[i]["id"],
                "ask": self.track[i]["ask"],
                "reasoning": self.track[i]["ask"] in HARD,
                "question": {k: v for k, v in self.questions[i].items() if k != "answer"},  # never its answer
            },
            "rival_next": 0 if self.finished() else self.rival_steps(),
            "history": self.history,
        }


def validate_pack(pack: Any) -> list[str]:
    """Problems only this engine can find: each space's facts fit its question, and the track's length."""
    problems = []
    track = pack.data["track"]
    ids = [s["id"] for s in track]
    if len(ids) != len(set(ids)):
        problems.append("space ids must be unique")
    if not 6 <= len(track) <= 24:
        problems.append(f"the track needs 6 to 24 spaces; has {len(track)}")
    for s in track:
        where = f"track[{s['id']}]"
        unknown = [f for f in facts_of(s) if f not in pack.facts]
        if unknown:
            problems.append(f"{where}: unknown facts {unknown}")
            continue
        facts = [pack.facts.get(f) for f in facts_of(s)]
        need = KINDS.get(s["ask"])
        wrong = [f["id"] for f in facts if need and f["kind"] not in need]
        if wrong:
            problems.append(f"{where}: {s['ask']} spaces need {' or '.join(need)} facts; {wrong} are not")
            continue
        if s["ask"] == "choose" and not same_field_values(pack, facts[0], ASKED[facts[0]["kind"]]):
            problems.append(f"{where}: no other {facts[0]['kind']} fact to draw a wrong choice from")
        if s["ask"] == "fill":
            value = facts[0]["fields"].get(s.get("field", ""))
            if not isinstance(value, str) or blank_span(facts[0]["quote"], value) is None:
                problems.append(f"{where}: field {s.get('field')!r} must be a text field whose value appears in the fact's quote")
            elif not same_field_values(pack, facts[0], s["field"]):
                problems.append(f"{where}: no other {facts[0]['kind']} fact has a {s['field']!r} for the word bank")
        if s["ask"] == "match":
            terms = [f["fields"]["term"] for f in facts]
            if not 2 <= len(facts) <= 4 or len(set(terms)) != len(terms):
                problems.append(f"{where}: a match space needs two to four definition facts with different terms")
        if s["ask"] == "order" and not 2 <= len(facts[0]["fields"]["items"]) <= 5:
            problems.append(f"{where}: an order space needs an ordering of two to five items")
    return problems
