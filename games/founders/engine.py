"""Founders rules engine.

A round:
    1. The student may answer a pending trade offer (free), then takes one action:
       breed (with a prediction), recruit, test cross, or pass.
    2. The opponent takes one action.
    3. Every settled colony whose phenotype matches its habitat produces 1 supply.
    4. Late-onset lethal colonies past their onset age die.
    5. Every few rounds the opponent offers a trade.

Breeding is the core loop. The student picks two colonies of the same gene and a free
hex of a matching, unlocked habitat, then predicts: the genotypes they think the
parents have, and the offspring phenotype ratio (by sex for X-linked genes). The
offspring is sampled from core.genetics. It settles the hex only if it shows the
habitat's required phenotype; otherwise it joins the harbor as a new breeding colony
and the hex stays open. A correct prediction earns a bonus; a wrong one pays the
opponent and lets it contest the settlement. Either way the opponent
explains the cross and cites the textbook.

The opponent is scripted (games/founders/opponent.py) and takes one action chosen from
`opponent_moves()`. Its explanations are templates from explain.py; each one runs
through the Grounding post-check (grounding.py) before it is logged.

Genotypes are hidden unless the phenotype gives them away, the animal is a certified
pool breeder, a test cross revealed it, or the opponent's explanation of a cross named it.
"""

from __future__ import annotations

import random
import uuid
from dataclasses import asdict, dataclass
from fractions import Fraction
from typing import Any

from core.genetics import CrossResult, Gene, GeneticsError, consistent_genotypes, cross, tester

from . import explain
from .grounding import ExplanationRequest, allowed_passages, check
from .pack import FoundersPack, Habitat

SIDES = ("student", "opponent")

RULES: dict[str, Any] = {
    "rounds": 16,
    "starting_supplies": 4,
    "recruit_cost": 2,
    "test_cross_cost": 1,
    "test_cross_offspring": 4,
    "trade_price": 2,
    "trade_every": 3,
    "prediction_bonus": 2,
    "reasoning_bonus": 1,
    "reasoning_min_chars": 15,
    "contest_rounds": 2,
    "contest_reward": 2,
    "settlement_points": 2,
    "opponent_min_chance": Fraction(1, 4),
}


class ActionError(ValueError):
    """An illegal action; the game state is unchanged."""


@dataclass
class Colony:
    id: str
    owner: str
    gene: str
    genotype: str
    hex: str | None  # None means at the owner's harbor
    born_round: int
    origin: str  # start, pool, bred, trade
    revealed: bool = False
    contested_until: int = 0


class Game:
    def __init__(self, pack: FoundersPack, seed: int | None = None, game_id: str | None = None):
        self.pack = pack
        self.id = game_id or uuid.uuid4().hex[:12]
        self.seed = seed if seed is not None else random.randrange(2**31)
        self.rng = random.Random(self.seed)
        self.round = 1
        self.over = False
        self.colonies: dict[str, Colony] = {}
        self.supplies = {side: RULES["starting_supplies"] for side in SIDES}
        self.produced: dict[str, dict[str, int]] = {side: {} for side in SIDES}
        self.settlements = {side: 0 for side in SIDES}
        self.pending_trade: dict[str, Any] | None = None
        self.trades_offered: list[int] = []
        self.events: list[dict[str, Any]] = []
        self._next_colony = 1

        for side in SIDES:
            for start in pack.data["starting_colonies"][side]:
                self._add_colony(side, start["gene"], start["genotype"], None, "start")
        self._log("system", "start", {"seed": self.seed, "rules": _jsonable(RULES)})

    # ----------------------------------------------------------------------- queries

    def gene(self, colony: Colony) -> Gene:
        return self.pack.genes[colony.gene]

    def age(self, colony: Colony) -> int:
        return self.round - colony.born_round

    def visible_phenotype(self, colony: Colony) -> str:
        return self._phenotype_at_age(colony.gene, colony.genotype, self.age(colony))

    def _phenotype_at_age(self, gene_id: str, genotype: str, age: int) -> str:
        gene = self.pack.genes[gene_id]
        onset = self.pack.onset(gene_id)
        if gene.pattern == "dominant_lethal" and onset is not None and age < onset:
            normal = gene.alleles[-1]
            return gene.phenotypes[f"{normal}/{normal}"]
        return gene.phenotypes[genotype]

    def candidates(self, colony: Colony) -> list[str]:
        """Genotypes the student cannot yet rule out for this colony."""
        if colony.revealed:
            return [colony.genotype]
        gene = self.gene(colony)
        visible, sex, age = self.visible_phenotype(colony), gene.sex(colony.genotype), self.age(colony)
        return [
            g
            for g in gene.viable_genotypes()
            if gene.sex(g) == sex and self._phenotype_at_age(colony.gene, g, age) == visible
        ]

    def known(self, colony: Colony) -> bool:
        return len(self.candidates(colony)) == 1

    def unlocked_tier(self) -> int:
        return self.pack.unlocked_tier(self.settlements["student"])

    def occupied(self) -> dict[str, Colony]:
        return {c.hex: c for c in self.colonies.values() if c.hex}

    def free_hexes(self, gene_id: str, side: str) -> list[str]:
        """Free hexes of unlocked habitats for this gene, nearest to the side's harbor first."""
        occupied = self.occupied()
        tier = self.unlocked_tier()
        hexes = [
            hid
            for hid, hex_ in self.pack.hexes.items()
            if hid not in occupied
            and (habitat := self.pack.habitat_at(hid)) is not None
            and habitat.gene == gene_id
            and habitat.tier <= tier
        ]
        harbor = self.pack.hexes[self.pack.harbors[side]]
        return sorted(hexes, key=lambda hid: (_distance(self.pack.hexes[hid], harbor), hid))

    def producing(self, colony: Colony) -> bool:
        habitat = self.pack.habitat_at(colony.hex) if colony.hex else None
        return (
            habitat is not None
            and habitat.gene == colony.gene
            and self.visible_phenotype(colony) == habitat.required_phenotype
            and colony.contested_until < self.round
        )

    def scores(self) -> dict[str, int]:
        return {
            side: self.supplies[side]
            + RULES["settlement_points"] * sum(1 for c in self.colonies.values() if c.owner == side and self.producing(c))
            for side in SIDES
        }

    # ----------------------------------------------------------------------- student actions

    def act(self, action: dict[str, Any]) -> None:
        """Apply one student action. Every action except answering a trade ends the round."""
        if self.over:
            raise ActionError("the game is over")
        kind = action.get("type")
        if kind == "trade":
            self._answer_trade(bool(action.get("accept")))
            return
        if kind == "breed":
            self._student_breed(action)
        elif kind == "recruit":
            self._recruit("student", _require(action, "pool_index"))
        elif kind == "test_cross":
            self._test_cross(_require(action, "colony"))
        elif kind == "pass":
            self._log("student", "pass", {})
        else:
            raise ActionError(f"unknown action type {kind!r}; use breed, recruit, test_cross, trade, or pass")
        self._end_round()

    def _student_breed(self, action: dict[str, Any]) -> None:
        a = self._own(_require(action, "parent1"), "student")
        b = self._own(_require(action, "parent2"), "student")
        hex_id = _require(action, "hex")
        habitat, gene, result = self._check_breed(a, b, hex_id, "student")
        evaluation = self._evaluate(gene, a, b, _require(action, "prediction"), result)
        reasoning = action.get("reasoning") or {}

        parents = tuple({"phenotype": self.visible_phenotype(c), "genotype": c.genotype} for c in (a, b))
        child = self._breed("student", a, b, hex_id, result)
        a.revealed = b.revealed = child.revealed = True  # the explanation names all three

        bonus = 0
        if evaluation["correct"]:
            bonus += RULES["prediction_bonus"]
        else:
            self.supplies["opponent"] += RULES["contest_reward"]
            if child.hex:
                child.contested_until = self.round + RULES["contest_rounds"]
        if _complete_reasoning(reasoning):
            bonus += RULES["reasoning_bonus"]
        self.supplies["student"] += bonus

        offspring = {"phenotype": self.visible_phenotype(child), "genotype": child.genotype}
        self._log(
            "student",
            "breed",
            {
                "parents": [a.id, b.id],
                "hex": hex_id,
                "habitat": habitat.id,
                "gene": a.gene,
                "child": child.id,
                "settled": child.hex is not None,
                "offspring": offspring,
                "evaluation": _jsonable(evaluation),
                "reasoning": {k: str(reasoning.get(k, "")) for k in ("claim", "evidence", "reasoning")},
                "bonus": bonus,
                "contested": not evaluation["correct"],
                "result": result.to_dict(),
            },
        )
        settled = child.hex is not None
        misconceptions = list(evaluation["misconceptions"])
        self._explain(
            ExplanationRequest(
                kind="breed",
                habitat=habitat,
                facts={"adapter": self.pack.concepts[habitat.concept]["adapter"], **result.to_dict()},
                allowed=allowed_passages(self.pack, habitat, misconceptions=[*misconceptions, *habitat.opponent_targets]),
                template=explain.explain_breed(self.pack, habitat, gene, parents, result, offspring, evaluation, settled),
                required_claims=tuple(c["field"] for c in explain.ratio_claims(gene, result)),
            )
        )

    def _evaluate(
        self, gene: Gene, a: Colony, b: Colony, prediction: dict[str, Any], result: CrossResult
    ) -> dict[str, Any]:
        assumed = prediction.get("assumed")
        if not isinstance(assumed, list) or len(assumed) != 2:
            raise ActionError("prediction.assumed must list the two genotypes you think the parents have")
        try:
            assumed = [gene.genotype(g) for g in assumed]
        except GeneticsError as e:
            raise ActionError(str(e)) from None
        for colony, genotype in zip((a, b), assumed):
            if genotype not in self.candidates(colony):
                raise ActionError(f"{genotype} cannot be colony {colony.id}: it looks {self.visible_phenotype(colony)}")
        try:
            assumed_result = cross(gene, *assumed)
        except GeneticsError as e:
            raise ActionError(str(e)) from None

        predicted = _parse_prediction(gene, prediction)
        actual = explain.distributions(gene, result)
        male = next((c for c in (a, b) if gene.sex(c.genotype) == "male"), None)
        correct = predicted == actual
        return {
            "assumed": assumed,
            "predicted": predicted,
            "actual": actual,
            "correct": correct,
            "punnett_correct": predicted == explain.distributions(gene, assumed_result),
            "inference_correct": tuple(assumed) == (a.genotype, b.genotype),
            "misconceptions": [] if correct else explain.diagnose(
                self.pack,
                gene,
                (a.genotype, b.genotype),
                (assumed[0], assumed[1]),
                predicted,
                assumed_result,
                self.visible_phenotype(male) if male else None,
            ),
        }

    def _recruit(self, side: str, index: Any) -> None:
        pool = self.pack.data["parent_pool"]
        if not isinstance(index, int) or not 0 <= index < len(pool):
            raise ActionError(f"no pool animal {index!r}")
        entry = pool[index]
        if entry["tier"] > self.unlocked_tier():
            raise ActionError(f"pool animal {index} unlocks at tier {entry['tier']}")
        if self.supplies[side] < RULES["recruit_cost"]:
            raise ActionError(f"recruiting costs {RULES['recruit_cost']} supplies")
        self.supplies[side] -= RULES["recruit_cost"]
        colony = self._add_colony(side, entry["gene"], entry["genotype"], None, "pool", revealed=True)
        self._log(side, "recruit", {"colony": colony.id, "gene": colony.gene, "phenotype": self.visible_phenotype(colony)})

    def _test_cross(self, colony_id: Any) -> None:
        colony = self._own(colony_id, "student")
        gene = self.gene(colony)
        if colony.gene not in self.pack.data.get("test_cross", {}).get("genes", []):
            raise ActionError(f"{gene.name} cannot be test-crossed in this pack")
        if gene.sex(colony.genotype) == "male":
            raise ActionError("a male shows his only X-linked allele, so a test cross tells you nothing new")
        if self.known(colony):
            raise ActionError("you already know this colony's genotype")
        if self.supplies["student"] < RULES["test_cross_cost"]:
            raise ActionError(f"a test cross costs {RULES['test_cross_cost']} supply")
        self.supplies["student"] -= RULES["test_cross_cost"]

        partner = tester(gene)
        result = cross(gene, colony.genotype, partner)
        observed = [gene.phenotypes[self._sample(result.genotypes)] for _ in range(RULES["test_cross_offspring"])]
        phenotype = self.visible_phenotype(colony)
        before = self.candidates(colony)
        consistent = consistent_genotypes(gene, phenotype, observed)
        if len(consistent) == 1:
            colony.revealed = True
        habitat = self.pack.habitat_for_gene(colony.gene)
        self._log(
            "student",
            "test_cross",
            {"colony": colony.id, "tester": partner, "observed": observed, "consistent": consistent},
        )
        concept = self.pack.data["test_cross"]["concept"]
        self._explain(
            ExplanationRequest(
                kind="test_cross",
                habitat=habitat,
                facts={
                    "adapter": "test_cross",
                    "phenotype": phenotype,
                    "tester": partner,
                    "observed": observed,
                    "consistent": consistent,
                    "candidates": {g: cross(gene, g, partner).to_dict() for g in before},
                },
                allowed=allowed_passages(self.pack, habitat, concepts=[concept], misconceptions=["all-dominant-proves-homozygous"]),
                template=explain.explain_test_cross(self.pack, habitat, phenotype, partner, observed, consistent),
            )
        )

    def _answer_trade(self, accept: bool) -> None:
        offer = self.pending_trade
        if offer is None:
            raise ActionError("there is no trade offer to answer")
        if accept and self.supplies["student"] < offer["price"]:
            raise ActionError(f"the trade costs {offer['price']} supplies")
        self.pending_trade = None
        if not accept:
            self._log("student", "trade", {"accepted": False})
            return
        self.supplies["student"] -= offer["price"]
        self.supplies["opponent"] += offer["price"]
        colony = self._add_colony("student", offer["gene"], offer["genotype"], None, "trade")
        self._log(
            "student",
            "trade",
            {"accepted": True, "colony": colony.id, "phenotype": self.visible_phenotype(colony), "misconception": offer["misconception"]},
        )

    # ----------------------------------------------------------------------- shared mechanics

    def _check_breed(self, a: Colony, b: Colony, hex_id: str, side: str) -> tuple[Habitat, Gene, CrossResult]:
        if a.id == b.id:
            raise ActionError("pick two different colonies")
        if a.gene != b.gene:
            raise ActionError("both parents must be tracked at the same gene")
        habitat = self.pack.habitat_at(hex_id)
        if habitat is None:
            raise ActionError(f"{hex_id} is not a habitat hex")
        if hex_id in self.occupied():
            raise ActionError(f"{hex_id} is already settled")
        if habitat.gene != a.gene:
            raise ActionError(f"{habitat.name} needs {self.pack.genes[habitat.gene].name}, not {self.gene(a).name}")
        if habitat.tier > self.unlocked_tier():
            raise ActionError(f"{habitat.name} unlocks at tier {habitat.tier}")
        gene = self.gene(a)
        try:
            result = cross(gene, a.genotype, b.genotype)
        except GeneticsError as e:
            raise ActionError(str(e)) from None
        return habitat, gene, result

    def _breed(self, side: str, a: Colony, b: Colony, hex_id: str, result: CrossResult) -> Colony:
        """Sample an offspring; it settles `hex_id` only if it fits the habitat, else stays at the harbor."""
        child = self._add_colony(side, a.gene, self._sample(result.genotypes), None, "bred")
        if self.visible_phenotype(child) == self.pack.habitat_at(hex_id).required_phenotype:
            child.hex = hex_id
            self.settlements[side] += 1
        return child

    def _opponent_breed(self, a: Colony, b: Colony, hex_id: str, chance: Fraction) -> None:
        child = self._breed("opponent", a, b, hex_id, cross(self.gene(a), a.genotype, b.genotype))
        self._log(
            "opponent",
            "breed",
            {
                "hex": hex_id,
                "habitat": self.pack.habitat_at(hex_id).id,
                "phenotype": self.visible_phenotype(child),
                "settled": child.hex is not None,
                "chance": str(chance),
            },
        )

    def _sample(self, distribution: dict[str, Fraction]) -> str:
        roll = Fraction(self.rng.random())
        total = Fraction(0)
        for genotype, p in distribution.items():
            total += p
            if roll < total:
                return genotype
        return next(reversed(distribution))

    def _add_colony(self, owner: str, gene: str, genotype: str, hex_id: str | None, origin: str, revealed: bool = False) -> Colony:
        colony = Colony(
            id=f"c{self._next_colony}",
            owner=owner,
            gene=gene,
            genotype=self.pack.genes[gene].genotype(genotype),
            hex=hex_id,
            born_round=self.round,
            origin=origin,
            revealed=revealed,
        )
        self._next_colony += 1
        self.colonies[colony.id] = colony
        return colony

    def _own(self, colony_id: Any, side: str) -> Colony:
        colony = self.colonies.get(colony_id) if isinstance(colony_id, str) else None
        if colony is None or colony.owner != side:
            raise ActionError(f"you have no colony {colony_id!r}")
        return colony

    # ----------------------------------------------------------------------- round structure

    def _end_round(self) -> None:
        from .opponent import scripted_turn  # the opponent module imports the engine

        scripted_turn(self)
        self._produce()
        self._onsets()
        if self.pending_trade and self.pending_trade["round"] < self.round:
            self.pending_trade = None
        self.round += 1
        if self.round > RULES["rounds"]:
            self.over = True
            scores = self.scores()
            winner = max(scores, key=scores.get) if scores["student"] != scores["opponent"] else "tie"
            self._log("system", "game_over", {"scores": scores, "winner": winner})
        elif self.round % RULES["trade_every"] == 0:
            self._offer_trade()

    def _produce(self) -> None:
        produced: dict[str, dict[str, int]] = {side: {} for side in SIDES}
        for colony in self.colonies.values():
            if self.producing(colony):
                resource = self.pack.habitat_at(colony.hex).resource
                self.supplies[colony.owner] += 1
                tally = self.produced[colony.owner]
                tally[resource] = tally.get(resource, 0) + 1
                produced[colony.owner][resource] = produced[colony.owner].get(resource, 0) + 1
        if any(produced.values()):
            self._log("system", "production", produced)

    def _onsets(self) -> None:
        for colony in list(self.colonies.values()):
            gene = self.gene(colony)
            onset = self.pack.onset(colony.gene)
            if gene.pattern != "dominant_lethal" or onset is None:
                continue
            if self.age(colony) + 1 >= onset and gene.phenotypes[colony.genotype] != self._phenotype_at_age(colony.gene, colony.genotype, 0):
                del self.colonies[colony.id]
                self._log("system", "onset", {"colony": colony.id, "owner": colony.owner, "genotype": colony.genotype})
                if colony.owner == "student":
                    habitat = self.pack.habitat_for_gene(colony.gene)
                    template = explain.explain_onset(self.pack, habitat, colony.genotype)
                    self._explain(
                        ExplanationRequest(
                            kind="onset",
                            habitat=habitat,
                            facts={"genotype": colony.genotype},
                            allowed=allowed_passages(self.pack, habitat, misconceptions=[template["misconception"]]),
                            template=template,
                        )
                    )

    def _trade_options(self) -> list[int]:
        tier = self.unlocked_tier()
        return [
            index
            for index, offer in enumerate(self.pack.data["trade_offers"])
            if index not in self.trades_offered
            and (habitat := self.pack.habitat_for_gene(offer["gene"])) is not None
            and habitat.tier <= tier
        ]

    def _offer_trade(self) -> None:
        options = self._trade_options()
        if not options:
            return
        index = options[0]
        offer = self.pack.data["trade_offers"][index]
        self.trades_offered.append(index)
        self.pending_trade = {**offer, "index": index, "price": RULES["trade_price"], "round": self.round}
        phenotype = self._phenotype_at_age(offer["gene"], offer["genotype"], 0)
        self._log("opponent", "trade_offer", {"gene": offer["gene"], "phenotype": phenotype, "price": RULES["trade_price"], "text": explain.trade_pitch(phenotype, RULES["trade_price"])})

    def _explain(self, request: ExplanationRequest) -> None:
        """Show the student the templated explanation, logging its Grounding post-check as a "grounding" event."""
        problems = check(self.pack, request, request.template)
        seq = self._log("opponent", "explanation", request.template)
        self._log(
            "system",
            "grounding",
            {"explanation": seq, "kind": request.kind, "habitat": request.habitat.id, "passed": not problems, "problems": problems},
        )

    def _log(self, actor: str, kind: str, data: dict[str, Any]) -> int:
        event = {"seq": len(self.events) + 1, "round": self.round, "actor": actor, "kind": kind, "data": data}
        self.events.append(event)
        return event["seq"]

    # ----------------------------------------------------------------------- opponent moves

    def opponent_moves(self) -> list[dict[str, Any]]:
        """Every legal opponent action this turn: breeds (with the adapter's chance of fitting), recruits, and pass.

        The opponent plays the house, so it sees its own true genotypes.
        """
        moves: list[dict[str, Any]] = []
        own = sorted((c for c in self.colonies.values() if c.owner == "opponent"), key=lambda c: int(c.id[1:]))
        seen: set[tuple[str, str, str]] = set()
        for i, a in enumerate(own):
            for b in own[i + 1:]:
                hexes = self.free_hexes(a.gene, "opponent") if a.gene == b.gene else []
                if not hexes or (a.genotype, b.genotype, hexes[0]) in seen:
                    continue
                habitat = self.pack.habitat_at(hexes[0])
                try:
                    result = cross(self.gene(a), a.genotype, b.genotype)
                except GeneticsError:
                    continue  # e.g. two females of an X-linked gene
                seen.add((a.genotype, b.genotype, hexes[0]))
                moves.append(
                    {
                        "id": f"breed:{a.id}+{b.id}@{hexes[0]}",
                        "type": "breed",
                        "gene": a.gene,
                        "parents": [{"colony": c.id, "genotype": c.genotype, "phenotype": self.visible_phenotype(c)} for c in (a, b)],
                        "hex": hexes[0],
                        "habitat": habitat.id,
                        "required_phenotype": habitat.required_phenotype,
                        "chance": str(result.probability(phenotype=habitat.required_phenotype)),
                    }
                )
        if self.supplies["opponent"] >= RULES["recruit_cost"]:
            tier = self.unlocked_tier()
            for index, entry in enumerate(self.pack.data["parent_pool"]):
                if entry["tier"] <= tier:
                    moves.append(
                        {
                            "id": f"recruit:{index}",
                            "type": "recruit",
                            "gene": entry["gene"],
                            "genotype": entry["genotype"],
                            "phenotype": self._phenotype_at_age(entry["gene"], entry["genotype"], 0),
                            "cost": RULES["recruit_cost"],
                        }
                    )
        moves.append({"id": "pass", "type": "pass"})
        return moves

    def apply_opponent_move(self, move_id: str) -> None:
        """Apply one legal opponent action by id; anything else raises ActionError."""
        move = next((m for m in self.opponent_moves() if m["id"] == move_id), None)
        if move is None:
            raise ActionError(f"{move_id!r} is not a legal move this turn")
        if move["type"] == "breed":
            a, b = (self.colonies[p["colony"]] for p in move["parents"])
            self._opponent_breed(a, b, move["hex"], Fraction(move["chance"]))
        elif move["type"] == "recruit":
            self._recruit("opponent", int(move_id.split(":")[1]))
        else:
            self._log("opponent", "pass", {})

    # ----------------------------------------------------------------------- student view

    def view(self) -> dict[str, Any]:
        """Everything the student may see; opponent genotypes and hidden alleles stay hidden."""
        tier = self.unlocked_tier()
        occupied = self.occupied()
        pending = None
        if self.pending_trade:
            offer = self.pending_trade
            gene = self.pack.genes[offer["gene"]]
            pending = {
                "gene": offer["gene"],
                "phenotype": self._phenotype_at_age(offer["gene"], offer["genotype"], 0),
                "sex": gene.sex(offer["genotype"]),
                "price": offer["price"],
            }
        return {
            "id": self.id,
            "round": self.round,
            "rounds": RULES["rounds"],
            "over": self.over,
            "rules": _jsonable(RULES),
            "unlocked_tier": tier,
            "tiers": self.pack.tiers,
            "supplies": dict(self.supplies),
            "scores": self.scores(),
            "settlements": dict(self.settlements),
            "produced": self.produced,
            "species": self.pack.data["species"],
            "license": self.pack.data["license"],
            "genes": {
                gid: {
                    "name": gene.name,
                    "pattern": gene.pattern,
                    "alleles": list(gene.alleles),
                    "x_linked": gene.x_linked,
                    "phenotypes": list(dict.fromkeys(gene.phenotypes[g] for g in gene.viable_genotypes())),
                    "test_crossable": gid in self.pack.data.get("test_cross", {}).get("genes", []),
                }
                for gid, gene in self.pack.genes.items()
            },
            "habitats": [
                {**asdict(h), "unlocked": h.tier <= tier, "concept_name": self.pack.concepts[h.concept]["name"]}
                for h in self.pack.habitats.values()
            ],
            "map": {
                "radius": self.pack.data["map"]["radius"],
                "harbors": self.pack.harbors,
                "hexes": [{**h, "colony": occupied[h["id"]].id if h["id"] in occupied else None} for h in self.pack.data["map"]["hexes"]],
            },
            "colonies": [self._colony_view(c) for c in self.colonies.values()],
            "pool": [
                {"index": i, "gene": e["gene"], "genotype": e["genotype"], "phenotype": self._phenotype_at_age(e["gene"], e["genotype"], 0), "tier": e["tier"]}
                for i, e in enumerate(self.pack.data["parent_pool"])
                if e["tier"] <= tier
            ],
            "pending_trade": pending,
            "events": self.events,
        }

    def _colony_view(self, colony: Colony) -> dict[str, Any]:
        gene = self.gene(colony)
        mine = colony.owner == "student"
        onset = self.pack.onset(colony.gene) if gene.pattern == "dominant_lethal" else None
        return {
            "id": colony.id,
            "owner": colony.owner,
            "gene": colony.gene,
            "phenotype": self.visible_phenotype(colony),
            "sex": gene.sex(colony.genotype),
            "hex": colony.hex,
            "origin": colony.origin,
            "age": self.age(colony),
            "onset_turns": onset,
            "producing": self.producing(colony),
            "contested": colony.contested_until >= self.round,
            "genotype": colony.genotype if mine and self.known(colony) else None,
            "candidates": self.candidates(colony) if mine else None,
        }


# --------------------------------------------------------------------------- helpers


def _parse_prediction(gene: Gene, prediction: dict[str, Any]) -> dict[str, dict[str, Fraction]]:
    """Turn {"phenotype_ratio": {...}} or {"by_sex": {"female": {...}, "male": {...}}} into distributions."""
    if gene.x_linked:
        by_sex = prediction.get("by_sex")
        if not isinstance(by_sex, dict) or set(by_sex) != {"female", "male"}:
            raise ActionError("an X-linked prediction needs by_sex ratios for female and male offspring")
        return {sex: _normalize(gene, by_sex[sex], f"{sex} ratio") for sex in ("female", "male")}
    return {"all": _normalize(gene, prediction.get("phenotype_ratio"), "phenotype_ratio")}


def _normalize(gene: Gene, counts: Any, label: str) -> dict[str, Fraction]:
    if not isinstance(counts, dict):
        raise ActionError(f"{label} must map phenotypes to whole numbers")
    phenotypes = set(gene.phenotypes.values())
    for phenotype, n in counts.items():
        if phenotype not in phenotypes:
            raise ActionError(f"{phenotype!r} is not a {gene.name} phenotype")
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            raise ActionError(f"{label}: {phenotype!r} must be a whole number of 0 or more")
    total = sum(counts.values())
    if total == 0:
        raise ActionError(f"{label} is empty")
    return {phenotype: Fraction(n, total) for phenotype, n in counts.items() if n}


def _complete_reasoning(reasoning: dict[str, Any]) -> bool:
    return all(len(str(reasoning.get(k, "")).strip()) >= RULES["reasoning_min_chars"] for k in ("claim", "evidence", "reasoning"))


def _require(action: dict[str, Any], key: str) -> Any:
    if key not in action:
        raise ActionError(f"missing {key!r}")
    return action[key]


def _distance(a: dict[str, Any], b: dict[str, Any]) -> int:
    dq, dr = a["q"] - b["q"], a["r"] - b["r"]
    return (abs(dq) + abs(dr) + abs(dq + dr)) // 2


def _jsonable(value: Any) -> Any:
    if isinstance(value, Fraction):
        return str(value)
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    return value


__all__ = ["RULES", "ActionError", "Colony", "Game"]
