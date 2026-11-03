"""Mendel Circuit: breed and race kennels of fictional hounds through a season.

Every hound carries one gene per trait in the pack, and each trait follows one inheritance
pattern from the section. The student sees phenotypes. A genotype shows only when the phenotype
allows just one genotype, when both parents' genotypes were known at the puppy's birth, or after
a test cross. Traits arrive during the season: before its arrival round a trait is hidden, does
not count in races, and cannot be predicted (its gene is still inherited).

A round:
    enter        (free, does not end the round) choose the hound that races for you
    breed        a female and a male: predict the four boxes of the Punnett square for one
                 trait whose parent genotypes you know; a right square scores +bonus_points.
                 The puppy's genotype for every trait is one box of that trait's square, drawn
                 at random. A box with a lethal genotype means the puppy is not born.
    test_cross   cross one hound with the trait's homozygous recessive tester; reveals its genotype
    rest         no breeding this round, just race
Then the rival kennel breeds its best pair, and the two champions race this round's event. A
racing score is a game rule, not science: the pack gives points per phenotype and event, summed
over the traits that have arrived. The higher score wins +race_points. Hounds showing a late-acting
dominant lethal allele retire once they reach onset_age; a kennel holds kennel_size hounds, and
the oldest retire to make room. The kennel with more points after the last round wins.

Every genotype, Punnett square, ratio, and test-cross outcome comes from core.genetics; every
explanation claims the calculator result and quotes one textbook fact of the trait's concept.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from core.engine_base import BaseGame
from core.genetics import ADAPTERS, GeneticsError, gametes, load_gene, run, test_cross, tester
from core.genetics import cross as genetic_cross
from core.grounding import ExplanationRequest

PATTERN_LABELS = {
    "complete_dominance": "dominant / recessive",
    "incomplete_dominance": "incomplete dominance",
    "codominance": "codominance",
    "multiple_alleles": "multiple alleles",
    "x_linked": "X-linked",
    "recessive_lethal": "recessive lethal",
    "dominant_lethal": "dominant lethal (late-acting)",
}
SIDES = ("student", "rival")


@dataclass(frozen=True)
class Subject:
    """What an explanation is about (core.grounding needs an object with an `id`)."""

    id: str


def adapter_for(gene: Any) -> str:
    """The core.genetics cross adapter for a gene's inheritance pattern."""
    for adapter in ADAPTERS.values():
        if adapter.operation == "cross" and gene.pattern in adapter.patterns:
            return adapter.name
    raise GeneticsError(f"no cross adapter handles {gene.pattern!r} genes")


def compositions(total: int, parts: int):
    """Every way to split `total` boxes among `parts` phenotypes."""
    if parts == 1:
        yield (total,)
        return
    for first in range(total, -1, -1):
        for rest in compositions(total - first, parts - 1):
            yield (first, *rest)


def ratio_text(pairs: list[list[Any]]) -> str:
    if len(pairs) == 1:
        return f"all {pairs[0][0]}"
    return " : ".join(f"{n} {label}" for label, n in pairs)


class Trait:
    """One trait of the pack: its gene (core.genetics) and the game's racing points for it."""

    def __init__(self, spec: dict[str, Any]):
        self.spec = spec
        self.id: str = spec["id"]
        self.name: str = spec["name"]
        self.gene = load_gene(spec["gene"])
        order = self.gene.all_genotypes()
        self.phenotypes = list(dict.fromkeys(self.gene.phenotypes[g] for g in order))
        self.viable = list(dict.fromkeys(self.gene.phenotypes[g] for g in self.gene.viable_genotypes()))
        self.arrives = int(spec.get("arrives", 1))
        self.late = None  # the affected phenotype of a late-acting dominant lethal allele
        if self.gene.pattern == "dominant_lethal" and not self.gene.lethal:
            first = self.gene.alleles[0]
            self.late = self.gene.phenotypes[f"{first}/{first}"]

    def phenotype(self, genotype: str) -> str:
        return self.gene.phenotypes[genotype]

    def candidates(self, genotype: str) -> list[str]:
        """Every viable genotype (of the same sex, if X-linked) that shows this genotype's phenotype."""
        shown, sex = self.phenotype(genotype), self.gene.sex(genotype)
        return [g for g in self.gene.viable_genotypes() if self.gene.phenotypes[g] == shown and self.gene.sex(g) == sex]

    def points(self, phenotype: str, event: str) -> int:
        return int(self.spec["race"].get(phenotype, {}).get(event, 0))


class Game(BaseGame):
    ENGINE_ID = "mendel-circuit"
    RULES = {"rounds": 12, "race_points": 3, "bonus_points": 1, "kennel_size": 7, "onset_age": 4}

    # ----------------------------------------------------------------------- setup

    def setup(self) -> None:
        data = self.pack.data
        self.traits = [Trait(t) for t in data["traits"]]
        self.trait = {t.id: t for t in self.traits}
        self.xtrait = next((t for t in self.traits if t.gene.x_linked), None)
        self.race_events = list(data["events"])
        self.points = {"student": 0, "opponent": 0}
        self.kennels: dict[str, list[dict[str, Any]]] = {side: [] for side in SIDES}
        self.waiting: dict[str, list[dict[str, Any]]] = {side: [] for side in SIDES}
        self.names = {side: list(data.get("pup_names", {}).get(side, [])) for side in SIDES}
        self.pups = {side: 0 for side in SIDES}
        for side in SIDES:
            for spec in data["kennels"][side]:
                hound = self.founder(spec, side)
                (self.kennels[side] if int(spec.get("joins", 1)) <= 1 else self.waiting[side]).append(hound)
        self.champion: str | None = self.kennels["student"][0]["id"] if self.kennels["student"] else None
        self.last: dict[str, Any] = {}
        self.races: list[dict[str, Any]] = []

    def founder(self, spec: dict[str, Any], side: str) -> dict[str, Any]:
        genotypes = {t.id: t.gene.genotype(spec["genotypes"][t.id]) for t in self.traits}
        return {
            "id": spec["id"],
            "name": spec["name"],
            "side": side,
            "sex": spec["sex"],
            "born": max(0, int(spec.get("joins", 1)) - 1),  # founders are adults; a later founder is a young adult when it joins
            "joins": int(spec.get("joins", 1)),
            "parents": None,
            "genotypes": genotypes,
            "candidates": {t.id: t.candidates(genotypes[t.id]) for t in self.traits},
        }

    # ----------------------------------------------------------------------- helpers

    def event(self, round_no: int | None = None) -> dict[str, Any]:
        r = self.round if round_no is None else round_no
        return self.race_events[(r - 1) % len(self.race_events)]

    def arrived(self, trait: Trait, round_no: int | None = None) -> bool:
        return (self.round if round_no is None else round_no) >= trait.arrives

    def sex(self, hound: dict[str, Any]) -> str:
        if self.xtrait is not None:
            return self.xtrait.gene.sex(hound["genotypes"][self.xtrait.id])
        return hound["sex"]

    def known(self, hound: dict[str, Any], trait: Trait) -> bool:
        return len(hound["candidates"][trait.id]) == 1

    def hound(self, side: str, hid: Any) -> dict[str, Any]:
        for h in self.kennels[side]:
            if h["id"] == hid:
                return h
        raise ValueError(f"{hid!r} is not a hound in your kennel" if side == "student" else f"{hid!r} is not a rival hound")

    def race_score(self, hound: dict[str, Any], event: str, round_no: int | None = None) -> int:
        return sum(t.points(t.phenotype(hound["genotypes"][t.id]), event) for t in self.traits if self.arrived(t, round_no))

    def total_score(self, hound: dict[str, Any]) -> int:
        return sum(self.race_score(hound, e["id"]) for e in self.race_events)

    def pairs(self, side: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        kennel = self.kennels[side]
        return [(m, f) for m in kennel if self.sex(m) == "female" for f in kennel if self.sex(f) == "male"]

    def predictable(self, mother: dict[str, Any], father: dict[str, Any]) -> list[Trait]:
        return [t for t in self.traits if self.arrived(t) and self.known(mother, t) and self.known(father, t)]

    def testable(self, hound: dict[str, Any]) -> list[Trait]:
        out = []
        for t in self.traits:
            if not self.arrived(t) or self.known(hound, t):
                continue
            try:
                tester(t.gene)
            except GeneticsError:
                continue
            out.append(t)
        return out

    def square_counts(self, trait: Trait, mother: str, father: str) -> Counter:
        result = genetic_cross(trait.gene, mother, father)
        return Counter(cell.phenotype for row in result.square for cell in row)

    def breed(self, side: str, mother: dict[str, Any], father: dict[str, Any]) -> tuple[dict[str, Any] | None, Trait | None]:
        """A puppy from one random box of each trait's Punnett square, or (None, trait) if a box is lethal."""
        genotypes: dict[str, str] = {}
        sex = None
        for t in self.traits:
            result = genetic_cross(t.gene, mother["genotypes"][t.id], father["genotypes"][t.id])
            cell = self.rng.choice([c for row in result.square for c in row])
            if not cell.viable:
                return None, t
            genotypes[t.id] = cell.genotype
            if t.gene.x_linked:
                sex = cell.sex
        if sex is None:
            sex = self.rng.choice(["female", "male"])  # game rule when no trait is X-linked
        candidates = {}
        for t in self.traits:
            options = t.candidates(genotypes[t.id])
            if self.known(mother, t) and self.known(father, t):
                possible = genetic_cross(t.gene, mother["genotypes"][t.id], father["genotypes"][t.id]).genotypes
                options = [g for g in options if g in possible]
            candidates[t.id] = options
        self.pups[side] += 1
        pool = self.names[side]
        name = pool.pop(0) if pool else f"{'Pup' if side == 'student' else 'Rival pup'} {self.pups[side]}"
        puppy = {
            "id": f"{side[0]}{self.round}-{self.pups[side]}",
            "name": name,
            "side": side,
            "sex": sex,
            "born": self.round,
            "joins": self.round,
            "parents": [mother["id"], father["id"]],
            "genotypes": genotypes,
            "candidates": candidates,
        }
        self.kennels[side].append(puppy)
        return puppy, None

    # ----------------------------------------------------------------------- student

    def act(self, action: dict[str, Any]) -> None:
        # Entering a champion is free: it changes who races and does not end the round.
        if isinstance(action, dict) and action.get("type") == "enter" and not self.over:
            hound = self.hound("student", action.get("hound"))
            self.champion = hound["id"]
            self.log_event("student", "enter", {"hound": hound["id"]})
            return
        super().act(action)

    def student_moves(self) -> list[dict[str, Any]]:
        kennel = self.kennels["student"]
        moves: list[dict[str, Any]] = [{"type": "enter", "hound": h["id"]} for h in kennel if h["id"] != self.champion]
        for mother, father in self.pairs("student"):
            for t in self.predictable(mother, father):
                for counts in compositions(4, len(t.phenotypes)):
                    prediction = {p: n for p, n in zip(t.phenotypes, counts) if n}
                    moves.append({"type": "breed", "mother": mother["id"], "father": father["id"], "trait": t.id, "prediction": prediction})
        for h in kennel:
            for t in self.testable(h):
                moves.append({"type": "test_cross", "hound": h["id"], "trait": t.id})
        return moves + [{"type": "rest"}]

    def apply_student(self, action: dict[str, Any]) -> ExplanationRequest | None:
        kind = action["type"]
        if kind == "rest":
            self.last = {"round": self.round, "student": {"kind": "rest"}}
            self.log_event("student", "rest", {})
            return None
        if kind == "breed":
            return self.student_breed(action)
        if kind == "test_cross":
            return self.student_test(action)
        raise ValueError(f"unknown action type {kind!r}; use enter, breed, test_cross, or rest")

    def student_breed(self, action: dict[str, Any]) -> ExplanationRequest:
        mother = self.hound("student", action.get("mother"))
        father = self.hound("student", action.get("father"))
        if self.sex(mother) != "female" or self.sex(father) != "male":
            raise ValueError("breed a female (mother) with a male (father)")
        trait = self.trait.get(action.get("trait"))
        if trait is None or trait not in self.predictable(mother, father):
            raise ValueError("pick a trait that has arrived and whose genotype you know in both parents")
        prediction = action.get("prediction")
        if not isinstance(prediction, dict):
            raise ValueError("prediction must map each phenotype to how many of the four boxes show it")
        for p, n in prediction.items():
            if p not in trait.phenotypes or isinstance(n, bool) or not isinstance(n, int) or n < 0:
                raise ValueError(f"prediction: {p!r} must be a phenotype of {trait.name} with a whole number of boxes")
        if sum(prediction.values()) != 4:
            raise ValueError("a Punnett square has four boxes: the prediction must add up to four")
        bonus = self.reasoning_bonus(action)  # first: it may refuse the action

        mg, fg = mother["genotypes"][trait.id], father["genotypes"][trait.id]
        truth = self.square_counts(trait, mg, fg)
        guess = Counter({p: n for p, n in prediction.items() if n})
        correct = guess == truth
        self.points["student"] += (int(self.rules["bonus_points"]) if correct else 0) + bonus
        puppy, lost = self.breed("student", mother, father)
        reasoning = action.get("reasoning") or {}
        self.last = {
            "round": self.round,
            "student": {
                "kind": "breed",
                "trait": trait.id,
                "mother": mother["id"],
                "father": father["id"],
                "correct": correct,
                "points": (int(self.rules["bonus_points"]) if correct else 0) + bonus,
                "puppy": puppy and puppy["id"],
                "lost": lost is not None,
                "lost_trait": lost.id if lost is not None else None,
            },
        }
        self.log_event(
            "student",
            "breed",
            {
                "mother": mother["id"],
                "father": father["id"],
                "trait": trait.id,
                "prediction": dict(guess),
                "correct": correct,
                "bonus": bonus,
                "puppy": puppy and puppy["id"],
                "lost": lost and lost.id,
                "reasoning": {k: str(reasoning.get(k, "")) for k in ("claim", "evidence", "reasoning")},
            },
        )
        return self.breed_request(trait, mother, father, correct, puppy, lost)

    def breed_request(self, trait: Trait, mother: dict[str, Any], father: dict[str, Any], correct: bool, puppy: dict[str, Any] | None, lost: Trait | None) -> ExplanationRequest:
        mg, fg = mother["genotypes"][trait.id], father["genotypes"][trait.id]
        result = run(adapter_for(trait.gene), trait.gene, parent1=mg, parent2=fg)
        facts: dict[str, Any] = {"cross": result}
        concepts = [trait.spec["concept"]]
        fact = self.pack.facts.get(trait.spec["fact"])
        verdict = "Right!" if correct else "Not quite."
        text = f"{verdict} {mother['name']} ({mg}) × {father['name']} ({fg}) for {trait.name}: the puppies that survive show {ratio_text(result['phenotype_ratio'])}."
        claims: list[dict[str, Any]] = [
            {"field": "cross.parents", "value": [mg, fg]},
            {"field": "cross.phenotype_ratio", "value": result["phenotype_ratio"]},
        ]
        if result["lethal_fraction"] != "0":
            text += f" A share of {result['lethal_fraction']} of the boxes has a lethal genotype, and those puppies are never born."
            claims.append({"field": "cross.lethal_fraction", "value": result["lethal_fraction"]})
        if "by_sex" in result:
            female, male = result["by_sex"]["female"]["phenotype_ratio"], result["by_sex"]["male"]["phenotype_ratio"]
            text += f" Females: {ratio_text(female)}. Males: {ratio_text(male)}."
            claims += [{"field": "cross.by_sex.female.phenotype_ratio", "value": female}, {"field": "cross.by_sex.male.phenotype_ratio", "value": male}]
        if puppy is not None:
            text += f" {puppy['name']} joins the kennel."
        else:
            text += " This line ends here: the puppy was not born."
            if lost is not None and lost.id != trait.id:
                loss = run(adapter_for(lost.gene), lost.gene, parent1=mother["genotypes"][lost.id], parent2=father["genotypes"][lost.id])
                facts["loss"] = loss
                concepts.append(lost.spec["concept"])
                text += f" For {lost.name}, a share of {loss['lethal_fraction']} of the boxes is lethal, and that box was drawn."
                claims.append({"field": "loss.lethal_fraction", "value": loss["lethal_fraction"]})
        text += f" The textbook says: “{fact['quote'].rstrip('.')}.”"
        claims.append({"fact": fact["id"]})
        citations = list(dict.fromkeys([fact["passage"], trait.spec["passages"][0]]))
        misconception = None if correct else trait.spec.get("misconception")
        template: dict[str, Any] = {"habitat": f"r{self.round}-{trait.id}", "text": text, "citations": citations, "claims": claims}
        if misconception:
            template["misconception"] = misconception
        return ExplanationRequest(
            kind="breed",
            habitat=Subject(template["habitat"]),
            facts=facts,
            allowed=self.pack.allowed_passages(concepts=concepts + [fact["concept"]], misconceptions=[misconception] if misconception else [], passages=trait.spec["passages"]),
            template=template,
            brief={"trait": trait.name, "pattern": trait.gene.pattern, "mother": mg, "father": fg, "correct": correct, "puppy_born": puppy is not None},
            required_claims=("cross.phenotype_ratio",),
            textbook_facts=frozenset([fact["id"]]),
        )

    def student_test(self, action: dict[str, Any]) -> ExplanationRequest:
        hound = self.hound("student", action.get("hound"))
        trait = self.trait.get(action.get("trait"))
        if trait is None or trait not in self.testable(hound):
            raise ValueError("test cross a hound for a trait that has arrived and whose genotype you don't know yet")
        genotype = hound["genotypes"][trait.id]
        shown = trait.phenotype(genotype)
        partner = tester(trait.gene)
        result = run(adapter_for(trait.gene), trait.gene, parent1=genotype, parent2=partner)
        options = {g: r.to_dict() for g, r in test_cross(trait.gene, shown).items()}
        hound["candidates"][trait.id] = [genotype]
        self.last = {"round": self.round, "student": {"kind": "test_cross", "hound": hound["id"], "trait": trait.id, "genotype": genotype}}
        self.log_event("student", "test_cross", {"hound": hound["id"], "trait": trait.id, "genotype": genotype})

        spec = self.pack.data["test_cross"]
        fact = self.pack.facts.get(spec["fact"])
        text = (
            f"Test cross for {trait.name}: {hound['name']} ({shown}) × a tester ({partner}, {trait.phenotype(partner)}). "
            f"The offspring show {ratio_text(result['phenotype_ratio'])}, so {hound['name']} is {genotype}. "
            f"The textbook says: “{fact['quote'].rstrip('.')}.”"
        )
        template = {
            "habitat": f"r{self.round}-test-{trait.id}",
            "text": text,
            "citations": list(dict.fromkeys([fact["passage"], spec["passages"][0]])),
            "claims": [
                {"field": "tester", "value": partner},
                {"field": "result.parents", "value": [genotype, partner]},
                {"field": "result.phenotype_ratio", "value": result["phenotype_ratio"]},
                {"fact": fact["id"]},
            ],
        }
        return ExplanationRequest(
            kind="test_cross",
            habitat=Subject(template["habitat"]),
            facts={"tester": partner, "phenotype": shown, "candidates": options, "result": result},
            allowed=self.pack.allowed_passages(concepts=[spec["concept"], trait.spec["concept"], fact["concept"]], passages=spec["passages"]),
            template=template,
            brief={"trait": trait.name, "phenotype": shown, "tester": partner, "genotype": genotype},
            required_claims=("result.phenotype_ratio",),
            textbook_facts=frozenset([fact["id"]]),
        )

    # ----------------------------------------------------------------------- rival

    def puppy_value(self, mother: dict[str, Any], father: dict[str, Any]) -> Fraction:
        """Expected racing points of a puppy over every event (0 if it is not born), from the calculator."""
        alive, value = Fraction(1), Fraction(0)
        for t in self.traits:
            result = genetic_cross(t.gene, mother["genotypes"][t.id], father["genotypes"][t.id])
            alive *= 1 - result.lethal_fraction
            if self.arrived(t, self.round + 1):
                for phenotype, p in result.phenotypes().items():
                    value += p * sum(t.points(phenotype, e["id"]) for e in self.race_events)
        return alive * value

    def opponent_moves(self) -> list[dict[str, Any]]:
        moves = [
            {"id": f"breed:{m['id']}:{f['id']}", "mother": m["id"], "father": f["id"], "score": str(self.puppy_value(m, f))}
            for m, f in self.pairs("rival")
        ]
        return moves + [{"id": "pass"}]

    def apply_opponent_move(self, move_id: str, source: str) -> None:
        if move_id == "pass":
            self.last["rival"] = {"kind": "pass"}
            self.log_event("opponent", "pass", {}, source=source)
            return
        parts = move_id.split(":")
        if len(parts) != 3 or parts[0] != "breed":
            raise ValueError(f"{move_id!r} is not a legal move this turn")
        mother, father = self.hound("rival", parts[1]), self.hound("rival", parts[2])
        if self.sex(mother) != "female" or self.sex(father) != "male":
            raise ValueError(f"{move_id!r} is not a legal move this turn")
        puppy, lost = self.breed("rival", mother, father)
        self.last["rival"] = {"kind": "breed", "mother": mother["id"], "father": father["id"], "puppy": puppy and puppy["id"], "lost": lost is not None}
        self.log_event("opponent", "breed", {"mother": mother["id"], "father": father["id"], "puppy": puppy and puppy["id"], "lost": lost and lost.id}, source=source)

    # ----------------------------------------------------------------------- end of round

    def end_round(self) -> None:
        event = self.event()
        mine = [h for h in self.kennels["student"] if h["born"] < self.round]
        champ = next((h for h in mine if h["id"] == self.champion), mine[0] if mine else None)
        theirs = [h for h in self.kennels["rival"] if h["born"] < self.round]
        rival = max(theirs, key=lambda h: (self.race_score(h, event["id"]), self.total_score(h)), default=None)
        s = self.race_score(champ, event["id"]) if champ else None
        r = self.race_score(rival, event["id"]) if rival else None
        # Equal event scores go to the higher total over every event (a photo finish); still equal is a dead heat.
        mine_key = (s, self.total_score(champ)) if champ else None
        their_key = (r, self.total_score(rival)) if rival else None
        winner = "tie"
        if mine_key is not None and (their_key is None or mine_key > their_key):
            winner = "student"
        elif their_key is not None and (mine_key is None or their_key > mine_key):
            winner = "opponent"
        if winner != "tie":
            self.points[winner] += int(self.rules["race_points"])
        race = {
            "round": self.round,
            "event": event["id"],
            "student": champ and {"id": champ["id"], "name": champ["name"], "score": s},
            "rival": rival and {"id": rival["id"], "name": rival["name"], "score": r},
            "winner": winner,
            "photo_finish": s is not None and s == r and winner != "tie",
        }
        self.races.append(race)
        self.last["race"] = race
        self.log_event("system", "race", race)

        left = []
        for side in SIDES:
            for h in list(self.kennels[side]):
                if self.fading(h) and self.round - h["born"] >= int(self.rules["onset_age"]):
                    self.kennels[side].remove(h)
                    left.append({"side": side, "id": h["id"], "name": h["name"], "why": "fade"})
            joining = [h for h in self.waiting[side] if h["joins"] <= self.round + 1]
            for h in joining:
                self.waiting[side].remove(h)
                self.kennels[side].append(h)
            keep = {h["id"] for h in joining} | {h["id"] for h in self.kennels[side] if h["born"] == self.round}
            if side == "student" and self.champion:
                keep.add(self.champion)  # the entered champion never retires to make room
            while len(self.kennels[side]) > int(self.rules["kennel_size"]):
                old = min((h for h in self.kennels[side] if h["id"] not in keep), key=lambda h: h["born"], default=None)
                if old is None:
                    break
                self.kennels[side].remove(old)
                left.append({"side": side, "id": old["id"], "name": old["name"], "why": "room"})
            if joining:
                self.last.setdefault("joined", []).extend({"side": side, "id": h["id"], "name": h["name"]} for h in joining)
        if left:
            self.last["left"] = left
            self.log_event("system", "retired", {"hounds": left})
        if self.champion not in {h["id"] for h in self.kennels["student"]}:
            self.champion = self.kennels["student"][0]["id"] if self.kennels["student"] else None

    def fading(self, hound: dict[str, Any]) -> bool:
        return any(t.late and self.arrived(t) and t.phenotype(hound["genotypes"][t.id]) == t.late for t in self.traits)

    # ----------------------------------------------------------------------- view

    def scores(self) -> dict[str, int]:
        return dict(self.points)

    def hound_view(self, h: dict[str, Any], mine: bool) -> dict[str, Any]:
        traits = {}
        for t in self.traits:
            if not self.arrived(t):
                continue
            g = h["genotypes"][t.id]
            shown = t.phenotype(g)
            entry: dict[str, Any] = {"phenotype": shown, "level": t.viable.index(shown), "levels": len(t.viable)}
            if mine:
                known = self.known(h, t)
                entry["genotype"] = g if known else None
                entry["gametes"] = list(gametes(t.gene, g)) if known else None
                entry["testable"] = t in self.testable(h)
            traits[t.id] = entry
        view = {
            "id": h["id"],
            "name": h["name"],
            "sex": self.sex(h),
            "age": self.round - h["born"],
            "puppy": h["parents"] is not None,
            "traits": traits,
            "race": {e["id"]: self.race_score(h, e["id"]) for e in self.race_events},
        }
        if self.fading(h):
            view["retires_in"] = max(0, int(self.rules["onset_age"]) - (self.round - h["born"]))
        return view

    def view_state(self) -> dict[str, Any]:
        def trait_view(t: Trait) -> dict[str, Any]:
            try:
                partner = tester(t.gene)
                test = {"genotype": partner, "phenotype": t.phenotype(partner)}
            except GeneticsError:
                test = None
            return {
                "id": t.id,
                "name": t.name,
                "pattern": PATTERN_LABELS.get(t.gene.pattern, t.gene.pattern),
                "draw": t.spec.get("draw", "mark"),
                "arrives": t.arrives,
                "arrived": self.arrived(t),
                "phenotypes": t.phenotypes,
                "viable": t.viable,
                "x_linked": t.gene.x_linked,
                "tester": test,
            }

        full = len(self.kennels["student"]) >= int(self.rules["kennel_size"])
        oldest = min((h for h in self.kennels["student"] if h["id"] != self.champion), key=lambda h: h["born"], default=None) if full else None
        upcoming = sorted({t.arrives for t in self.traits if t.arrives > self.round} | {h["joins"] for h in self.waiting["student"]})
        return {
            "species": self.pack.data["species"],
            "events": self.race_events,
            "event": self.event() if self.round <= int(self.rules["rounds"]) else None,
            "traits": [trait_view(t) for t in self.traits],
            "kennel": [self.hound_view(h, True) for h in self.kennels["student"]],
            "rival": [self.hound_view(h, False) for h in self.kennels["rival"]],
            "champion": self.champion,
            "retires_next": oldest and oldest["id"],
            "next_arrival": upcoming[0] if upcoming else None,
            "arrivals": [{"round": t.arrives, "trait": t.name} for t in self.traits if t.arrives > self.round],
            "joining": [{"round": h["joins"], "name": h["name"]} for h in self.waiting["student"]],
            "last": self.last,
            "races": self.races,
        }


def validate_pack(pack: Any) -> list[str]:
    """Problems only this engine can find: genes, racing points, hounds, and references between parts."""
    problems: list[str] = []
    data = pack.data
    traits: list[Trait] = []
    events = [e["id"] for e in data["events"]]
    if len(events) != len(set(events)):
        problems.append("event ids must be unique")
    ids = [t["id"] for t in data["traits"]]
    if len(ids) != len(set(ids)):
        problems.append("trait ids must be unique")
    for spec in data["traits"]:
        where = f"traits[{spec['id']}]"
        concept = pack.concepts.get(spec["concept"])
        if concept is None or not concept.get("adapter"):
            problems.append(f"{where}: concept {spec['concept']!r} must exist and have an adapter")
            continue
        try:
            trait = Trait(spec)
            if adapter_for(trait.gene) != concept["adapter"]:
                problems.append(f"{where}: gene pattern {trait.gene.pattern!r} does not match concept {spec['concept']!r} ({concept['adapter']})")
        except GeneticsError as err:
            problems.append(f"{where}: {err}")
            continue
        traits.append(trait)
        missing = [p for p in spec["passages"] if p not in concept["passages"]]
        if missing:
            problems.append(f"{where}: passages {missing} are not passages of concept {spec['concept']!r}")
        if spec["fact"] not in pack.facts:
            problems.append(f"{where}: unknown fact {spec['fact']!r}")
        misconception = spec.get("misconception")
        if misconception is not None and pack.misconceptions.get(misconception, {}).get("concept") != spec["concept"]:
            problems.append(f"{where}: misconception {misconception!r} must be one of concept {spec['concept']!r}")
        for phenotype in trait.viable:
            row = spec["race"].get(phenotype)
            if row is None:
                problems.append(f"{where}: race has no points for phenotype {phenotype!r}")
            elif set(row) - set(events):
                problems.append(f"{where}: race[{phenotype!r}] names unknown events {sorted(set(row) - set(events))}")
        extra = set(spec["race"]) - set(trait.viable)
        if extra:
            problems.append(f"{where}: race names phenotypes that no living hound shows: {sorted(extra)}")
        if not 1 <= int(spec.get("arrives", 1)) <= Game.RULES["rounds"]:
            problems.append(f"{where}: arrives must be a round from 1 to {Game.RULES['rounds']}")
    if traits and min(t.arrives for t in traits) != 1:
        problems.append("at least one trait must arrive in round 1")
    if sum(t.gene.x_linked for t in traits) > 1:
        problems.append("at most one trait may be X-linked (it decides each puppy's sex)")
    test = data["test_cross"]
    concept = pack.concepts.get(test["concept"])
    if concept is None or concept.get("adapter") != "test_cross":
        problems.append(f"test_cross: concept {test['concept']!r} must use the test_cross adapter")
    elif [p for p in test["passages"] if p not in concept["passages"]]:
        problems.append(f"test_cross: passages must be passages of concept {test['concept']!r}")
    if test["fact"] not in pack.facts:
        problems.append(f"test_cross: unknown fact {test['fact']!r}")
    if len(traits) != len(data["traits"]):
        return problems
    seen: set[str] = set()
    for side in SIDES:
        kennel = data["kennels"][side]
        sexes = set()
        for h in kennel:
            where = f"kennels.{side}[{h['id']}]"
            if h["id"] in seen:
                problems.append(f"{where}: hound ids must be unique")
            seen.add(h["id"])
            for t in traits:
                g = h["genotypes"].get(t.id)
                if g is None:
                    problems.append(f"{where}: no genotype for trait {t.id!r}")
                    continue
                try:
                    g = t.gene.genotype(g)
                except GeneticsError as err:
                    problems.append(f"{where}: {err}")
                    continue
                if g in t.gene.lethal:
                    problems.append(f"{where}: {g} is lethal for {t.id!r}, so this hound could not be born")
                if t.gene.x_linked and t.gene.sex(g) != h["sex"]:
                    problems.append(f"{where}: sex is {h['sex']!r} but the X-linked genotype {g} is {t.gene.sex(g)}")
            if int(h.get("joins", 1)) <= 1:
                sexes.add(h["sex"])
        if sexes != {"female", "male"}:
            problems.append(f"kennels.{side}: needs at least one female and one male from round 1")
    return problems
