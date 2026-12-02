"""Hex Settlers: settle a hex island by predicting the offspring of crosses.

The student and a rival settle an island of glimmerbacks. The island is split into regions, one
per inheritance pattern of section 12.2, and each region's gene follows that pattern. Every open
hex is a habitat that accepts one phenotype (and, for an X-linked gene, sometimes one sex).

On a turn the student does one of three things:

  breed       pick two of their own colonies (of known genotype) and an open hex next to one of
              them, place each parent's gametes on the Punnett square's edges, fill in every box
              (marking boxes that are never born in a region with a lethal allele), and give the
              chance that one offspring has the hex's phenotype as n/d. The square and the chance
              are graded against core.genetics before anything is sampled. Both right and the
              chance above zero: a founder, drawn only from offspring with that phenotype, settles
              the hex (+settle_points). Either wrong: the hex stays open and the rival gets
              +wrong_points (and contests that hex).
  test_cross  pick a colony whose genotype is hidden ('?'), its partner from a pen of three
              testers, and the chance of offspring with the other phenotype if the colony is
              homozygous and if it is heterozygous. Graded against the test_cross calculator,
              then a litter is drawn and the colony's genotype is revealed. Costs test_cost.
  pass

Levels run in order (the pack's levels, each in one region); the next level opens only when the
student's streak of correct commits on fresh crosses (a cross whose answer they haven't seen in
this level, never the level's first, worked-example cross) reaches the level's target and meets
its evidence needs. A wrong commit resets the streak. Points never open a level.

The rival settles the hex the student just mispredicted, and otherwise one open hex every
rival_pace rounds, scoring hex_points once for each hex it settles. It never leaves the student's
current region with reserve or fewer open hexes, nor takes a hex the student can reach while they
can reach only reserve or fewer there. Hexes score once, when they are settled (no income per
round), so one slow start doesn't decide the game. The student is never locked out: if, at the end
of a round, no pair of their colonies in the current region can reach an open hex, the oldest
settled hex next to such a pair (the rival's first) becomes open land again. After the last round
the higher score wins.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from core.engine_base import BaseGame
from core.genetics import ADAPTERS, GeneticsError, load_gene, run
from core.grounding import ExplanationRequest

NOT_BORN = "x:"  # a box marked as an offspring that is never born: "x:" + its genotype
LISTED_CHANCES = ("0", "1/4", "1/2", "3/4", "1")  # chances student_moves lists; any n/d is accepted
LISTED_TEST = ("0", "1/2", "1")
MAX_DENOMINATOR = 12
LITTER = 12  # offspring drawn after a test cross
CER_MODES = ("none", "end", "each")
NEEDS = {  # evidence a level's streak must include (pack levels name them)
    "mixed_chance": "a cross whose chance is between 0 and 1",
    "het_by_het": "a cross of two heterozygous parents",
    "unlike_homozygotes": "a cross of two homozygous parents with different alleles",
    "four_genotypes": "a square with four different genotypes",
    "two_phenotypes": "hexes that ask for two different phenotypes",
    "reciprocal": "a cross in which the mother shows the recessive trait, and one in which the father does",
}


@dataclass(frozen=True)
class Subject:
    """What an explanation is about (core.grounding needs an object with an `id`)."""

    id: str


def adapter_for(gene: dict[str, Any]) -> str:
    """The core.genetics cross adapter for a gene's inheritance pattern."""
    for adapter in ADAPTERS.values():
        if adapter.operation == "cross" and gene["pattern"] in adapter.patterns:
            return adapter.name
    raise GeneticsError(f"no cross adapter handles {gene['pattern']!r} genes")


def neighbours(index: int, cols: int, count: int) -> list[int]:
    """The cells next to cell `index` on a hex grid laid out row by row, odd rows shifted right."""
    col, row = index % cols, index // cols
    deltas = ((-1, 0), (1, 0), (-1, -1), (0, -1), (-1, 1), (0, 1)) if row % 2 == 0 else ((-1, 0), (1, 0), (0, -1), (1, -1), (0, 1), (1, 1))
    out = []
    for dc, dr in deltas:
        c, r = col + dc, row + dr
        if 0 <= c < cols and r >= 0 and r * cols + c < count:
            out.append(r * cols + c)
    return out


def parse_chance(value: Any, what: str = "chance") -> Fraction:
    """A chance written n/d (or 0, 1) with 0 <= n <= d <= MAX_DENOMINATOR."""
    match = re.fullmatch(r"\s*(\d+)\s*(?:/\s*(\d+)\s*)?", str(value))
    if not match:
        raise ValueError(f"{what} must be written n/d, like 1/4")
    n, d = int(match.group(1)), int(match.group(2) or 1)
    if d < 1 or d > MAX_DENOMINATOR or n > d:
        raise ValueError(f"{what} must be n/d with 0 <= n <= d and d from 1 to {MAX_DENOMINATOR}")
    return Fraction(n, d)


class Game(BaseGame):
    ENGINE_ID = "hex-settlers"
    RULES = {"rounds": 30, "settle_points": 3, "wrong_points": 1, "hex_points": 1, "test_cost": 1, "rival_pace": 3, "reserve": 2}

    # ----------------------------------------------------------------------- setup

    def setup(self) -> None:
        data = self.pack.data
        self.specs = data["genes"]
        self.genes = {gid: load_gene(spec) for gid, spec in data["genes"].items()}
        self.levels = data["levels"]
        self.level_pos = {lv["id"]: i for i, lv in enumerate(self.levels)}
        self.regions = {r["id"]: r for r in data["regions"]}
        self.region_order = [r["id"] for r in data["regions"]]
        self.cells: dict[str, dict[str, Any]] = {}
        for region in data["regions"]:
            gene = self.genes[region["gene"]]
            first = min(self.level_pos[lv["id"]] for lv in self.levels if lv["region"] == region["id"])
            ids = [c["id"] for c in region["cells"]]
            for i, cell in enumerate(region["cells"]):
                state: dict[str, Any] = {
                    "id": cell["id"],
                    "region": region["id"],
                    "index": i,
                    "near": [ids[j] for j in neighbours(i, int(region["cols"]), len(ids))],
                    "owner": None,
                    "genotype": None,
                    "hidden": False,
                    "phenotype": None,
                    "need": None,
                    "settled": 0,  # when it was settled during the game (0: never)
                    "from": first,
                    "habitat": None,
                }
                if cell["kind"] == "hex":
                    state["need"] = state["habitat"] = {"phenotype": cell["phenotype"], "sex": cell.get("sex")}
                else:
                    genotype = gene.genotype(cell["genotype"])
                    state.update(owner="student" if cell["kind"] == "colony" else "opponent", genotype=genotype, phenotype=gene.phenotypes[genotype])
                    state["hidden"] = bool(cell.get("hidden"))
                    if cell.get("from_level"):
                        state["from"] = self.level_pos[cell["from_level"]]
                self.cells[cell["id"]] = state
        self.points = {"student": 0, "opponent": 0}
        self.progress = {lv["id"]: {"streak": [], "seen": [], "worked": False, "right": 0, "tries": 0} for lv in self.levels}
        self.mastered: list[str] = []
        # A settings preset's concept focus opens the first level on that concept (the teacher's choice, not mastery).
        start = next((i for i, lv in enumerate(self.levels) if lv["concept"] in self.focus), 0)
        self.opened = [lv["id"] for lv in self.levels[:start]]
        self.level_index = start
        self.mispredicted: str | None = None
        self.last: dict[str, Any] | None = None
        self.rival_last: dict[str, Any] | None = None
        self.history: list[dict[str, Any]] = []
        self.settles = 0  # settlements so far, to tell the oldest
        self.regrown: str | None = None

    # ----------------------------------------------------------------------- helpers

    def current_level(self) -> dict[str, Any] | None:
        return self.levels[self.level_index] if self.level_index < len(self.levels) else None

    def unlocked(self, region_id: str) -> bool:
        return any(lv["region"] == region_id for lv in self.levels[: self.level_index + 1])

    def active(self, cell: dict[str, Any]) -> bool:
        return cell["owner"] is None or cell["from"] <= self.level_index

    def status(self, cell: dict[str, Any]) -> str:
        if cell["owner"] is None:
            return "open"
        return "colony" if self.active(cell) else "wild"

    def region_cells(self, region_id: str) -> list[dict[str, Any]]:
        return [c for c in self.cells.values() if c["region"] == region_id]

    def open_hexes(self, region_id: str) -> list[dict[str, Any]]:
        return [c for c in self.region_cells(region_id) if c["owner"] is None]

    def parents_of(self, region_id: str) -> list[dict[str, Any]]:
        """The student's colonies in a region that can be bred: active, and with a known genotype."""
        return [c for c in self.region_cells(region_id) if c["owner"] == "student" and self.active(c) and not c["hidden"]]

    def can_cross(self, gene: Any, a: dict[str, Any], b: dict[str, Any]) -> bool:
        if a["id"] == b["id"]:
            return False
        return not gene.x_linked or gene.sex(a["genotype"]) != gene.sex(b["genotype"])

    def reachable(self, a: dict[str, Any], b: dict[str, Any]) -> list[str]:
        near = set(a["near"]) | set(b["near"])
        return [cid for cid in near if self.cells[cid]["owner"] is None]

    def pairs(self, region_id: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """Every pair of the student's colonies in a region that can be bred together."""
        gene = self.genes[self.regions[region_id]["gene"]]
        colonies = self.parents_of(region_id)
        return [(a, b) for i, a in enumerate(colonies) for b in colonies[i + 1 :] if self.can_cross(gene, a, b)]

    def reach(self, region_id: str) -> set[str]:
        """The open hexes in a region that some pair of the student's colonies can settle."""
        return {h for a, b in self.pairs(region_id) for h in self.reachable(a, b)}

    def focus_region(self) -> str:
        """The region the student is working in: the current level's (the last one's once all are mastered)."""
        level = self.current_level() or self.levels[-1]
        return level["region"]

    def has_test(self, region_id: str) -> bool:
        return any(lv["region"] == region_id and lv["kind"] == "test" for lv in self.levels)

    def testers(self, gene: Any) -> list[str]:
        """The tester pen: homozygous for the first allele, heterozygous, homozygous for the last."""
        a, b = gene.alleles[0], gene.alleles[-1]
        return [gene.genotype((a, a)), gene.genotype((a, b)), gene.genotype((b, b))]

    def cite_level(self, region_id: str) -> dict[str, Any]:
        """The breed level whose passages a cross in this region cites: the latest one reached."""
        reached = [lv for lv in self.levels[: self.level_index + 1] if lv["region"] == region_id and lv["kind"] == "breed"]
        return reached[-1] if reached else next(lv for lv in self.levels if lv["region"] == region_id and lv["kind"] == "breed")

    def allowed(self, region_id: str) -> frozenset[str]:
        levels = [lv for lv in self.levels if lv["region"] == region_id]
        return self.pack.allowed_passages(concepts=[lv["concept"] for lv in levels], passages=[p for lv in levels for p in lv["passages"]])

    def counts_for(self, action: dict[str, Any]) -> dict[str, Any] | None:
        """The current level, if this action is evidence for it (a breed in its region, or its test cross)."""
        level = self.current_level()
        if level is None:
            return None
        if action.get("type") == "breed" and level["kind"] == "breed":
            parents = action.get("parents")
            cell = self.cells.get(parents[0]) if isinstance(parents, list) and parents and isinstance(parents[0], str) else None
            return level if cell and cell["region"] == level["region"] else None
        if action.get("type") == "test_cross" and level["kind"] == "test":
            cell = self.cells.get(action.get("colony")) if isinstance(action.get("colony"), str) else None
            return level if cell and cell["region"] == level["region"] else None
        return None

    # ----------------------------------------------------------------------- claim-evidence-reasoning

    def asks(self, level: dict[str, Any]) -> bool:
        prog = self.progress[level["id"]]
        if level["cer"] == "each":
            return True
        if level["cer"] == "end":  # once, on the cross that would complete the level
            return prog["worked"] and len(prog["streak"]) >= int(level["streak"]) - 1
        return False

    def reasoning_asked(self, action: dict[str, Any] | None = None) -> bool:
        level = self.current_level() if action is None else self.counts_for(action)
        return level is not None and self.asks(level)

    def reasoning_prompt(self) -> str | None:
        level = self.current_level()
        if level is not None and level["cer"] == "end":
            return f"Last cross of {level['name']}: explain the rule this region's gene follows and how you used it."
        return None

    @staticmethod
    def reasoning_of(action: dict[str, Any]) -> dict[str, str]:
        reasoning = action.get("reasoning") or {}
        return {k: str(reasoning.get(k, "")) for k in ("claim", "evidence", "reasoning")}

    # ----------------------------------------------------------------------- student

    def student_moves(self) -> list[dict[str, Any]]:
        moves: list[dict[str, Any]] = []
        for region_id in self.region_order:
            if not self.unlocked(region_id):
                continue
            gene = self.genes[self.regions[region_id]["gene"]]
            for a, b in self.pairs(region_id):
                g1, g2 = a["genotype"], b["genotype"]
                top, side = g1.split("/"), g2.split("/")
                for hex_id in sorted(self.reachable(a, b)):
                    for boxes in ([g1, g1, g2, g2], [g1] * 4):  # squares a student might fill; any square is accepted
                        for chance in LISTED_CHANCES:
                            moves.append({"type": "breed", "parents": [a["id"], b["id"]], "hex": hex_id, "top": top, "side": side, "boxes": boxes, "chance": chance})
            for cell in self.region_cells(region_id):
                if cell["owner"] == "student" and cell["hidden"] and self.active(cell):
                    for tester in self.testers(gene):
                        for hom in LISTED_TEST:
                            for het in LISTED_TEST:
                                moves.append({"type": "test_cross", "colony": cell["id"], "tester": tester, "if_homozygous": hom, "if_heterozygous": het})
        return moves + [{"type": "pass"}]

    def apply_student(self, action: dict[str, Any]) -> ExplanationRequest | None:
        kind = action.get("type")
        if kind == "pass":
            self.mispredicted = None
            self.last = {"kind": "pass"}
            self.log_event("student", "pass", {})
            return None
        if kind == "breed":
            return self.breed(action)
        if kind == "test_cross":
            return self.test_cross(action)
        raise ValueError(f"unknown action type {kind!r}; use breed, test_cross or pass")

    def breed(self, action: dict[str, Any]) -> ExplanationRequest:
        parents, hex_id = action.get("parents"), action.get("hex")
        if not (isinstance(parents, list) and len(parents) == 2 and all(isinstance(p, str) and p in self.cells for p in parents)):
            raise ValueError("parents must name two of your colonies")
        a, b = (self.cells[p] for p in parents)
        region_id = a["region"]
        if b["region"] != region_id or not self.unlocked(region_id):
            raise ValueError("both parents must be in the same open region")
        known = {c["id"] for c in self.parents_of(region_id)}
        if a["id"] not in known or b["id"] not in known:
            raise ValueError("each parent must be one of your colonies with a known genotype (test-cross a '?' colony first)")
        spec = self.specs[self.regions[region_id]["gene"]]
        gene = self.genes[self.regions[region_id]["gene"]]
        if not self.can_cross(gene, a, b):
            raise ValueError("pick two different colonies (one female and one male for a gene on the X)")
        if not isinstance(hex_id, str) or hex_id not in self.reachable(a, b):
            raise ValueError("the hex must be an open hex next to one of the parents")
        g1, g2 = a["genotype"], b["genotype"]
        top, side = action.get("top"), action.get("side")
        if not (isinstance(top, list) and sorted(map(str, top)) == sorted(g1.split("/"))):
            raise ValueError(f"top must be parent {g1}'s two gametes, in either order")
        if not (isinstance(side, list) and sorted(map(str, side)) == sorted(g2.split("/"))):
            raise ValueError(f"side must be parent {g2}'s two gametes, in either order")
        boxes = action.get("boxes")
        if not (isinstance(boxes, list) and len(boxes) == 4 and all(isinstance(x, str) for x in boxes)):
            raise ValueError("boxes must list the square's four boxes, row by row")
        said = []
        for box in boxes:
            born = not box.startswith(NOT_BORN)
            if not born and not gene.lethal:
                raise ValueError("only a gene with a lethal allele has boxes that are never born")
            said.append((gene.genotype(box.removeprefix(NOT_BORN)), born))  # GeneticsError is a ValueError
        chance = parse_chance(action.get("chance"))
        level = self.counts_for(action)
        bonus = self.reasoning_bonus(action)  # first: it may refuse the action

        # Grade the square and the chance against the calculator before anything is sampled.
        facts = run(adapter_for(spec), spec, parent1=g1, parent2=g2)
        expected = []
        for r in range(2):
            for c in range(2):
                genotype = gene.genotype((str(top[c]), str(side[r])))
                expected.append((genotype, genotype not in gene.lethal))
        need = self.cells[hex_id]["need"]
        truth = self.chance_of(facts, need)
        square_right = said == expected
        chance_right = chance == truth
        correct = square_right and chance_right
        first_diff = next((i for i, (s, e) in enumerate(zip(said, expected)) if s != e), None)

        counted = "practice"
        level_up = None
        if level is not None:
            key = "|".join(["breed", region_id, *sorted((g1, g2)), need["phenotype"], need.get("sex") or "any"])
            counted, level_up = self.record(level, key, correct, self.evidence(gene, a, b, expected, truth, need))

        founder = None
        self.points["student"] += bonus
        if correct:
            self.mispredicted = None
            if truth > 0:
                founder = self.settle(region_id, gene, facts, hex_id, need)
                self.points["student"] += int(self.rules["settle_points"])
        else:
            self.mispredicted = hex_id
            self.points["opponent"] += int(self.rules["wrong_points"])

        def show(box: tuple[str, bool]) -> str:
            return box[0] if box[1] else NOT_BORN + box[0]

        self.last = {
            "kind": "breed",
            "region": region_id,
            "hex": hex_id,
            "need": need,
            "parents": [g1, g2],
            "top": [str(x) for x in top],
            "side": [str(x) for x in side],
            "boxes": [show(x) for x in said],
            "truth_boxes": [show(x) for x in expected],
            "first_diff": first_diff,
            "chance": str(chance),
            "truth": str(truth),
            "square_right": square_right,
            "chance_right": chance_right,
            "correct": correct,
            "founder": founder,
            "counted": counted,
            "level_up": level_up,
        }
        self.history.append({"kind": "breed", "correct": correct, "level": level["id"] if level else None})
        self.log_event(
            "student",
            "breed",
            {"hex": hex_id, "parents": [g1, g2], "boxes": boxes, "chance": str(chance), "correct": correct, "square_right": square_right, "chance_right": chance_right, "counted": counted, "bonus": bonus, "reasoning": self.reasoning_of(action)},
        )
        return self.breed_request(region_id, hex_id, need, facts, truth, correct, square_right)

    @staticmethod
    def chance_of(facts: dict[str, Any], need: dict[str, Any]) -> Fraction:
        """The chance that one surviving offspring (of the hex's sex, if it names one) has the hex's phenotype."""
        pool = facts["by_sex"][need["sex"]]["phenotypes"] if need.get("sex") else facts["phenotypes"]
        return Fraction(pool.get(need["phenotype"], "0"))

    def evidence(self, gene: Any, a: dict[str, Any], b: dict[str, Any], expected: list[tuple[str, bool]], truth: Fraction, need: dict[str, Any]) -> dict[str, Any]:
        """What this cross shows, for a level's evidence needs."""
        alleles = [c["genotype"].split("/") for c in (a, b)]
        recessive = gene.phenotypes[gene.genotype((gene.alleles[-1], gene.alleles[-1]))]
        shows = set()
        if gene.x_linked:
            for c in (a, b):
                if c["phenotype"] == recessive:
                    shows.add(gene.sex(c["genotype"]))
        return {
            "mixed_chance": 0 < truth < 1,
            "het_by_het": not gene.x_linked and all(x != y for x, y in alleles),
            "unlike_homozygotes": all(x == y for x, y in alleles) and alleles[0][0] != alleles[1][0],
            "four_genotypes": len({g for g, _ in expected}) == 4,
            "phenotype": need["phenotype"],
            "recessive_parent": sorted(shows),
        }

    def needs_met(self, level: dict[str, Any]) -> dict[str, bool]:
        streak = self.progress[level["id"]]["streak"]
        met = {}
        for need in level.get("needs", []):
            if need == "two_phenotypes":
                met[need] = len({e.get("phenotype") for e in streak}) >= 2
            elif need == "reciprocal":
                met[need] = {"female", "male"} <= {s for e in streak for s in e.get("recessive_parent", [])}
            else:
                met[need] = any(e.get(need) for e in streak)
        return met

    def record(self, level: dict[str, Any], key: str, correct: bool, entry: dict[str, Any]) -> tuple[str, str | None]:
        """Count one graded answer toward the level: a worked example, a repeat, the streak, or a reset.
        `key` names the case (the parents' genotypes and the hex's phenotype, or the tested colony)."""
        prog = self.progress[level["id"]]
        prog["tries"] += 1
        prog["right"] += int(correct)
        if not prog["worked"]:
            prog["worked"] = True
            counted = "worked"
        elif key in prog["seen"]:
            counted = "seen"
        else:
            counted = "streak" if correct else "reset"
        if key not in prog["seen"]:
            prog["seen"].append(key)
        if not correct:
            prog["streak"] = []
            return ("reset" if counted == "streak" else counted), None
        if counted == "streak":
            prog["streak"].append(entry)
            if len(prog["streak"]) >= int(level["streak"]) and all(self.needs_met(level).values()):
                self.mastered.append(level["id"])
                self.level_index += 1
                nxt = self.current_level()
                self.log_event("system", "level_up", {"mastered": level["id"], "next": nxt["id"] if nxt else None})
                return counted, level["name"]
        return counted, None

    def settle(self, region_id: str, gene: Any, facts: dict[str, Any], hex_id: str, need: dict[str, Any]) -> dict[str, Any]:
        """A founder for the hex: drawn only from offspring with its phenotype (an illustration, never graded)."""
        pool = [
            (g, Fraction(p))
            for g, p in facts["genotypes"].items()
            if gene.phenotypes[g] == need["phenotype"] and (not need.get("sex") or gene.sex(g) == need["sex"])
        ]
        genotype = self.rng.choices([g for g, _ in pool], weights=[float(p) for _, p in pool])[0]
        hidden = self.has_test(region_id) and len(pool) > 1  # the phenotype doesn't tell which genotype it is
        cell = self.cells[hex_id]
        self.settles += 1
        cell.update(owner="student", genotype=genotype, phenotype=gene.phenotypes[genotype], hidden=hidden, settled=self.settles, need=None, **{"from": -1})
        return {"genotype": "?" if hidden else genotype, "phenotype": cell["phenotype"], "sex": gene.sex(genotype)}

    def breed_request(self, region_id: str, hex_id: str, need: dict[str, Any], facts: dict[str, Any], truth: Fraction, correct: bool, square_right: bool) -> ExplanationRequest:
        level = self.cite_level(region_id)
        sex = need.get("sex")
        pairs = facts["by_sex"][sex]["phenotype_ratio"] if sex else facts["phenotype_ratio"]
        ratio = " : ".join(f"{n} {label}" for label, n in pairs)
        spread = f"come in the ratio {ratio}" if len(pairs) > 1 else f"all have {pairs[0][0]}"
        group = {"female": "daughters", "male": "sons"}.get(sex or "", "surviving offspring" if facts["lethal_fraction"] != "0" else "offspring")
        one = {"female": "a daughter", "male": "a son"}.get(sex or "", "one of them")
        if correct:
            verdict = "Right! Your square and your chance both match."
        elif square_right:
            verdict = "Your square is right, but not your chance."
        else:
            verdict = "Not quite: some boxes of your square differ from the calculator's."
        a, b = facts["parents"]
        text = f"{verdict} Crossing {a} with {b}, each offspring gets one gamete from each parent."
        if facts["lethal_fraction"] != "0":
            text += f" A share of {facts['lethal_fraction']} of the offspring are never born."
        text += f" The {group} {spread}, so the chance that {one} fits the hex ({need['phenotype']}) is {truth}."
        claims = [{"field": "parents", "value": list(facts["parents"])}, {"field": "phenotype_ratio", "value": facts["phenotype_ratio"]}]
        if sex:
            claims.append({"field": f"by_sex.{sex}.phenotype_ratio", "value": pairs})
        if facts["lethal_fraction"] != "0":
            claims.append({"field": "lethal_fraction", "value": facts["lethal_fraction"]})
        template = {"habitat": hex_id, "text": text, "citations": [level["passages"][0]], "claims": claims}
        return ExplanationRequest(kind="breed", habitat=Subject(hex_id), facts=facts, allowed=self.allowed(region_id), template=template, required_claims=("phenotype_ratio",))

    def test_cross(self, action: dict[str, Any]) -> ExplanationRequest:
        cid = action.get("colony")
        cell = self.cells.get(cid) if isinstance(cid, str) else None
        if cell is None or cell["owner"] != "student" or not cell["hidden"] or not self.active(cell) or not self.unlocked(cell["region"]):
            raise ValueError("test-cross one of your colonies whose genotype is hidden ('?')")
        region_id = cell["region"]
        spec = self.specs[self.regions[region_id]["gene"]]
        gene = self.genes[self.regions[region_id]["gene"]]
        if gene.pattern not in ADAPTERS["test_cross"].patterns:
            raise ValueError("this region's gene has no test cross")
        tester = action.get("tester")
        pen = self.testers(gene)
        if not isinstance(tester, str) or gene.genotype(tester) not in pen:
            raise ValueError(f"the tester must be one of the pen's animals: {pen}")
        tester = gene.genotype(tester)
        if_hom = parse_chance(action.get("if_homozygous"), "if_homozygous")
        if_het = parse_chance(action.get("if_heterozygous"), "if_heterozygous")
        level = self.counts_for(action)
        bonus = self.reasoning_bonus(action)  # first: it may refuse the action

        # Grade the partner and both predictions against the calculator, then draw the litter.
        facts = run("test_cross", spec, phenotype=cell["phenotype"])
        target = gene.phenotypes[facts["tester"]]
        candidates = facts["candidates"]
        hom = next(g for g in candidates if len(set(g.split("/"))) == 1)
        het = next((g for g in candidates if len(set(g.split("/"))) == 2), None)
        truth_hom = Fraction(candidates[hom]["phenotypes"].get(target, "0"))
        truth_het = Fraction(candidates[het]["phenotypes"].get(target, "0")) if het else Fraction(0)
        right_tester = tester == facts["tester"]
        correct = right_tester and if_hom == truth_hom and if_het == truth_het

        counted, level_up = "practice", None
        if level is not None:
            counted, level_up = self.record(level, f"test|{cid}", correct, {})

        litter_cross = run(adapter_for(spec), spec, parent1=cell["genotype"], parent2=tester)
        born = [box for row in litter_cross["square"] for box in row if box["viable"]]
        litter = Counter(self.rng.choice(born)["phenotype"] for _ in range(LITTER))
        cell["hidden"] = False
        self.points["student"] = max(0, self.points["student"] - int(self.rules["test_cost"])) + bonus
        self.mispredicted = None
        self.last = {
            "kind": "test_cross",
            "colony": cid,
            "region": region_id,
            "phenotype": cell["phenotype"],
            "tester": tester,
            "right_tester": right_tester,
            "target": target,
            "if_homozygous": str(if_hom),
            "if_heterozygous": str(if_het),
            "truth_homozygous": str(truth_hom),
            "truth_heterozygous": str(truth_het),
            "litter": [[ph, n] for ph, n in sorted(litter.items())],
            "revealed": cell["genotype"],
            "correct": correct,
            "counted": counted,
            "level_up": level_up,
        }
        self.history.append({"kind": "test_cross", "correct": correct, "level": level["id"] if level else None})
        self.log_event(
            "student",
            "test_cross",
            {"colony": cid, "tester": tester, "if_homozygous": str(if_hom), "if_heterozygous": str(if_het), "correct": correct, "counted": counted, "bonus": bonus, "reasoning": self.reasoning_of(action)},
        )

        test_level = next(lv for lv in self.levels if lv["region"] == region_id and lv["kind"] == "test")
        verdict = "Right! The partner and both predictions match." if correct else ("Not quite: your partner is not the tester." if not right_tester else "Not quite: check what each possible genotype would give.")
        text = (
            f"{verdict} A test cross pairs the {cell['phenotype']} colony with a {facts['tester']} partner. "
            f"If the colony is {hom}, the chance of an offspring with {target} is {truth_hom}"
            + (f"; if it is {het}, that chance is {truth_het}." if het else ".")
            + f" This colony is {cell['genotype']}."
        )
        template = {"habitat": cid, "text": text, "citations": [test_level["passages"][0]], "claims": [{"field": "tester", "value": facts["tester"]}]}
        return ExplanationRequest(kind="test_cross", habitat=Subject(cid), facts=facts, allowed=self.allowed(region_id), template=template, required_claims=("tester",))

    # ----------------------------------------------------------------------- rival

    def rival_targets(self) -> list[str]:
        level = self.current_level()
        out = []
        for region_id in self.region_order:
            if not self.unlocked(region_id):
                continue
            hexes = self.open_hexes(region_id)
            if level is not None and region_id == level["region"]:
                reserve = int(self.rules["reserve"])
                if len(hexes) <= reserve:
                    continue  # leave the student room to practise
                reach = self.reach(region_id)
                if len(reach) <= reserve:  # never take the last hexes the student can settle
                    hexes = [c for c in hexes if c["id"] not in reach]
            out += [c["id"] for c in hexes]
        return out

    def opponent_moves(self) -> list[dict[str, Any]]:
        targets = self.rival_targets()
        moves = [{"id": "pass"}]
        if self.mispredicted in targets:
            moves.append({"id": f"settle:{self.mispredicted}", "hex": self.mispredicted, "score": 100})
        elif self.round % int(self.rules["rival_pace"]) == 0:
            moves += [{"id": f"settle:{h}", "hex": h, "score": len(self.open_hexes(self.cells[h]["region"]))} for h in targets]
        return moves

    def apply_opponent_move(self, move_id: str, source: str) -> None:
        if move_id == "pass":
            self.rival_last = None
            self.log_event("opponent", "pass", {}, source=source)
            return
        if move_id not in {m["id"] for m in self.opponent_moves()}:
            raise ValueError(f"{move_id!r} is not a legal move this turn")
        hex_id = move_id.removeprefix("settle:")
        cell = self.cells[hex_id]
        contested = hex_id == self.mispredicted
        self.settles += 1
        cell.update(owner="opponent", phenotype=cell["need"]["phenotype"], settled=self.settles, need=None, **{"from": -1})
        self.points["opponent"] += int(self.rules["hex_points"])  # once, when settled
        self.rival_last = {"hex": hex_id, "phenotype": cell["phenotype"], "contested": contested}
        self.mispredicted = None
        self.log_event("opponent", "settle", {"hex": hex_id, "phenotype": cell["phenotype"], "contested": contested}, source=source)

    def end_round(self) -> None:
        # Never lock the student out: if no pair of their colonies in the region they work in can
        # reach an open hex, the oldest settled hex next to such a pair (the rival's first) becomes
        # open land again, so they always have a breed move.
        self.regrown = None
        region_id = self.focus_region()
        if self.reach(region_id):
            return
        near = {cid for a, b in self.pairs(region_id) for cid in (set(a["near"]) | set(b["near"])) - {a["id"], b["id"]}}
        candidates = [self.cells[cid] for cid in near if self.cells[cid]["settled"] and self.cells[cid]["habitat"]]
        if not candidates:
            return
        cell = min(candidates, key=lambda c: (c["owner"] != "opponent", c["settled"]))
        cell.update(owner=None, genotype=None, hidden=False, phenotype=None, settled=0, need=cell["habitat"])
        self.regrown = cell["id"]
        self.log_event("system", "regrow", {"hex": cell["id"]})

    # ----------------------------------------------------------------------- view

    def scores(self) -> dict[str, int]:
        return dict(self.points)

    def view_state(self) -> dict[str, Any]:
        level = self.current_level()

        def level_view(lv: dict[str, Any]) -> dict[str, Any]:
            i = self.level_pos[lv["id"]]
            status = "mastered" if lv["id"] in self.mastered else "opened" if lv["id"] in self.opened else "current" if i == self.level_index else "locked"
            return {"id": lv["id"], "name": lv["name"], "concept": lv["concept"], "region": lv["region"], "kind": lv["kind"], "status": status}

        def region_view(region: dict[str, Any]) -> dict[str, Any]:
            gene = self.genes[region["gene"]]
            unlocked = self.unlocked(region["id"])
            first = next(lv for lv in self.levels if lv["region"] == region["id"])
            cells = []
            for i, c in enumerate(sorted(self.region_cells(region["id"]), key=lambda c: c["index"])):
                status = self.status(c)
                cell = {"id": c["id"], "index": i, "status": status, "near": c["near"]}
                if status == "open":
                    cell["need"] = c["need"]
                elif status == "colony":
                    cell.update(owner=c["owner"], phenotype=c["phenotype"], settled=bool(c["settled"]))
                    if c["owner"] == "student":
                        cell["genotype"] = "?" if c["hidden"] else c["genotype"]
                        cell["hidden"] = c["hidden"]
                    cell["sex"] = gene.sex(c["genotype"]) if c["genotype"] else None
                cells.append(cell)
            out = {
                "id": region["id"],
                "name": region["name"],
                "concept": first["concept"],
                "cols": int(region["cols"]),
                "rows": -(-len(cells) // int(region["cols"])),
                "unlocked": unlocked,
                "mastered": all(lv["id"] in self.mastered for lv in self.levels if lv["region"] == region["id"]),
                "gene": {
                    "name": gene.name,
                    "alleles": list(gene.alleles),
                    "genotypes": list(gene.all_genotypes()),
                    "phenotypes": list(dict.fromkeys(gene.phenotypes[g] for g in gene.viable_genotypes())),
                    "x_linked": gene.x_linked,
                    "lethal": bool(gene.lethal),
                },
                "looks": region.get("looks", {}),
                "trait_part": region.get("trait_part", "body"),
                "cells": cells,
            }
            if self.has_test(region["id"]) and gene.pattern in ADAPTERS["test_cross"].patterns:
                pen = self.testers(gene)
                out["testers"] = [{"genotype": g, "phenotype": gene.phenotypes[g]} for g in pen]
                out["test_target"] = gene.phenotypes[pen[-1]]
            return out

        current = None
        if level is not None:
            prog = self.progress[level["id"]]
            met = self.needs_met(level)
            current = {
                "id": level["id"],
                "index": self.level_index,
                "name": level["name"],
                "concept": level["concept"],
                "region": level["region"],
                "kind": level["kind"],
                "task": level["task"],
                "streak": len(prog["streak"]),
                "target": int(level["streak"]),
                "worked_example": not prog["worked"],
                "needs": [{"id": n, "label": NEEDS[n], "met": met[n]} for n in level.get("needs", [])],
                "cer": level["cer"],
                "asks": self.asks(level),
                "opened_by_teacher": bool(self.opened) and self.level_index == len(self.opened),
            }
        return {
            "species": self.pack.data["species"],
            "level": current,
            "levels": [level_view(lv) for lv in self.levels],
            "mastered": len(self.mastered),
            "regions": [region_view(self.regions[r]) for r in self.region_order],
            "last": self.last,
            "rival_last": self.rival_last,
            "regrown": self.regrown,
            "history": self.history,
            "not_born": NOT_BORN,
            "max_denominator": MAX_DENOMINATOR,
            "settled": {side: sum(1 for c in self.cells.values() if c["owner"] == side and c["settled"]) for side in ("student", "opponent")},
        }


def validate_pack(pack: Any) -> list[str]:
    """Problems only this engine can find: genes, levels, regions, and whether every level can be played."""
    problems: list[str] = []
    data = pack.data
    genes = {}
    for gid, spec in data["genes"].items():
        try:
            genes[gid] = load_gene(spec)
        except GeneticsError as err:
            problems.append(f"genes[{gid}]: {err}")
    regions = {r["id"]: r for r in data["regions"]}
    if len(regions) != len(data["regions"]):
        problems.append("region ids must be unique")
    level_ids = [lv["id"] for lv in data["levels"]]
    if len(level_ids) != len(set(level_ids)):
        problems.append("level ids must be unique")
    cell_ids = [c["id"] for r in data["regions"] for c in r["cells"]]
    if len(cell_ids) != len(set(cell_ids)):
        problems.append("cell ids must be unique across the island")
    seen_regions: list[str] = []
    for lv in data["levels"]:
        where = f"levels[{lv['id']}]"
        region = regions.get(lv["region"])
        concept = pack.concepts.get(lv["concept"])
        if region is None:
            problems.append(f"{where}: unknown region {lv['region']!r}")
            continue
        if seen_regions and lv["region"] != seen_regions[-1] and lv["region"] in seen_regions:
            problems.append(f"{where}: a region's levels must come one after another")
        seen_regions.append(lv["region"])
        if concept is None or not concept.get("adapter"):
            problems.append(f"{where}: concept {lv['concept']!r} must exist and have a calculator")
            continue
        gene_spec = data["genes"].get(region["gene"])
        if region["gene"] not in genes:
            problems.append(f"{where}: region {region['id']!r} has no usable gene")
            continue
        if lv["kind"] == "breed" and adapter_for(gene_spec) != concept["adapter"]:
            problems.append(f"{where}: gene pattern {gene_spec['pattern']!r} does not match concept {lv['concept']!r} ({concept['adapter']})")
        if lv["kind"] == "test" and (concept["adapter"] != "test_cross" or gene_spec["pattern"] not in ADAPTERS["test_cross"].patterns):
            problems.append(f"{where}: a test level needs a test_cross concept and a gene the test cross handles")
        missing = [p for p in lv["passages"] if p not in concept["passages"]]
        if missing:
            problems.append(f"{where}: passages {missing} are not passages of concept {lv['concept']!r}")
        unknown = [n for n in lv.get("needs", []) if n not in NEEDS]
        if unknown:
            problems.append(f"{where}: unknown needs {unknown}; use {sorted(NEEDS)}")
    level_region = {lv["id"]: lv["region"] for lv in data["levels"]}
    for region in data["regions"]:
        where = f"regions[{region['id']}]"
        gene = genes.get(region["gene"])
        if gene is None:
            problems.append(f"{where}: unknown gene {region['gene']!r}")
            continue
        levels = [lv for lv in data["levels"] if lv["region"] == region["id"]]
        if not any(lv["kind"] == "breed" for lv in levels):
            problems.append(f"{where}: every region needs a breed level")
            continue
        cells, cols = region["cells"], int(region["cols"])
        phenotypes = set(gene.phenotypes[g] for g in gene.viable_genotypes())
        missing_looks = sorted(phenotypes - set(region.get("looks", {})))
        if missing_looks:
            problems.append(f"{where}: looks has no entry for {missing_looks}")
        for c in cells:
            cw = f"{where}.cells[{c['id']}]"
            if c["kind"] == "hex":
                if c.get("phenotype") not in phenotypes:
                    problems.append(f"{cw}: {c.get('phenotype')!r} is not a phenotype a living offspring of {gene.name!r} can have")
                if c.get("sex") and not gene.x_linked:
                    problems.append(f"{cw}: only a gene on the X has hexes for one sex")
                continue
            try:
                genotype = gene.genotype(c.get("genotype", ""))
            except GeneticsError as err:
                problems.append(f"{cw}: {err}")
                continue
            if genotype in gene.lethal:
                problems.append(f"{cw}: {genotype} is never born, so it cannot be a colony")
            if c.get("from_level") and level_region.get(c["from_level"]) != region["id"]:
                problems.append(f"{cw}: from_level must be a level of this region")
            if c.get("hidden") and not (any(lv["kind"] == "test" for lv in levels) and len(set(genotype.split("/"))) <= 2 and gene.pattern in ADAPTERS["test_cross"].patterns):
                problems.append(f"{cw}: only a region with a test level may hide a colony's genotype")
        # Every level can be started: a known pair of the student's colonies with an open hex next to one of them.
        for lv in levels:
            pos = level_ids.index(lv["id"])
            active = [
                (i, c) for i, c in enumerate(cells)
                if c["kind"] == "colony" and not c.get("hidden") and (not c.get("from_level") or level_ids.index(c["from_level"]) <= pos)
            ]
            ok = False
            for i, a in active:
                for j, b in active:
                    if i < j and (not gene.x_linked or gene.sex(a["genotype"]) != gene.sex(b["genotype"])):
                        near = set(neighbours(i, cols, len(cells))) | set(neighbours(j, cols, len(cells)))
                        ok = ok or any(cells[k]["kind"] == "hex" for k in near)
            if not ok:
                problems.append(f"{where}: level {lv['id']!r} starts with no pair of colonies next to an open hex")
            if lv["kind"] == "test":
                hidden = [c for c in cells if c["kind"] == "colony" and c.get("hidden") and c.get("from_level") == lv["id"]]
                if len(hidden) < int(lv["streak"]) + 1:
                    problems.append(f"{where}: test level {lv['id']!r} needs at least {int(lv['streak']) + 1} hidden colonies")
    return problems
