"""Validate concept maps and Founders packs.

Checks, in order:
    schema       the file matches core/schema
    provenance   every cited passage ID exists in the extract the file names
    facts        (concept map v0.2) every fact's quote is word for word in its passage and every
                 field value is in the quote (core/facts.py)
    answers      every textbook claim and misconception signature is rerun through the concept's
                 calculator (core.genetics for the genetics concepts Founders uses)
    coverage     every learning objective has a concept with a fact or a calculator
    structure    ids, references, tiers, and the map are consistent
    solvability  the student can breed every habitat's required phenotype
    scope        no out-of-section terms appear in the text (the concept map's out_of_scope)

Errors make a file invalid; warnings flag things a reviewer should look at.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from itertools import combinations_with_replacement
from pathlib import Path
from typing import Any, Iterable, Iterator

from jsonschema import Draft202012Validator

from core.facts import FactBook, fact_issues
from core.genetics import ADAPTERS, TEXTBOOK_EXAMPLES, Gene, GeneticsError, cross, load_gene, run, tester
from core.schema import load_schema

NO_SCOPE = re.compile(r"(?!x)x")  # matches nothing: a concept map without out_of_scope has no scope terms
PLACEHOLDERS = {"gene", "parent1", "parent2", "phenotype", "sex"}
ASK_RULES = {
    # ask -> predicate on the adapter that must hold
    "genotype_ratio": lambda a: a.operation == "cross",
    "phenotype_ratio": lambda a: a.operation == "cross",
    "phenotype_probability": lambda a: a.operation == "cross",
    "phenotype_ratio_by_sex": lambda a: a.name == "x_linked",
    "test_cross_inference": lambda a: a.operation == "test_cross",
    "lethal_fraction": lambda a: a.name in ("recessive_lethal", "dominant_lethal"),
}
NON_HABITAT_TERRAIN = {"harbor", "landing"}


@dataclass(frozen=True)
class Issue:
    level: str  # "error" or "warning"
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper():7} {self.where}: {self.message}"


def errors(issues: Iterable[Issue]) -> list[Issue]:
    return [i for i in issues if i.level == "error"]


# --------------------------------------------------------------------------- entry points


def validate_file(path: str | Path, root: str | Path | None = None) -> list[Issue]:
    """Validate a concept map or a Founders pack, detected from its contents."""
    path = Path(path)
    root = Path(root) if root else _find_root(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("game") == "founders":
        return validate_pack(data, root)
    if "concepts" in data and isinstance(data["concepts"], list):
        return validate_concepts(data, root)
    return [Issue("error", str(path), "not a concept map or a Founders pack")]


def validate_concepts(data: dict[str, Any], root: Path) -> list[Issue]:
    issues = _schema_issues(data, "concepts")
    if issues:
        return issues
    issues += _check_concepts(data, root)
    return issues


def validate_pack(data: dict[str, Any], root: Path) -> list[Issue]:
    issues = _schema_issues(data, "founders-pack")
    if issues:
        return issues
    concepts_path = root / data["concepts"]
    if not concepts_path.is_file():
        return [Issue("error", "concepts", f"concept map not found: {data['concepts']}")]
    concepts = json.loads(concepts_path.read_text(encoding="utf-8"))
    concept_issues = validate_concepts(concepts, root)
    if errors(concept_issues):
        return [Issue(i.level, f"{data['concepts']}#{i.where}", i.message) for i in concept_issues]
    return _check_pack(data, concepts, root)


# --------------------------------------------------------------------------- concept map


def _check_concepts(data: dict[str, Any], root: Path) -> list[Issue]:
    issues: list[Issue] = []
    err = lambda where, msg: issues.append(Issue("error", where, msg))  # noqa: E731
    warn = lambda where, msg: issues.append(Issue("warning", where, msg))  # noqa: E731

    extract = _load_extract(root, data["source"]["extract"])
    if extract is None:
        return [Issue("error", "source.extract", f"extract not found: {data['source']['extract']}")]
    passages = {p["id"]: p for p in extract["passages"]}

    # Source and section agree with the extract.
    if data["section"]["number"] != extract["section"]["number"]:
        err("section.number", f"{data['section']['number']} but the extract is section {extract['section']['number']}")
    if data["section"]["title"] != extract["section"]["title"]:
        err("section.title", f"does not match the extract title {extract['section']['title']!r}")
    if data["source"]["commit"] != extract["source"]["commit"]:
        err("source.commit", "does not match the commit the extract was built from")
    if data["learning_objectives"] != extract["learning_objectives"]:
        err("learning_objectives", "must be copied from the extract, in order")

    concepts = data["concepts"]
    concept_ids = [c["id"] for c in concepts]
    _duplicates(concept_ids, "concepts", err)
    facts = FactBook(data)
    by_id = {c["id"]: c for c in concepts}
    covered_objectives: set[int] = set()
    cited: set[str] = set()

    for i, concept in enumerate(concepts):
        where = f"concepts[{i}]({concept['id']})"
        cited.update(concept["passages"])
        for pid in concept["passages"]:
            if pid not in passages:
                err(f"{where}.passages", f"unknown passage {pid!r}")
        if concept["primary_passage"] not in concept["passages"]:
            err(f"{where}.primary_passage", "must be one of the concept's passages")

        for n in concept["objectives"]:
            if n >= len(data["learning_objectives"]):
                err(f"{where}.objectives", f"no learning objective {n}")
        for pre in concept.get("prerequisites", []):
            if pre not in by_id:
                err(f"{where}.prerequisites", f"unknown concept {pre!r}")
            elif pre == concept["id"]:
                err(f"{where}.prerequisites", "a concept cannot be its own prerequisite")

        if not concept.get("adapter"):
            if data["schema_version"] == "0.1" and "unsupported_reason" not in concept:
                err(where, "a concept with adapter null needs unsupported_reason")
            if not facts.for_concept(concept["id"]):
                reason = concept.get("unsupported_reason") or "it has no facts and no calculator"
                warn(where, f"nothing a game can ask about: {reason}")
            continue
        if concept["adapter"] not in ADAPTERS:
            err(f"{where}.adapter", f"unknown adapter {concept['adapter']!r}; adapters are {sorted(ADAPTERS)}")
            continue
        adapter = ADAPTERS[concept["adapter"]]
        covered_objectives.update(concept["objectives"])

        example = TEXTBOOK_EXAMPLES.get(concept["example_gene"])
        if example is None:
            err(f"{where}.example_gene", f"unknown textbook example {concept['example_gene']!r}")
        elif example.pattern not in adapter.patterns:
            err(f"{where}.example_gene", f"{example.pattern} gene does not fit adapter {adapter.name!r}")

        _duplicates([t["id"] for t in concept["problem_templates"]], f"{where}.problem_templates", err)
        for j, template in enumerate(concept["problem_templates"]):
            twhere = f"{where}.problem_templates[{j}]"
            if not ASK_RULES[template["ask"]](adapter):
                err(f"{twhere}.ask", f"{template['ask']!r} cannot be answered by adapter {adapter.name!r}")
            unknown = set(re.findall(r"\{(\w+)\}", template["prompt"])) - PLACEHOLDERS
            if unknown:
                err(f"{twhere}.prompt", f"unknown placeholders {sorted(unknown)}")

        for j, check in enumerate(concept["textbook_checks"]):
            cwhere = f"{where}.textbook_checks[{j}]"
            if check["passage"] not in concept["passages"]:
                err(f"{cwhere}.passage", f"{check['passage']!r} is not one of the concept's passages")
            output = _run_check(adapter.name, check, cwhere, err)
            if output is None:
                continue
            for field, expected in check["expect"].items():
                found, actual = get_path(output, field)
                if not found:
                    err(f"{cwhere}.expect.{field}", "not in the adapter output")
                elif not same_value(actual, expected):
                    err(f"{cwhere}.expect.{field}", f"textbook says {expected!r}, adapter computes {actual!r}")

    for where, message in fact_issues(data.get("facts", []), passages, {c["id"]: c["passages"] for c in concepts}):
        err(where, message)
    for fact in facts.facts:
        concept = by_id.get(fact["concept"])
        if concept is not None:
            covered_objectives.update(concept["objectives"])
    for n, objective in enumerate(data["learning_objectives"]):
        if n not in covered_objectives:
            err("learning_objectives", f"objective {n} has no concept with a fact or a calculator: {objective!r}")

    for cycle_start in _prerequisite_cycles(by_id):
        err(f"concepts({cycle_start})", "prerequisites form a cycle")

    misconception_ids = [m["id"] for m in data["misconceptions"]]
    _duplicates(misconception_ids, "misconceptions", err)
    for i, misconception in enumerate(data["misconceptions"]):
        where = f"misconceptions[{i}]({misconception['id']})"
        cited.update(misconception["passages"])
        for pid in misconception["passages"]:
            if pid not in passages:
                err(f"{where}.passages", f"unknown passage {pid!r}")
        concept = by_id.get(misconception["concept"])
        if concept is None:
            err(f"{where}.concept", f"unknown concept {misconception['concept']!r}")
            continue
        for fact_id in misconception.get("corrected_by", []):
            fact = facts.by_id.get(fact_id)
            if fact is None:
                err(f"{where}.corrected_by", f"unknown fact {fact_id!r}")
            elif fact["concept"] != concept["id"]:
                err(f"{where}.corrected_by", f"fact {fact_id!r} belongs to {fact['concept']!r}, not {concept['id']!r}")
        signature = misconception.get("signature")
        if data["schema_version"] != "0.1" and signature is None and not misconception.get("corrected_by"):
            err(where, "needs corrected_by (facts that show the idea is wrong) or a calculator signature")
        if signature is None:
            continue
        if not concept.get("adapter"):
            err(f"{where}.signature", "the concept has no adapter to check the signature against")
            continue
        output = _run_check(concept["adapter"], signature, f"{where}.signature", err)
        if output is None:
            continue
        found, actual = get_path(output, signature["field"])
        if not found:
            err(f"{where}.signature.field", f"{signature['field']!r} is not in the adapter output")
        elif same_value(actual, signature["wrong_answer"]):
            err(f"{where}.signature", "the 'wrong' answer is actually correct")

    uncited = [
        pid
        for pid, p in passages.items()
        if p["role"] == "body" and p["kind"] == "paragraph" and len(p["text"]) > 80 and pid not in cited
    ]
    for pid in uncited:
        warn("concepts", f"body paragraph {pid} is not cited by any concept or misconception")

    if not data.get("out_of_scope"):
        warn("out_of_scope", "no out-of-scope topics, so nothing checks that games stay inside this section")
    issues += _scope_issues({k: v for k, v in data.items() if k != "out_of_scope"}, scope_pattern(data))
    return issues


def _run_check(adapter: str, inputs: dict[str, Any], where: str, err) -> dict[str, Any] | None:
    gene = TEXTBOOK_EXAMPLES.get(inputs["gene"])
    if gene is None:
        err(f"{where}.gene", f"unknown textbook example {inputs['gene']!r}")
        return None
    try:
        return run(
            adapter,
            gene,
            parent1=inputs.get("parent1"),
            parent2=inputs.get("parent2"),
            phenotype=inputs.get("phenotype"),
        )
    except GeneticsError as e:
        err(where, f"adapter {adapter!r} failed: {e}")
        return None


# --------------------------------------------------------------------------- Founders pack


def _check_pack(pack: dict[str, Any], concepts: dict[str, Any], root: Path) -> list[Issue]:
    issues: list[Issue] = []
    err = lambda where, msg: issues.append(Issue("error", where, msg))  # noqa: E731
    warn = lambda where, msg: issues.append(Issue("warning", where, msg))  # noqa: E731

    extract = _load_extract(root, pack["source"]["extract"])
    if extract is None:
        return [Issue("error", "source.extract", f"extract not found: {pack['source']['extract']}")]
    passages = {p["id"] for p in extract["passages"]}
    if pack["section"] != concepts["section"]["number"]:
        err("section", f"{pack['section']} but the concept map is section {concepts['section']['number']}")
    if pack["source"] != concepts["source"]:
        err("source", "must match the concept map's source")

    concept_by_id = {c["id"]: c for c in concepts["concepts"]}
    misconception_by_id = {m["id"]: m for m in concepts["misconceptions"]}
    used_concepts: set[str] = set()

    # Genes
    genes: dict[str, Gene] = {}
    for gene_id, spec in pack["genes"].items():
        try:
            genes[gene_id] = load_gene(spec)
        except GeneticsError as e:
            err(f"genes.{gene_id}", str(e))

    # Tiers
    tiers = [t["tier"] for t in pack["tiers"]]
    if sorted(tiers) != list(range(1, len(tiers) + 1)):
        err("tiers", f"tiers must be numbered 1..{len(tiers)} with no gaps, got {tiers}")
    unlocks = [t["unlock_after_settlements"] for t in sorted(pack["tiers"], key=lambda t: t["tier"])]
    if unlocks and unlocks[0] != 0:
        err("tiers", "tier 1 must be unlocked from the start")
    if unlocks != sorted(unlocks):
        err("tiers", "higher tiers must not unlock before lower ones")
    tier_set = set(tiers)

    # Colonies, pool, and trades
    def check_colony(where: str, colony: dict[str, Any]) -> str | None:
        gene = genes.get(colony["gene"])
        if gene is None:
            err(f"{where}.gene", f"unknown gene {colony['gene']!r}")
            return None
        try:
            genotype = gene.genotype(colony["genotype"])
        except GeneticsError as e:
            err(f"{where}.genotype", str(e))
            return None
        if genotype in gene.lethal:
            err(f"{where}.genotype", f"{genotype} is lethal before birth")
            return None
        return genotype

    for side in ("student", "opponent"):
        for i, colony in enumerate(pack["starting_colonies"][side]):
            check_colony(f"starting_colonies.{side}[{i}]", colony)
    for i, colony in enumerate(pack["parent_pool"]):
        check_colony(f"parent_pool[{i}]", colony)
        if colony["tier"] not in tier_set:
            err(f"parent_pool[{i}].tier", f"no tier {colony['tier']}")
    for i, offer in enumerate(pack["trade_offers"]):
        check_colony(f"trade_offers[{i}]", offer)
        misconception = misconception_by_id.get(offer["misconception"])
        if misconception is None:
            err(f"trade_offers[{i}].misconception", f"unknown misconception {offer['misconception']!r}")
        else:
            used_concepts.add(misconception["concept"])

    # Habitats
    habitat_ids = [h["id"] for h in pack["habitats"]]
    _duplicates(habitat_ids, "habitats", err)
    for i, habitat in enumerate(pack["habitats"]):
        where = f"habitats[{i}]({habitat['id']})"
        if habitat["tier"] not in tier_set:
            err(f"{where}.tier", f"no tier {habitat['tier']}")
        concept = concept_by_id.get(habitat["concept"])
        gene = genes.get(habitat["gene"])
        if concept is None:
            err(f"{where}.concept", f"unknown concept {habitat['concept']!r}")
            continue
        used_concepts.add(concept["id"])
        if not concept.get("adapter"):
            err(f"{where}.concept", f"{concept['id']!r} has no adapter, so it cannot be a habitat")
            continue
        for pid in habitat["passages"]:
            if pid not in passages:
                err(f"{where}.passages", f"unknown passage {pid!r}")
            elif pid not in concept["passages"]:
                err(f"{where}.passages", f"{pid!r} is not one of {concept['id']!r}'s passages")
        for target in habitat["opponent_targets"]:
            misconception = misconception_by_id.get(target)
            if misconception is None:
                err(f"{where}.opponent_targets", f"unknown misconception {target!r}")
            elif misconception["concept"] != concept["id"]:
                err(f"{where}.opponent_targets", f"{target!r} belongs to {misconception['concept']!r}, not {concept['id']!r}")
        if not habitat["opponent_targets"]:
            warn(f"{where}.opponent_targets", "the opponent has no misconception to probe here")
        if gene is None:
            err(f"{where}.gene", f"unknown gene {habitat['gene']!r}")
            continue
        adapter = ADAPTERS[concept["adapter"]]
        if gene.pattern not in adapter.patterns:
            err(f"{where}.gene", f"{gene.pattern} gene does not fit {concept['id']!r} (adapter {adapter.name!r})")
        viable_phenotypes = {gene.phenotypes[g] for g in gene.viable_genotypes()}
        if habitat["required_phenotype"] not in viable_phenotypes:
            err(f"{where}.required_phenotype", f"{habitat['required_phenotype']!r} is not a viable phenotype of {habitat['gene']!r}")
            continue
        if gene.pattern == "dominant_lethal":
            if "onset_turns" not in habitat:
                err(where, "a dominant_lethal habitat needs onset_turns")
            if gene.lethal:
                err(f"{where}.gene", "a dominant lethal that kills before birth can never be inherited; use a late-onset gene")
        elif "onset_turns" in habitat:
            err(f"{where}.onset_turns", "only dominant_lethal habitats have an onset")

        # Solvability: can the student breed the required phenotype from what they can get by this tier?
        start = [c["genotype"] for c in pack["starting_colonies"]["student"] if c["gene"] == habitat["gene"]]
        pool = [c["genotype"] for c in pack["parent_pool"] if c["gene"] == habitat["gene"] and c["tier"] <= habitat["tier"]]
        reachable = reachable_genotypes(gene, start, pool)
        if not any(gene.phenotypes[g] == habitat["required_phenotype"] for g in reachable):
            err(where, f"unsolvable: the student cannot breed {habitat['required_phenotype']!r} by tier {habitat['tier']}")

    # Test-cross action
    if "test_cross" in pack:
        concept = concept_by_id.get(pack["test_cross"]["concept"])
        if concept is None or concept.get("adapter") != "test_cross":
            err("test_cross.concept", "must be a concept whose adapter is 'test_cross'")
        else:
            used_concepts.add(concept["id"])
        for gene_id in pack["test_cross"]["genes"]:
            gene = genes.get(gene_id)
            if gene is None:
                err("test_cross.genes", f"unknown gene {gene_id!r}")
            elif gene.pattern not in ADAPTERS["test_cross"].patterns:
                err("test_cross.genes", f"{gene_id!r} ({gene.pattern}) cannot be test-crossed")
            else:
                try:
                    tester(gene)
                except GeneticsError as e:
                    err("test_cross.genes", str(e))

    # Every computable concept is used or deliberately left out.
    left_out = {c["concept"] for c in pack.get("concepts_not_used", [])}
    for concept_id in left_out:
        if concept_id not in concept_by_id:
            err("concepts_not_used", f"unknown concept {concept_id!r}")
        elif concept_id in used_concepts:
            err("concepts_not_used", f"{concept_id!r} is listed as unused but the pack uses it")
    for concept in concepts["concepts"]:
        if concept.get("adapter") and concept["id"] not in used_concepts | left_out:
            err("concepts_not_used", f"{concept['id']!r} has an adapter but the pack neither uses it nor explains why not")

    issues += _map_issues(pack, set(habitat_ids))
    issues += _scope_issues(pack, scope_pattern(concepts))
    return issues


def reachable_genotypes(gene: Gene, start: list[str], pool: list[str]) -> set[str]:
    """Genotypes a player can eventually own by breeding.

    Pool animals and anything already bred can be used again; a starting colony can
    only be crossed with itself if the player starts with two of that genotype.
    """
    start = [gene.genotype(g) for g in start]
    have = set(start) | {gene.genotype(g) for g in pool}
    repeatable = {gene.genotype(g) for g in pool} | {g for g, n in Counter(start).items() if n > 1}
    while True:
        offspring: set[str] = set()
        for a, b in combinations_with_replacement(sorted(have), 2):
            if a == b and a not in repeatable:
                continue
            try:
                offspring |= set(cross(gene, a, b).genotypes)
            except GeneticsError:
                continue  # e.g. two females of an X-linked gene
        if offspring <= have and offspring <= repeatable:
            return have
        have |= offspring
        repeatable |= offspring


def _map_issues(pack: dict[str, Any], habitat_ids: set[str]) -> list[Issue]:
    issues: list[Issue] = []
    err = lambda where, msg: issues.append(Issue("error", where, msg))  # noqa: E731
    board = pack["map"]
    radius = board["radius"]
    expected = {(q, r) for q in range(-radius, radius + 1) for r in range(-radius, radius + 1) if abs(q + r) <= radius}
    seen: dict[str, dict[str, Any]] = {}
    for i, hex_ in enumerate(board["hexes"]):
        where = f"map.hexes[{i}]"
        if hex_["id"] != f"{hex_['q']},{hex_['r']}":
            err(where, f"id {hex_['id']!r} does not match q={hex_['q']}, r={hex_['r']}")
        if (hex_["q"], hex_["r"]) not in expected:
            err(where, f"{hex_['id']} is outside radius {radius}")
        if hex_["id"] in seen:
            err(where, f"duplicate hex {hex_['id']}")
        seen[hex_["id"]] = hex_
        if hex_["terrain"] not in habitat_ids | NON_HABITAT_TERRAIN:
            err(f"{where}.terrain", f"unknown terrain {hex_['terrain']!r}")
    missing = sorted(f"{q},{r}" for q, r in expected if f"{q},{r}" not in seen)
    if missing:
        err("map.hexes", f"board has holes at {missing}")
    terrains = Counter(h["terrain"] for h in board["hexes"])
    for habitat_id in sorted(habitat_ids):
        if not terrains[habitat_id]:
            err("map.hexes", f"habitat {habitat_id!r} has no hexes")
    for side, hex_id in board["harbors"].items():
        if hex_id not in seen:
            err(f"map.harbors.{side}", f"no hex {hex_id}")
        elif seen[hex_id]["terrain"] != "harbor":
            err(f"map.harbors.{side}", f"hex {hex_id} is {seen[hex_id]['terrain']!r}, not a harbor")
    if len(set(board["harbors"].values())) != len(board["harbors"]):
        err("map.harbors", "players must have different harbors")
    return issues


# --------------------------------------------------------------------------- helpers


def _schema_issues(data: Any, schema: str) -> list[Issue]:
    validator = Draft202012Validator(load_schema(schema))
    return [
        Issue("error", "/".join(str(p) for p in e.absolute_path) or "(root)", f"schema: {e.message}")
        for e in sorted(validator.iter_errors(data), key=lambda e: list(map(str, e.absolute_path)))
    ]


def scope_pattern(concepts: dict[str, Any]) -> re.Pattern[str]:
    """The out-of-scope matcher for a concept map: its `out_of_scope.terms` (nothing matches without them).

    A term matches as a whole phrase, case-insensitively, and not as the tail of a hyphenated
    word (so "linked genes" does not match "X-linked genes"). A trailing * matches any word
    ending ("epista*" matches epistasis and epistatic).
    """
    terms = (concepts.get("out_of_scope") or {}).get("terms")
    if not terms:
        return NO_SCOPE
    alternatives = "|".join(re.escape(t[:-1]) + r"\w*" if t.endswith("*") else re.escape(t) for t in terms)
    return re.compile(rf"(?<![\w-])(?:{alternatives})\b", re.IGNORECASE)


def scope_topics(concepts: dict[str, Any]) -> tuple[str, ...]:
    """Readable out-of-scope topics for prompts: `out_of_scope.topics` (empty without them)."""
    return tuple((concepts.get("out_of_scope") or {}).get("topics") or ())


def _scope_issues(data: Any, pattern: re.Pattern[str]) -> list[Issue]:
    return [
        Issue("error", where, f"out of scope for this section: {match.group(0)!r}")
        for where, text in _strings(data, "")
        for match in [pattern.search(text)]
        if match
    ]


def _strings(value: Any, where: str) -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, f"{where}.{k}" if where else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _strings(v, f"{where}[{i}]")


def _load_extract(root: Path, relative: str) -> dict[str, Any] | None:
    path = root / relative
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def get_path(output: Any, dotted: str) -> tuple[bool, Any]:
    """Follow a dotted path such as "by_sex.male.phenotypes" into adapter output."""
    current = output
    for part in dotted.split("."):
        if not isinstance(current, dict) or part not in current:
            return False, None
        current = current[part]
    return True, current


def same_value(actual: Any, expected: Any) -> bool:
    """Equality, treating ratio lists [[label, n], ...] as unordered."""
    if _is_ratio(actual) and _is_ratio(expected):
        return dict(map(tuple, actual)) == dict(map(tuple, expected))
    return actual == expected


def _is_ratio(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(p, list) and len(p) == 2 for p in value)


def _duplicates(ids: list[str], where: str, err) -> None:
    for item, n in Counter(ids).items():
        if n > 1:
            err(where, f"duplicate id {item!r}")


def _prerequisite_cycles(by_id: dict[str, dict[str, Any]]) -> list[str]:
    state: dict[str, int] = {}  # 1 = visiting, 2 = done
    cycles: list[str] = []

    def visit(cid: str) -> None:
        state[cid] = 1
        for pre in by_id[cid].get("prerequisites", []):
            if pre not in by_id:
                continue
            if state.get(pre) == 1:
                cycles.append(cid)
            elif pre not in state:
                visit(pre)
        state[cid] = 2

    for cid in by_id:
        if cid not in state:
            visit(cid)
    return cycles


def _find_root(path: Path) -> Path:
    for parent in [path.resolve().parent, *path.resolve().parents]:
        if (parent / "pyproject.toml").is_file():
            return parent
    return Path.cwd()
