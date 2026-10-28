# openstax-game-agent

ELEC 631 (Rice, Fall 2026) team project. We are building a framework that turns any OpenStax Biology 2e section into a playable educational game against a computer opponent. The first prototype is **Founders**, using **Biology 2e §12.2 (Characteristics and Traits)**.

Textbook: [OpenStax Biology 2e](https://openstax.org/details/books/biology-2e)

## Core idea

A chain of Claude skills turns a textbook section into a game content pack:

1. Extract the section text.
2. Map it to concepts.
3. Build the game content from those concepts.

**Deterministic adapters** (for example, a Punnett-cross simulator) compute every answer, so the game never relies on the LLM to get the science right. A chapter can only become a game once an adapter exists for its concepts.

## Founders (the game)

- Online hex-board game. A student and an AI opponent each settle an island with one species.
- A colony produces resources only if its animals have the phenotype its habitat requires.
- To expand, the student breeds two colonies and must predict the offspring first. Every new settlement is a Punnett-square problem.
- Each habitat runs on one inheritance pattern from §12.2.
- **Scope: §12.2 only.** Everything in the game (adapters, concepts, habitats, problems, opponent explanations) covers only what §12.2 teaches:
  - dominant and recessive alleles (phenotype vs. genotype);
  - monohybrid crosses (Punnett square);
  - test cross;
  - incomplete dominance;
  - codominance;
  - multiple alleles;
  - X-linked (sex-linked) traits;
  - lethal alleles (recessive and dominant).

  Topics from other sections are out of scope for now, even closely related ones. Examples are dihybrid crosses, independent assortment and epistasis (§12.3), and linkage (Ch. 13).
- The opponent is a rule-based computer opponent (no LLM):
  - it contests habitats the student mispredicts;
  - it offers trades for animals that hide recessive alleles;
  - after each turn, it explains the cross with a template and cites the textbook passage.
- Students can write their reasoning (claim, evidence, reasoning) to earn bonus resources. This writing is our critical-thinking measure.

Teammates have other game concepts (Bloodlines, Allele Arena, a Civ-style game, Gene Poker). They will reuse the same core later. **Build only Founders for now.**

## Tech stack

All our games are turn-based with no physics or real-time action, so we don't need a game engine.

- **Frontend:**
  - React, TypeScript, and Vite for the panels (Punnett square, opponent log, source passage, reasoning input).
  - Phaser or an SVG hex grid for the board.
- **Backend:**
  - Python and FastAPI for the game server.
  - Pydantic and jsonschema for schemas and validation.
  - SQLite for logs and the learner model.
- **Core logic:** Python genetics adapters, the single source of truth for answers.
- **Content pipeline:** lxml for CNXML extraction, plus the Claude skills below.
- **Tooling:** pytest, uv or pip with `pyproject.toml`, and npm.

## Folder structure (skills-focused)

```
openstax-game-agent/
├── content/
│   └── extracted/bio2e-12-2.json          # extractor output
├── packs/
│   ├── concepts/bio2e-12-2.concepts.json  # concept-mapper output (game-agnostic)
│   └── founders/bio2e-12-2.json           # founders-pack-builder output
├── core/                                  # pip-installable; skills import from here
│   ├── schema/                            # concepts + founders pack schemas
│   ├── genetics/                          # mendel.py, patterns.py, registry.py (adapters)
│   └── validation/                        # validate-pack CLI
└── skills/
    ├── openstax-section-extractor/
    │   ├── SKILL.md
    │   └── scripts/extract.py             # CNXML → content/extracted/
    ├── concept-mapper/
    │   ├── SKILL.md
    │   ├── scripts/list_adapters.py       # shows what's computable
    │   └── examples/bio2e-12-2.concepts.json
    ├── founders-pack-builder/
    │   ├── SKILL.md
    │   └── examples/bio2e-12-2.json
    └── game-pack-pipeline/                # optional: runs all three + validation
        └── SKILL.md
```

Game code (`games/founders/`), the server (`server/`), and the web client (`web/`) sit alongside these. Keep them thin; the shared logic lives in `core/`.

### What each skill does

- **openstax-section-extractor:** takes a section number and produces clean text chunks with passage IDs.
- **concept-mapper:** turns the chunks into a concept map containing:
  - concepts;
  - the adapter that computes each one;
  - problem templates;
  - misconceptions.

  It is game-agnostic and flags concepts that have no adapter.
- **founders-pack-builder:** turns the concept map into a Founders pack (habitats, tiers, parent pools, map layout).
- **game-pack-pipeline:** chains the three skills above and runs validation.

## Rules

- **Never let the LLM write answer keys.** Every phenotype, ratio, or probability comes from `core/genetics`.
- **Provenance:** every concept, habitat, and misconception cites a passage ID that exists in `content/extracted/`.
- **Validation:** `core/validation` checks schema, provenance, answers (recomputed via adapters), and solvability. Skills must pass it, and the server runs it when loading a pack.
- **License:** Biology 2e is CC BY-NC-SA 4.0. Packs derived from it carry attribution and stay non-commercial and share-alike.
- **No LLM opponent:** the opponent is scripted. An LLM opponent was built and then removed (see Current status); don't add one back unless asked.
- **Default branch:** `master`, not `main`.

## Grounding

How the opponent's explanations stay tied to the textbook:

1. **Facts come from adapters.** Explanations are templates (`games/founders/explain.py`) filled from the `core/genetics` result for that turn.
2. **Explanations have a fixed shape:** `{text, citations: [passage_id], claims: [{type, value}]}` (`core/schema/explanation.schema.json`).
3. **A deterministic check runs before the student sees anything** (`games/founders/grounding.py`). It confirms that:
   - every cited ID exists in `content/extracted/` and belongs to the habitat's concept passages (from the concept map);
   - every claim equals the adapter result;
   - no out-of-scope terms appear (for example dihybrid, epistasis, or linkage).

   With templates this should always pass. A failure means the pack or a template is wrong.
4. **The source passage is shown.** The UI displays the cited passage word for word next to the explanation.
5. **Everything is logged.** Each explanation and its check result go to SQLite (the `grounding` view).

**Storage decision:** content stays as validated JSON files (the extract, the concept map, and the packs). We are not using a vector DB or a graph DB.

- One section is about 77 KB (roughly 15–20k tokens) and fits in context, so retrieval adds nothing.
- The concept map is already the graph: it links each concept to its adapter and passages, and each misconception to its concept.
- Runtime data that needs real queries (attempts, mispredictions, the learner model) goes in SQLite.

Revisit this if one game ever has to cover many chapters at once. Passages already carry IDs and heading paths, so embeddings could be added later without changing the data format.

## Build order

Build skills last; they automate what we first do by hand.

1. **Extract §12.2** with a plain `extract.py` (OpenStax CNXML via lxml) into `content/extracted/bio2e-12-2.json`.
2. **Write the genetics adapters** (`core/genetics`) with pytest coverage for every §12.2 pattern:
   - monohybrid crosses (dominant/recessive);
   - test cross;
   - incomplete dominance;
   - codominance;
   - multiple alleles;
   - X-linked inheritance;
   - lethal alleles (recessive and dominant).
3. **Hand-build the golden files**, `bio2e-12-2.concepts.json` and then `founders/bio2e-12-2.json`, drafting the schemas alongside them. Draft the opponent `explanation` schema here too (see Grounding).
4. **Build a minimal playable Founders** on the golden pack, with a scripted opponent. This is the week-8 prototype.
5. ~~Add the LLM opponent.~~ Built, then removed; the game stays with the scripted opponent.
6. **Write the skills** in pipeline order. Each skill must reproduce its golden example. If time allows only one skill before the prototype, build `concept-mapper`.

## Current status

Step 1 done: `python skills/openstax-section-extractor/scripts/extract.py 12.2 --ref 89c14e6d065606fdbe1e696ce2e8d9612a080147` writes `content/extracted/bio2e-12-2.json` (81 passages, deterministic). Source is `openstax/osbooks-biology-bundle`, module `m66487`, pinned to that commit. Passage IDs are the native CNXML element IDs (e.g. `fs-id1404094`); cite those for provenance.

The step 2 adapter list matches the §12.2 headings and learning objectives in the extract. Dihybrid crosses and epistasis were removed because §12.3 teaches them. Lethal alleles were added because §12.2 teaches them.

Step 2 done: `core/genetics` is pure Python with exact `Fraction` math and no dependencies.

- **Setup:** `python -m venv .venv`, then `.venv/Scripts/python -m pip install -e ".[dev]"`, then `.venv/Scripts/python -m pytest`.
- **`mendel.py`:** `Gene` and `cross` (Punnett square, distributions, lethal filtering, X-linked sex), test cross helpers, and ratio helpers.
- **`patterns.py`:** a constructor and a structural check for each §12.2 pattern, plus `TEXTBOOK_EXAMPLES` using the book's own alleles.
- **`registry.py`:** named adapters for the concept map to cite: `monohybrid_cross`, `test_cross`, `incomplete_dominance`, `codominance`, `multiple_alleles`, `x_linked`, `recessive_lethal`, `dominant_lethal`. Adapters return JSON through `run(...)`.
- **Genotype notation:** `"A/a"`, with alleles listed most dominant first. X-linked males are written `"W/Y"`.
- **Tests:** `tests/genetics/test_textbook_claims.py` checks every ratio §12.2 states, each one tagged with the passage ID that states it.

Step 3 done (golden files drafted; awaiting team review):

- **`packs/concepts/bio2e-12-2.concepts.json`:**
  - 9 concepts that have an adapter, and 3 flagged with `adapter: null` (pedigrees, ZW sex linkage, haploid inheritance).
  - 15 misconceptions.
  - `textbook_checks` are ratios the book itself states, each with a passage ID. Validation recomputes every one, so the file holds no answer keys.
  - Misconception `signature`s are the wrong answers a student holding that idea would give. Validation confirms they really are wrong.
- **`packs/founders/bio2e-12-2.json`:**
  - The species is a fictional "shorehopper" with 7 genes, one per §12.2 pattern, and 7 habitats in 3 tiers. It's fictional so the game never breeds humans.
  - Each colony is tracked at one gene, so every cross is monohybrid.
  - Also: a test-cross scout action, opponent trade offers that target misconceptions, and a radius-3 axial map.
- **`core/schema/`:** JSON Schemas for the concept map, the Founders pack, and the opponent explanation (see Grounding).
- **`core/validation`:** run `validate-pack <files>` or `python -m core.validation <files>`. It checks:
  - schema;
  - provenance;
  - textbook claims and misconception signatures, rerun through the adapters;
  - references, tiers, and the map;
  - solvability: the student must be able to breed every habitat's required phenotype by that habitat's tier;
  - §12.2 scope.

  Concepts with no adapter are reported as warnings, not errors.
- **Tests:** `tests/validation/test_golden_files.py` corrupts the golden files on purpose and checks that each kind of mistake is caught.

Step 4 done (week-8 prototype, scripted opponent):

- **`games/founders/`:**
  - `engine.py`: rules, with all numbers in one `RULES` table.
  - `opponent.py`: the scripted opponent (`scripted_turn`), which picks from `game.opponent_moves()` and applies its choice with `game.apply_opponent_move()`.
  - `explain.py`: templated explanations that follow the explanation schema, plus misconception diagnosis.
  - `pack.py`: loads the pack and refuses it if validation fails.
- **Rules:**
  - Each round the student takes one action: breed, recruit, test cross, or pass. Answering a trade offer is free.
  - Breeding requires a prediction: the genotypes the student assumes for the parents, plus the offspring phenotype ratio (by sex for X-linked genes). Inference and Punnett-square skill are scored separately.
  - Offspring settle only if they show the habitat's required phenotype; otherwise they join the harbor.
  - A correct prediction earns a bonus. A wrong one pays the opponent and contests the settlement.
  - Genotypes stay hidden until the phenotype, a test cross, or the opponent's explanation reveals them.
- **`server/`** (FastAPI):
  - `create_app()` validates the pack at startup and keeps games in memory.
  - Every event goes to SQLite (`data/founders.sqlite`, gitignored).
  - A `predictions` SQL view is the starting point for the learner model.
- **`web/`** (React, TypeScript, Vite 5): SVG hex board, colonies panel, breed panel (Punnett square and claim/evidence/reasoning), opponent log, and source passage panel.
- **Run it:**
  1. `cd web && npm install && npm run build`
  2. `.venv/Scripts/python -m uvicorn server.main:app`
  3. Open http://127.0.0.1:8000.

  For development, run uvicorn alongside `npm run dev`; Vite proxies `/api` to port 8000.
- **Tests:** `tests/founders/` covers rules, misconception diagnosis, full simulated games, and that explanation claims match the adapters, plus the HTTP API.

Step 5 (LLM opponent) was built in commit `b1297ea`, then removed. The game uses only the scripted opponent. What stayed from that work:

- **`grounding.py`:** the deterministic post-check. Every templated explanation goes through it (`Game._explain`) and the result is logged as a `grounding` event. It checks:
  - the schema;
  - that each citation exists and is allowed. Allowed means the habitat's passages, its concept's passages, and the passages of any misconception relevant to this turn;
  - that each claim equals the adapter result, and that the claims include the phenotype ratio (or both ratios by sex for X-linked genes);
  - that every ratio, fraction, and percentage in the text appears in the adapter result or in a cited passage;
  - §12.2 scope, using `OUT_OF_SCOPE` from validation.
- **Opponent moves:** `game.opponent_moves()` lists every legal opponent action, and `game.apply_opponent_move(id)` applies one. The scripted opponent chooses through them.

Next: playtest with students; write the skills (step 6).
