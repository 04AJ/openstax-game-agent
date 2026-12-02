"""Helixle: crack a hidden DNA strand from feedback shown only on complementary strands, and
predict the density-gradient bands of DNA moved from heavy to light nitrogen.

Strand rounds: the student and the rival each have a hidden strand. Each guess is typed in the
strand's direction, and before any feedback the student builds the guess's complementary strand
underneath it (and, from level 2, labels its 5' and 3' ends). The row is checked against the
generated `complementary_strand` adapter (core.calculators). The feedback colors are a game rule
computed on the two complementary strands the adapter gives (the guess's and the hidden
strand's): green for the same base at that position, yellow for a base found elsewhere
(counted), gray otherwise. From level 3 the guess rows fold away, so only labelled
complementary rows stay on the board.

Replication rounds: DNA grown in one nitrogen isotope is moved to the other for a number of
rounds under a named model; the student commits the hybrid fraction (level 4) or the percent of
DNA at each band position (level 5). Every answer comes from the generated `replication_bands`
adapter, and the tube is shown after both players commit.

Levels unlock only on the brief's mastery evidence on fresh cases, never on points. Hidden
strands, which rounds are written 3'->5', the replication cases and the rival's choices are
drawn by the seeded game rng; every complement, color, fraction and band is computed.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from core.calculators import CalculatorError
from core.calculators import run as calculate
from core.engine_base import BaseGame
from core.grounding import ExplanationRequest

ENDS = ("5'", "3'")
DIRECTIONS = ("5'-3'", "3'-5'")
GREEN, YELLOW, GRAY = "green", "yellow", "gray"
PERCENT_STEPS = (0, 25, 50, 75, 100)  # the band percents the student's controls offer
DENOMINATORS = (1, 2, 4, 8, 16)  # the fractions listed as moves; any n/d up to MAX_DENOMINATOR is accepted
MAX_DENOMINATOR = 64
SAMPLE_GUESSES = 4  # typed guesses can be any strand: student_moves lists a few complete examples
SAMPLE_ROWS = 3
MASTERY_TYPES = ("rows", "directions", "translation", "streak")
REVIEW_ORDER = (2, 4, 3, 5)  # after every level is mastered: strand and replication rounds interleaved


@dataclass(frozen=True)
class Subject:
    """What an explanation is about (core.grounding needs an object with an `id`)."""

    id: str


# --------------------------------------------------------------------------- calculators


def complement(sequence: str, direction: str) -> dict[str, Any]:
    """The complementary_strand adapter's result for a strand written in `direction`."""
    return calculate("complementary_strand", {"sequence": sequence, "direction": direction})


def tube(pack_data: dict[str, Any], model: str, rounds: int) -> dict[str, Any]:
    """The replication_bands adapter's tube for this pack's isotopes."""
    iso = pack_data["isotopes"]
    return calculate("replication_bands", {"model": model, "grown_in": iso["grown_in"], "moved_to": iso["moved_to"], "rounds": rounds})


def positions(pack_data: dict[str, Any]) -> list[str]:
    """The three band positions on the tube, heaviest first."""
    iso = pack_data["isotopes"]
    return [iso["grown_in"], "intermediate", iso["moved_to"]]


def ends_of(direction: str) -> list[str]:
    """[left end, right end] of a strand written in `direction`, e.g. "3'-5'" -> ["3'", "5'"]."""
    left, right = direction.split("-")
    return [left, right]


def feedback(guess_complement: str, hidden_complement: str) -> list[str]:
    """The game's color rule, applied to two complementary strands from the calculator:
    green where the bases match at a position, yellow where the base occurs elsewhere in the
    hidden strand's complement (each base marked no more times than it occurs there), else gray."""
    colors = [GRAY] * len(guess_complement)
    unmatched: dict[str, int] = {}
    for i, (g, h) in enumerate(zip(guess_complement, hidden_complement)):
        if g == h:
            colors[i] = GREEN
        else:
            unmatched[h] = unmatched.get(h, 0) + 1
    for i, g in enumerate(guess_complement):
        if colors[i] != GREEN and unmatched.get(g, 0) > 0:
            colors[i] = YELLOW
            unmatched[g] -= 1
    return colors


def answer_of(result: dict[str, Any], ask: str, places: list[str]) -> Any:
    """What a replication round asks, read from the replication_bands result."""
    if ask == "hybrid_fraction":
        return result["hybrid_fraction"]
    return {p: result["dna_percent"].get(p, 0) for p in places}


def _int(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"{what} must be a whole number")
    try:
        number = Fraction(str(value))
    except (ValueError, ZeroDivisionError):
        raise ValueError(f"{what} must be a whole number") from None
    if number.denominator != 1:
        raise ValueError(f"{what} must be a whole number")
    return int(number)


def _end(value: Any) -> str:
    text = str(value).strip().replace("′", "'").replace("’", "'")
    if text in ("5", "3"):
        text += "'"
    if text not in ENDS:
        raise ValueError("each end label must be 5' or 3'")
    return text


class Game(BaseGame):
    ENGINE_ID = "helixle"
    RULES = {
        "rounds": 40,
        "max_guesses": 6,
        "crack_base": 7,
        "round_bonus": 2,
        "row_points": 1,
        "replication_points": 4,
        "rival_accuracy": 0.7,
    }

    # ----------------------------------------------------------------------- setup

    def setup(self) -> None:
        data = self.pack.data
        self.alphabet = list(data["alphabet"])
        self.levels = data["levels"]
        self.points = {"student": 0, "opponent": 0}
        self.level = 1
        self.mastered: set[int] = set()
        self.evidence: dict[int, list[dict[str, Any]]] = {n: [] for n in range(1, len(self.levels) + 1)}
        self.started: dict[int, int] = {n: 0 for n in range(1, len(self.levels) + 1)}
        self.previous_case: dict[int, Any] = {}
        self.direction_offset = self.rng.randrange(2)
        self.review = False
        self.review_index = 0
        self.count = 0
        self.last: dict[str, Any] | None = None
        self.summary = {"rows": 0, "rows_first_try": 0, "translated": 0, "translated_ok": 0, "replication": 0, "replication_right": 0, "strands": 0, "cracked": 0}
        self.puzzle: dict[str, Any] = {}
        self.start_puzzle()

    def level_def(self, n: int | None = None) -> dict[str, Any]:
        return self.levels[(n or self.level) - 1]

    def start_puzzle(self) -> None:
        self.count += 1
        lv = self.level_def()
        k = self.started[self.level]
        self.started[self.level] += 1
        self.puzzle = self.new_strand(lv, k) if lv["kind"] == "strand" else self.new_tube(lv)
        self.log_event("system", "puzzle", {"puzzle": self.puzzle["id"], "level": self.level, "kind": lv["kind"]})

    def random_strand(self, rng: random.Random, length: int) -> str:
        return "".join(rng.choice(self.alphabet) for _ in range(length))

    def new_strand(self, lv: dict[str, Any], k: int) -> dict[str, Any]:
        length = lv["lengths"][k % len(lv["lengths"])]
        directions = lv["directions"]
        direction = directions[(self.direction_offset + k) % len(directions)]  # alternates when there are two
        hidden = self.random_strand(self.rng, length)
        rival_hidden = self.random_strand(self.rng, length)
        mine, theirs = complement(hidden, direction), complement(rival_hidden, direction)
        return {
            "kind": "strand",
            "id": f"strand-{self.count}",
            "number": self.count,
            "level": self.level,
            "length": length,
            "direction": direction,
            "hidden_written": mine["template"]["written"],
            "hidden_complement": mine["complement"]["sequence"],
            "complement_direction": mine["complement"]["direction"],
            "rows": [],
            "pending": None,
            "guesses": 0,
            "cracked": False,
            "done": False,
            "wrong_row": False,
            "violated": False,
            "checked": 0,
            "rival": {
                "hidden_complement": theirs["complement"]["sequence"],
                "options": [list(self.alphabet) for _ in range(length)],
                "rows": [],
                "cracked": False,
                "done": False,
            },
        }

    def new_tube(self, lv: dict[str, Any]) -> dict[str, Any]:
        places = positions(self.pack.data)
        cases = lv["cases"]
        previous = self.previous_case.get(self.level)
        fresh = [c for c in cases if (c["model"], c["rounds"]) != previous] or cases
        case = self.rng.choice(fresh)
        self.previous_case[self.level] = (case["model"], case["rounds"])
        truth = tube(self.pack.data, case["model"], case["rounds"])
        right = answer_of(truth, lv["ask"], places)
        if self.rng.random() < float(self.rules["rival_accuracy"]):
            plan = {"answer": right, "correct": True}
        else:
            plan = {"answer": self.near_miss(lv, case, right, places), "correct": False}
        return {
            "kind": "replication",
            "id": f"tube-{self.count}",
            "number": self.count,
            "level": self.level,
            "model": case["model"],
            "rounds": case["rounds"],
            "ask": lv["ask"],
            "facts": list(case.get("facts") or lv.get("facts") or []),
            "truth": truth,
            "student": None,
            "rival": None,
            "rival_plan": plan,
        }

    def near_miss(self, lv: dict[str, Any], case: dict[str, Any], right: Any, places: list[str]) -> Any:
        """The rival's wrong answer: the calculator's answer for a neighbouring case (one round off, or another model)."""
        others = [(case["model"], case["rounds"] + 1), (case["model"], max(1, case["rounds"] - 1))]
        others += [(m, case["rounds"]) for m in ("semi-conservative", "conservative") if m != case["model"]]
        for model, rounds in others:
            answer = answer_of(tube(self.pack.data, model, rounds), lv["ask"], places)
            if answer != right:
                return answer
        return right

    # ----------------------------------------------------------------------- student moves

    def student_moves(self) -> list[dict[str, Any]]:
        p = self.puzzle
        lv = self.level_def(p["level"])
        moves: list[dict[str, Any]] = []
        if p["kind"] == "strand" and not p["done"]:
            rng = random.Random(f"{self.seed}:{p['id']}:{len(p['rows'])}:{(p['pending'] or {}).get('tries', 0)}")
            if p["pending"] is None:
                for _ in range(SAMPLE_GUESSES):
                    move = {"type": "guess", "guess": self.random_strand(rng, p["length"]), "row": self.random_strand(rng, p["length"])}
                    if lv["ends"] != "given":
                        move["ends"] = [rng.choice(ENDS), rng.choice(ENDS)]
                    moves.append(move)
            else:
                for _ in range(SAMPLE_ROWS):
                    move = {"type": "fix", "row": self.random_strand(rng, p["length"])}
                    if lv["ends"] != "given":
                        move["ends"] = [rng.choice(ENDS), rng.choice(ENDS)]
                    moves.append(move)
                moves.append({"type": "show_row"})
        elif p["kind"] == "replication" and p["student"] is None:
            if p["ask"] == "hybrid_fraction":
                moves += [{"type": "commit", "numerator": n, "denominator": d} for d in DENOMINATORS for n in range(d + 1)]
            else:
                a, b, c = positions(self.pack.data)
                moves += [
                    {"type": "tube", "percents": {a: x, b: y, c: 100 - x - y}}
                    for x in PERCENT_STEPS
                    for y in PERCENT_STEPS
                    if x + y <= 100
                ]
        moves += [{"type": "open_level", "level": n} for n in range(1, len(self.levels) + 1) if n != self.level]
        return moves + [{"type": "pass"}]

    def apply_student(self, action: dict[str, Any]) -> ExplanationRequest | None:
        kind = action["type"]
        if kind == "pass":
            self.log_event("student", "pass", {"puzzle": self.puzzle["id"]})
            return None
        if kind == "open_level":
            return self.open_level(action)
        handlers = {"guess": self.guess, "fix": self.fix, "show_row": self.show_row, "commit": self.commit, "tube": self.commit_tube}
        if kind not in handlers:
            raise ValueError(f"unknown action type {kind!r}; use guess, fix, show_row, commit, tube, open_level or pass")
        return handlers[kind](action)

    # ----------------------------------------------------------------------- strand rounds

    def strand_text(self, value: Any, length: int, what: str) -> str:
        if not isinstance(value, str):
            raise ValueError(f"{what} must be a string of {length} bases")
        text = "".join(value.split()).upper()
        if len(text) != length or any(b not in self.alphabet for b in text):
            raise ValueError(f"{what} must be {length} bases, each one of {', '.join(self.alphabet)}")
        return text

    def read_ends(self, action: dict[str, Any], lv: dict[str, Any]) -> list[str] | None:
        if lv["ends"] == "given":
            return None
        ends = action.get("ends")
        if not isinstance(ends, list) or len(ends) != 2:
            raise ValueError("label both ends of the row: ends is [left end, right end], each 5' or 3'")
        return [_end(e) for e in ends]

    def active_strand(self, pending: bool) -> dict[str, Any]:
        p = self.puzzle
        if p["kind"] != "strand" or p["done"]:
            raise ValueError("this round is not a strand round")
        if pending and p["pending"] is None:
            raise ValueError("there is no row to fix: type a guess and build its row")
        if not pending and p["pending"] is not None:
            raise ValueError("fix the row under your last guess first (or show the row)")
        return p

    def check_row(self, p: dict[str, Any], lv: dict[str, Any], guess: str, row: str, ends: list[str] | None) -> tuple[dict[str, Any], bool, dict[str, Any] | None, bool]:
        """The calculator's complement of the guess, whether the student's row matches it, the
        first mispaired position, and whether the end labels are wrong."""
        result = complement(guess, p["direction"])
        c = result["complement"]
        mismatch = None
        for i, (mine, right) in enumerate(zip(row, c["sequence"])):
            if mine != right:
                mismatch = {"position": i + 1, "base": result["pairs"][i][0], "pairs_with": result["pairs"][i][1]}
                break
        ends_wrong = ends is not None and ends != ends_of(c["direction"])
        return result, mismatch is None and not ends_wrong, mismatch, ends_wrong

    def guess(self, action: dict[str, Any]) -> ExplanationRequest:
        p = self.active_strand(pending=False)
        lv = self.level_def(p["level"])
        guess = self.strand_text(action.get("guess"), p["length"], "guess")
        row = self.strand_text(action.get("row"), p["length"], "row")
        ends = self.read_ends(action, lv)
        result, correct, mismatch, ends_wrong = self.check_row(p, lv, guess, row, ends)
        c = result["complement"]
        violation = self.translation_violation(p, c["sequence"]) if lv.get("fold") and p["rows"] else None

        p["guesses"] += 1
        self.summary["rows"] += 1
        self.summary["rows_first_try"] += int(correct)
        if lv.get("fold") and p["rows"]:
            p["checked"] += 1
            self.summary["translated"] += 1
            self.summary["translated_ok"] += int(violation is None)
            p["violated"] = p["violated"] or violation is not None
        p["wrong_row"] = p["wrong_row"] or not correct
        entry = {
            "guess": guess,
            "guess_ends": ends_of(p["direction"]),
            "row": row,
            "row_ends": ends or ends_of(c["direction"]),
            "first_try": correct,
            "how": "first",
            "complement": None,
            "complement_ends": None,
            "colors": None,
            "violation": violation,
        }
        p["rows"].append(entry)
        self.note_row(p, correct, set(c["sequence"]) == set(self.alphabet))
        if correct:
            self.points["student"] += int(self.rules["row_points"])
            self.resolve(p, entry, c)
        elif lv["retry"] == "show":
            entry["how"] = "shown"
            self.resolve(p, entry, c)
        else:
            p["pending"] = {"tries": 1, "mismatch": mismatch, "ends_wrong": ends_wrong, "last_row": row, "last_ends": ends}
        self.log_event("student", "guess", {"puzzle": p["id"], "level": p["level"], "guess": guess, "row": row, "ends": ends, "correct": correct, "translation_ok": violation is None})
        return self.row_explanation(p, lv, result, correct, mismatch, ends_wrong, shown=entry["how"] == "shown", violation=violation)

    def fix(self, action: dict[str, Any]) -> ExplanationRequest:
        p = self.active_strand(pending=True)
        lv = self.level_def(p["level"])
        row = self.strand_text(action.get("row"), p["length"], "row")
        ends = self.read_ends(action, lv)
        entry = p["rows"][-1]
        result, correct, mismatch, ends_wrong = self.check_row(p, lv, entry["guess"], row, ends)
        if correct:
            entry["how"] = "fixed"
            self.resolve(p, entry, result["complement"])
        else:
            p["pending"] = {"tries": p["pending"]["tries"] + 1, "mismatch": mismatch, "ends_wrong": ends_wrong, "last_row": row, "last_ends": ends}
        self.log_event("student", "fix", {"puzzle": p["id"], "row": row, "ends": ends, "correct": correct})
        return self.row_explanation(p, lv, result, correct, mismatch, ends_wrong, shown=False, violation=None)

    def show_row(self, action: dict[str, Any]) -> ExplanationRequest:
        p = self.active_strand(pending=True)
        lv = self.level_def(p["level"])
        entry = p["rows"][-1]
        result = complement(entry["guess"], p["direction"])
        entry["how"] = "shown"
        self.resolve(p, entry, result["complement"])
        self.log_event("student", "show_row", {"puzzle": p["id"]})
        return self.row_explanation(p, lv, result, False, None, False, shown=True, violation=None)

    def resolve(self, p: dict[str, Any], entry: dict[str, Any], c: dict[str, Any]) -> None:
        """The row is settled: show the calculator's complement with the feedback colors."""
        entry["complement"] = c["sequence"]
        entry["complement_ends"] = ends_of(c["direction"])
        entry["colors"] = feedback(c["sequence"], p["hidden_complement"])
        p["pending"] = None
        if all(col == GREEN for col in entry["colors"]):
            p["cracked"] = p["done"] = True
            self.points["student"] += int(self.rules["crack_base"]) - p["guesses"]
        elif p["guesses"] >= int(self.rules["max_guesses"]):
            p["done"] = True

    def translation_violation(self, p: dict[str, Any], new: str) -> dict[str, Any] | None:
        """The first earlier feedback this guess ignores, judged on its complement: a green base
        not kept at its position, or a base used more times than the gray marks allow."""
        for k, r in enumerate(p["rows"]):
            if r["colors"] is None:
                continue
            for i, col in enumerate(r["colors"]):
                if col == GREEN and new[i] != r["complement"][i]:
                    return {"row": k + 1, "position": i + 1, "kind": "green", "base": r["complement"][i], "strand_base": r["guess"][i]}
            for i, col in enumerate(r["colors"]):
                base = r["complement"][i]
                if col == GRAY:
                    cap = sum(1 for j, b in enumerate(r["complement"]) if b == base and r["colors"][j] != GRAY)
                    if new.count(base) > cap:
                        return {"row": k + 1, "position": i + 1, "kind": "gray", "base": base, "cap": cap, "strand_base": r["guess"][i]}
        return None

    def row_explanation(
        self,
        p: dict[str, Any],
        lv: dict[str, Any],
        result: dict[str, Any],
        correct: bool,
        mismatch: dict[str, Any] | None,
        ends_wrong: bool,
        shown: bool,
        violation: dict[str, Any] | None,
    ) -> ExplanationRequest:
        c = result["complement"]
        note = ""
        if violation is not None and violation["kind"] == "green":
            note = f" This guess ignores row {violation['row']}, where position {violation['position']} was green, so the hidden strand has the base that pairs with {violation['base']} there."
        elif violation is not None:
            note = f" This guess ignores row {violation['row']}, where {violation['base']} was gray, so the hidden strand's complement has no more {violation['base']} than that row marked."
        if correct or shown:
            # Folded levels never repeat the guess itself: only its complementary row.
            facts = {"complement": c} if lv.get("fold") else result
            verdict = "Right." if correct else "Not quite." if lv["retry"] == "show" else "Here is the row."
            lead = (
                f"{verdict} Each base pairs with its partner and the new strand runs the opposite way, so the row reads {c['written']}."
                f"{' The two strands run in opposite directions, so the end under the guess end marked 5′ is a 3′ end.' if shown and not lv.get('fold') else ''}{note}"
            )
            claims = [{"field": "complement.written", "value": c["written"]}]
            required: tuple[str, ...] = ("complement.written",)
        elif mismatch is not None:
            facts = {"mismatch": mismatch}
            lead = f"Not yet. Look at position {mismatch['position']} of the row. In base pairing, {mismatch['base']} pairs with {mismatch['pairs_with']}. Fix the row and check again.{note}"
            claims = [{"field": "mismatch.pairs_with", "value": mismatch["pairs_with"]}]
            required = ("mismatch.pairs_with",)
        else:
            facts = {"complement": {"direction": c["direction"]}}
            lead = f"Not yet. The bases are right, but check the end labels. The two strands run in opposite directions, so the row runs {c['direction']}.{note}"
            claims = [{"field": "complement.direction", "value": c["direction"]}]
            required = ("complement.direction",)
        return self.explanation("row", p["id"], facts, lv, list(lv.get("facts", [])), lead, claims, required)

    def note_row(self, p: dict[str, Any], correct: bool, all_bases: bool) -> None:
        n = p["level"]
        if self.level_def(n)["mastery"]["type"] == "rows":
            self.evidence[n].append({"case": p["id"], "ok": correct, "all_bases": all_bases})
            self.check_mastery(n)

    # ----------------------------------------------------------------------- replication rounds

    def active_tube(self, ask: str) -> dict[str, Any]:
        p = self.puzzle
        if p["kind"] != "replication" or p["student"] is not None:
            raise ValueError("there is no tube waiting for your prediction")
        if p["ask"] != ask:
            raise ValueError(f"this round asks for {'the hybrid fraction (commit)' if p['ask'] == 'hybrid_fraction' else 'the bands (tube)'}")
        return p

    def commit(self, action: dict[str, Any]) -> ExplanationRequest:
        p = self.active_tube("hybrid_fraction")
        n = _int(action.get("numerator"), "numerator")
        d = _int(action.get("denominator"), "denominator")
        if not (1 <= d <= MAX_DENOMINATOR and 0 <= n <= d):
            raise ValueError(f"the fraction must be between 0 and 1, with a denominator from 1 to {MAX_DENOMINATOR}")
        bonus = self.reasoning_bonus(action)  # first change: it may refuse the action
        truth = p["truth"]
        correct = Fraction(n, d) == Fraction(truth["hybrid_fraction"])
        return self.settle_tube(p, f"{n}/{d}", correct, bonus, action)

    def commit_tube(self, action: dict[str, Any]) -> ExplanationRequest:
        p = self.active_tube("band_percent")
        places = positions(self.pack.data)
        given = action.get("percents")
        if not isinstance(given, dict) or set(given) - set(places):
            raise ValueError(f"percents maps band positions ({', '.join(places)}) to the percent of DNA there")
        percents = {}
        for place in places:
            value = given.get(place, 0)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
                raise ValueError("each band's percent must be a number from 0 to 100")
            percents[place] = value
        if sum(percents.values()) != 100:
            raise ValueError("the percents of DNA in the bands must add up to 100")
        bonus = self.reasoning_bonus(action)
        truth = answer_of(p["truth"], "band_percent", places)
        correct = all(Fraction(str(percents[k])) == Fraction(str(truth[k])) for k in places)
        return self.settle_tube(p, percents, correct, bonus, action)

    def settle_tube(self, p: dict[str, Any], answer: Any, correct: bool, bonus: int, action: dict[str, Any]) -> ExplanationRequest:
        p["student"] = {"answer": answer, "correct": correct}
        self.points["student"] += (int(self.rules["replication_points"]) if correct else 0) + bonus
        self.summary["replication"] += 1
        self.summary["replication_right"] += int(correct)
        n = p["level"]
        if self.level_def(n)["mastery"]["type"] == "streak":
            self.evidence[n].append({"case": [p["model"], p["rounds"]], "rounds": p["rounds"], "ok": correct})
            self.check_mastery(n)
        reasoning = action.get("reasoning") or {}
        self.log_event(
            "student",
            "commit" if p["ask"] == "hybrid_fraction" else "tube",
            {"puzzle": p["id"], "answer": answer, "correct": correct, "bonus": bonus, "reasoning": {k: str(reasoning.get(k, "")) for k in ("claim", "evidence", "reasoning")}},
        )
        return self.tube_explanation(p, correct)

    def tube_explanation(self, p: dict[str, Any], correct: bool) -> ExplanationRequest:
        lv = self.level_def(p["level"])
        truth = p["truth"]
        moved_to = self.pack.data["isotopes"]["moved_to"]
        verdict = "Right." if correct else "Not quite."
        count = truth["band_count"]
        bands = f"{count} band{'' if count == 1 else 's'}"
        rounds = f"{p['rounds']} round{'' if p['rounds'] == 1 else 's'}"
        fraction = truth["hybrid_fraction"]
        whole = {"1": " (all of it)", "0": " (none of it)"}.get(fraction, "")
        if p["ask"] == "hybrid_fraction":
            lead = f"{verdict} After {rounds} of {p['model']} replication in {moved_to}, the tube has {bands}, and the hybrid fraction of the DNA is {fraction}{whole}."
            if p["model"] == "semi-conservative":
                lead += " Each old strand stays paired with one new strand, so the two original heavy strands are always in exactly two hybrid molecules while the number of molecules doubles each round."
            claims = [{"field": "hybrid_fraction", "value": truth["hybrid_fraction"]}, {"field": "band_count", "value": count}]
            required: tuple[str, ...] = ("hybrid_fraction",)
        else:
            where = ", ".join(f"{v}% at the {k} position" for k, v in truth["dna_percent"].items())
            lead = f"{verdict} Under the {p['model']} model, after {rounds} in {moved_to} the tube has {bands}, {where}."
            claims = [{"field": "band_count", "value": count}, {"field": "dna_percent", "value": truth["dna_percent"]}]
            required = ("band_count", "dna_percent")
        return self.explanation("replication", p["id"], truth, lv, p["facts"], lead, claims, required)

    # ----------------------------------------------------------------------- explanations

    def explanation(
        self,
        kind: str,
        subject: str,
        facts: dict[str, Any],
        lv: dict[str, Any],
        fact_ids: list[str],
        lead: str,
        claims: list[dict[str, Any]],
        required: tuple[str, ...],
    ) -> ExplanationRequest:
        """A calculator explanation (as Punnett Duel builds one) that also quotes the level's textbook facts."""
        book = self.pack.facts
        quoted = [book.get(f) for f in fact_ids]
        quotes = " ".join(f"The textbook says “{f['quote'].rstrip('.')}.”" for f in quoted)
        citations = list(dict.fromkeys([f["passage"] for f in quoted] + list(lv["passages"])))
        concepts = list(dict.fromkeys([lv["concept"]] + [f["concept"] for f in quoted]))
        return ExplanationRequest(
            kind=kind,
            habitat=Subject(subject),
            facts=facts,
            allowed=self.pack.allowed_passages(concepts=concepts, passages=citations),
            template={
                "habitat": subject,
                "text": f"{lead} {quotes}".strip(),
                "citations": citations,
                "claims": claims + [{"fact": f["id"]} for f in quoted],
            },
            required_claims=required,
            textbook_facts=frozenset(fact_ids),
        )

    # ----------------------------------------------------------------------- levels

    def unlocked(self) -> int:
        n = 1
        while n in self.mastered and n < len(self.levels):
            n += 1
        return n

    def streak(self, n: int) -> int:
        """How many pieces of the level's evidence in a row are good, counting back from the latest."""
        m = self.level_def(n)["mastery"]
        run = 0
        for e in reversed(self.evidence[n]):
            if not e["ok"]:
                break
            if m["type"] == "translation" and e.get("checked", 1) == 0:
                continue
            run += 1
        return run

    def check_mastery(self, n: int) -> None:
        if n in self.mastered:
            return
        m = self.level_def(n)["mastery"]
        ev = self.evidence[n]
        done = False
        if m["type"] == "rows":
            recent = ev[-m["rows"]:]
            done = (
                len(recent) == m["rows"]
                and all(e["ok"] for e in recent)
                and len({e["case"] for e in recent}) >= m["strands"]
                and (not m.get("all_bases") or any(e["all_bases"] for e in recent))
            )
        elif m["type"] == "directions":
            run = []
            for e in reversed(ev):
                if not e["ok"]:
                    break
                run.append(e)
            needed = set(self.level_def(n)["directions"])
            done = len(run) >= m["strands"] and {e["direction"] for e in run} >= needed
        elif m["type"] == "translation":
            done = self.streak(n) >= m["strands"]
        elif m["type"] == "streak":
            recent = ev[-m["count"]:]
            keys = {tuple(e["case"]) for e in recent}
            done = len(recent) == m["count"] and all(e["ok"] for e in recent) and len(keys) == len(recent)
            if done and "min_rounds" in m:
                done = max(e["rounds"] for e in recent) >= m["min_rounds"]
            if done and "include" in m:
                done = (m["include"]["model"], m["include"]["rounds"]) in keys
        if done:
            self.mastered.add(n)
            self.log_event("system", "mastered", {"level": n, "id": self.level_def(n)["id"]})

    def next_level(self) -> int:
        count = len(self.levels)
        for n in list(range(self.level + 1, count + 1)) + list(range(1, count + 1)):
            if n not in self.mastered:
                return n
        self.review = True
        order = [n for n in REVIEW_ORDER if n <= count] or list(range(1, count + 1))
        self.review_index += 1
        return order[self.review_index % len(order)]

    def open_level(self, action: dict[str, Any]) -> None:
        n = _int(action.get("level"), "level")
        if not 1 <= n <= len(self.levels) or n == self.level:
            raise ValueError(f"open a level from 1 to {len(self.levels)} other than the current one")
        self.finish(abandoned=True)
        self.review = False
        self.level = n
        self.log_event("student", "open_level", {"level": n, "mastered": sorted(self.mastered)})
        self.start_puzzle()
        return None

    # ----------------------------------------------------------------------- finishing a round

    def finish(self, abandoned: bool = False) -> None:
        """Close the current strand or tube: points, the round bonus, evidence, and what to show."""
        p = self.puzzle
        n = p["level"]
        mtype = self.level_def(n)["mastery"]["type"]
        if p["kind"] == "strand":
            r = p["rival"]
            bonus = None
            if not abandoned:
                mine = p["guesses"] if p["cracked"] else None
                theirs = len(r["rows"]) if r["cracked"] else None
                if mine is not None and (theirs is None or mine < theirs):
                    bonus = "student"
                elif theirs is not None and (mine is None or theirs < mine):
                    bonus = "opponent"
                if bonus:
                    self.points[bonus] += int(self.rules["round_bonus"])
                self.summary["strands"] += 1
                self.summary["cracked"] += int(p["cracked"])
            if p["rows"] and (not abandoned or p["wrong_row"] or p["violated"]):
                if mtype == "directions":
                    self.evidence[n].append({"case": p["id"], "direction": p["direction"], "ok": not p["wrong_row"]})
                elif mtype == "translation":
                    self.evidence[n].append({"case": p["id"], "ok": not (p["wrong_row"] or p["violated"]), "checked": p["checked"]})
                self.check_mastery(n)
            self.last = {
                "kind": "strand",
                "id": p["id"],
                "level": n,
                "abandoned": abandoned,
                "hidden": p["hidden_written"],
                "cracked": p["cracked"],
                "guesses": p["guesses"],
                "rival_guesses": len(r["rows"]),
                "rival_cracked": r["cracked"],
                "bonus": bonus,
            }
        else:
            self.last = {
                "kind": "replication",
                "id": p["id"],
                "level": n,
                "abandoned": abandoned,
                "model": p["model"],
                "rounds": p["rounds"],
                "ask": p["ask"],
                "answer": (p["student"] or {}).get("answer"),
                "correct": (p["student"] or {}).get("correct"),
                "rival_answer": (p["rival"] or {}).get("answer"),
                "rival_correct": (p["rival"] or {}).get("correct"),
                "tube": None if abandoned else {k: p["truth"][k] for k in ("band_count", "dna_percent", "hybrid_fraction")},
            }
        self.log_event("system", "finish", {"puzzle": p["id"], "abandoned": abandoned})

    def end_round(self) -> None:
        p = self.puzzle
        if p["kind"] == "strand" and p["done"]:
            while not p["rival"]["done"]:
                self.rival_guess("rules")
        elif p["kind"] == "replication" and p["student"] is not None:
            if p["rival"] is None:
                self.rival_commit("rules")
        else:
            return
        self.finish()
        if self.review or self.level in self.mastered:
            self.level = self.next_level()
        self.start_puzzle()

    # ----------------------------------------------------------------------- rival

    def opponent_moves(self) -> list[dict[str, Any]]:
        p = self.puzzle
        moves = []
        if p["kind"] == "strand" and not p["rival"]["done"]:
            moves.append({"id": "guess", "score": 1})
        elif p["kind"] == "replication" and p["rival"] is None:
            moves.append({"id": "commit", "score": 1})
        return moves + [{"id": "pass"}]

    def apply_opponent_move(self, move_id: str, source: str) -> None:
        if move_id == "pass":
            self.log_event("opponent", "pass", {}, source=source)
        elif move_id in [m["id"] for m in self.opponent_moves()]:
            (self.rival_guess if move_id == "guess" else self.rival_commit)(source)
        else:
            raise ValueError(f"{move_id!r} is not a legal move this turn")

    def rival_guess(self, source: str) -> None:
        """The rival guesses a strand that fits its feedback so far, translated back from the complement."""
        p = self.puzzle
        r = p["rival"]
        wanted = "".join(self.rng.choice(options) for options in r["options"])  # a complement that fits
        strand = complement(wanted, p["complement_direction"])["complement"]["sequence"]
        made = complement(strand, p["direction"])["complement"]["sequence"]
        colors = feedback(made, r["hidden_complement"])
        for i, col in enumerate(colors):
            if col == GREEN:
                r["options"][i] = [made[i]]
            elif made[i] in r["options"][i] and len(r["options"][i]) > 1:
                r["options"][i].remove(made[i])
        r["rows"].append(colors)
        if all(col == GREEN for col in colors):
            r["cracked"] = r["done"] = True
            self.points["opponent"] += int(self.rules["crack_base"]) - len(r["rows"])
        elif len(r["rows"]) >= int(self.rules["max_guesses"]):
            r["done"] = True
        self.log_event("opponent", "guess", {"puzzle": p["id"], "colors": colors, "cracked": r["cracked"]}, source=source)

    def rival_commit(self, source: str) -> None:
        p = self.puzzle
        p["rival"] = dict(p["rival_plan"])
        if p["rival"]["correct"]:
            self.points["opponent"] += int(self.rules["replication_points"])
        self.log_event("opponent", "commit", {"puzzle": p["id"]}, source=source)

    # ----------------------------------------------------------------------- view

    def scores(self) -> dict[str, int]:
        return dict(self.points)

    def tracker(self, p: dict[str, Any]) -> dict[str, str | None]:
        """For each complement base, the best color it has had on this strand's rows."""
        rank = {GRAY: 1, YELLOW: 2, GREEN: 3}
        best: dict[str, str | None] = {b: None for b in self.alphabet}
        for r in p["rows"]:
            for base, col in zip(r["complement"] or "", r["colors"] or []):
                if best[base] is None or rank[col] > rank[best[base]]:
                    best[base] = col
        return best

    def puzzle_view(self) -> dict[str, Any]:
        p = self.puzzle
        lv = self.level_def(p["level"])
        if p["kind"] == "replication":
            iso = self.pack.data["isotopes"]
            return {
                "kind": "replication",
                "id": p["id"],
                "number": p["number"],
                "model": p["model"],
                "rounds": p["rounds"],
                "grown_in": iso["grown_in"],
                "moved_to": iso["moved_to"],
                "ask": p["ask"],
                "positions": positions(self.pack.data),
            }
        fold = bool(lv.get("fold"))
        latest = p["rows"][-1]["violation"] if p["rows"] else None  # unfold the row the latest guess ignored
        unfold = latest["row"] - 1 if latest else None
        rows = []
        for k, r in enumerate(p["rows"]):
            open_row = not fold or r["colors"] is None or k == unfold
            rows.append({
                "guess": r["guess"] if open_row else None,
                "guess_ends": r["guess_ends"],
                "first_try": r["first_try"],
                "how": r["how"],
                "complement": r["complement"],
                "complement_ends": r["complement_ends"],
                "colors": r["colors"],
                "violation": r["violation"],
            })
        pending = p["pending"]
        return {
            "kind": "strand",
            "id": p["id"],
            "number": p["number"],
            "length": p["length"],
            "direction": p["direction"],
            "given_ends": ends_of(p["complement_direction"]) if lv["ends"] == "given" else None,
            "fold": fold,
            "retry": lv["retry"],
            "rows": rows,
            "pending": None if pending is None else {k: pending[k] for k in ("tries", "mismatch", "ends_wrong", "last_row", "last_ends")},
            "guesses": p["guesses"],
            "tracker": self.tracker(p),
            "rival": {"rows": list(p["rival"]["rows"]), "cracked": p["rival"]["cracked"], "done": p["rival"]["done"]},
        }

    def view_state(self) -> dict[str, Any]:
        unlocked = self.unlocked()
        lv = self.level_def()
        return {
            "level": {"number": self.level, "id": lv["id"], "name": lv["name"], "goal": lv["goal"], "kind": lv["kind"], "opened": self.level > unlocked and not self.review, "review": self.review},
            "levels": [
                {
                    "number": n,
                    "id": l["id"],
                    "name": l["name"],
                    "kind": l["kind"],
                    "mastered": n in self.mastered,
                    "unlocked": n <= unlocked or n in self.mastered,
                    "streak": self.streak(n),
                    "needed": l["mastery"].get("rows") or l["mastery"].get("strands") or l["mastery"].get("count") or 1,
                }
                for n, l in enumerate(self.levels, 1)
            ],
            "alphabet": list(self.alphabet),
            "max_guesses": int(self.rules["max_guesses"]),
            "puzzle": self.puzzle_view(),
            "last": self.last,
            "summary": dict(self.summary),
        }


# --------------------------------------------------------------------------- the pack


def validate_pack(pack: Any) -> list[str]:
    """Problems only this engine can find: the levels' settings, their concepts' adapters, and
    whether every strand and replication case computes."""
    problems: list[str] = []
    data = pack.data
    alphabet = data["alphabet"]
    if len(set(alphabet)) != len(alphabet) or not all(isinstance(b, str) and len(b) == 1 and b.isupper() for b in alphabet):
        problems.append("alphabet must list distinct single capital letters")
        return problems
    places = positions(data)
    ids = [lv["id"] for lv in data["levels"]]
    if len(ids) != len(set(ids)):
        problems.append("level ids must be unique")
    adapters = {"strand": "complementary_strand", "replication": "replication_bands"}
    for i, lv in enumerate(data["levels"], 1):
        where = f"levels[{i}]({lv['id']})"
        concept = pack.concepts.get(lv["concept"])
        if concept is None or concept.get("adapter") != adapters[lv["kind"]]:
            problems.append(f"{where}: concept {lv['concept']!r} must use the {adapters[lv['kind']]} adapter")
            continue
        missing = [p for p in lv["passages"] if p not in concept["passages"]]
        if missing:
            problems.append(f"{where}: passages {missing} are not passages of concept {lv['concept']!r}")
        mastery = lv["mastery"]
        if mastery.get("type") not in MASTERY_TYPES:
            problems.append(f"{where}: mastery type must be one of {list(MASTERY_TYPES)}")
        try:
            if lv["kind"] == "strand":
                problems += _strand_level_problems(where, lv, alphabet)
            else:
                problems += _tube_level_problems(where, lv, data, places)
        except CalculatorError as err:
            problems.append(f"{where}: {err}")
    return problems


def _strand_level_problems(where: str, lv: dict[str, Any], alphabet: list[str]) -> list[str]:
    problems = []
    if lv["mastery"]["type"] not in ("rows", "directions", "translation"):
        problems.append(f"{where}: a strand level's mastery is rows, directions or translation")
    if any(not 4 <= n <= 16 for n in lv["lengths"]):
        problems.append(f"{where}: strand lengths must be from 4 to 16 bases")
    if lv["ends"] == "given" and len(set(lv["directions"])) > 1:
        problems.append(f"{where}: given end labels need one direction")
    for direction in lv["directions"]:
        result = complement("".join(alphabet), direction)
        c = result["complement"]
        if sorted(c["sequence"]) != sorted(alphabet):
            problems.append(f"{where}: the calculator pairs {alphabet} into {list(c['sequence'])}, not into the alphabet")
        if c["direction"] == direction or c["direction"] not in DIRECTIONS:
            problems.append(f"{where}: the complement of a {direction} strand must run the other way")
    return problems


def _tube_level_problems(where: str, lv: dict[str, Any], data: dict[str, Any], places: list[str]) -> list[str]:
    problems = []
    if lv["mastery"]["type"] != "streak":
        problems.append(f"{where}: a replication level's mastery is a streak")
    keys = {(c["model"], c["rounds"]) for c in lv["cases"]}
    if len(keys) < 2:
        problems.append(f"{where}: needs at least two different cases so a fresh one can follow each answer")
    include = lv["mastery"].get("include")
    if include and (include["model"], include["rounds"]) not in keys:
        problems.append(f"{where}: mastery includes {include}, which is not one of the level's cases")
    min_rounds = lv["mastery"].get("min_rounds")
    if min_rounds and not any(c["rounds"] >= min_rounds for c in lv["cases"]):
        problems.append(f"{where}: no case has {min_rounds} or more rounds")
    for c in lv["cases"]:
        result = tube(data, c["model"], c["rounds"])
        if lv["ask"] == "band_percent":
            outside = [b for b in result["dna_percent"] if b not in places]
            if outside:
                problems.append(f"{where}: {c['model']} after {c['rounds']} rounds has bands {outside} outside the three tube positions")
            elif any(Fraction(str(v)) % 25 for v in result["dna_percent"].values()):
                problems.append(f"{where}: {c['model']} after {c['rounds']} rounds has band percents the controls can't enter")
        elif Fraction(result["hybrid_fraction"]).denominator > MAX_DENOMINATOR:
            problems.append(f"{where}: the hybrid fraction after {c['rounds']} rounds needs a denominator above {MAX_DENOMINATOR}")
    return problems
