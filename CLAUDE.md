# openstax-game-agent

ELEC 631 (Rice, Fall 2026) team project. We are building a framework that turns any OpenStax Biology 2e section into a playable educational game against an AI opponent. The first prototype is **Founders**, using **Biology 2e §12.2 (Characteristics and Traits)**. Genetics is only the first topic tested: nothing outside the genetics calculator plugin and Founders may assume it.

Textbook: [OpenStax Biology 2e](https://openstax.org/details/books/biology-2e)

## Core idea

A pipeline (`core/pipeline`, run by the server) turns a textbook section into a game content pack:

1. Extract the section text.
2. Map it to concepts and **textbook facts**.
3. Pick an engine (an existing kind of game, or a new one Claude researches and writes), then build the game content from those concepts.

**The textbook is the ground truth.** Every answer in every game is a fact the textbook states, stored with a word-for-word quote (`core/facts.py`), or, for the few topics that have one, an outcome a deterministic **calculator** computes (`core/calculators`; genetics is one plugin). The game never relies on the LLM to get the science right, and any chapter can become a game.

## Founders (the game)

- Online hex-board game. A student and an AI opponent each settle an island with one species.
- A colony produces resources only if its animals have the phenotype its habitat requires.
- To expand, the student breeds two colonies and must predict the offspring first. Every new settlement is a Punnett-square problem.
- Each habitat runs on one inheritance pattern from §12.2.
- **Founders' scope is §12.2.** Everything in the Founders pack (calculators, concepts, habitats, problems, opponent explanations) covers only what §12.2 teaches:
  - dominant and recessive alleles (phenotype vs. genotype);
  - monohybrid crosses (Punnett square);
  - test cross;
  - incomplete dominance;
  - codominance;
  - multiple alleles;
  - X-linked (sex-linked) traits;
  - lethal alleles (recessive and dominant).

  Topics from other sections are out of scope for this pack, even closely related ones. Examples are dihybrid crosses, independent assortment and epistasis (§12.3), and linkage (Ch. 13). Every section's concept map lists its own `out_of_scope` terms, and validation and grounding enforce them; there is no global genetics fallback.
- The AI opponent is agentic:
  - it contests habitats the student mispredicts;
  - it offers trades for animals that hide recessive alleles;
  - after each turn, it explains the cross and cites the textbook passage.
- Students can write their reasoning (claim, evidence, reasoning) to earn bonus resources. This writing is our critical-thinking measure.

Teammates have other game concepts (Bloodlines, Allele Arena, a Civ-style game, Gene Poker). They reuse the same core. New kinds of game come from engine generation (a researched brief, then Claude writes the engine, checked by the sandbox gates), with two hand-written references: Cycle Sprint (§10.2, answers from facts) and Punnett Duel (§12.2, answers from the genetics calculator).

## Tech stack

All our games are turn-based with no physics or real-time action, so we don't need a game engine.

- **Frontend:**
  - React, TypeScript, and Vite for the panels (Punnett square, opponent log, source passage, reasoning input).
  - Phaser or an SVG hex grid for the board.
- **Backend:**
  - Python and FastAPI for the game server.
  - Pydantic and jsonschema for schemas and validation.
  - SQLite for logs and the learner model.
- **AI:** the Anthropic Python SDK with tool use, for the opponent.
- **Core logic:** textbook facts (`core/facts.py`) and calculator plugins (`core/calculators`, with genetics adapters in `core/genetics`), the only sources of answers.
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

- **The textbook is the ground truth; never let the LLM write answer keys.** Every answer is a textbook fact (an exact quote from a passage of the fact's concept, with typed fields whose values appear in the quote) or a calculator result. Packs name facts (`"fact": id`) or calculator inputs; engines read the answer from them.
- **Never hardcode genetics.** Only `core/genetics`, `core/calculators/genetics.py`, Founders, and Punnett Duel may know about alleles, crosses, or inheritance patterns. Pipeline, ranking, research, grounding, validation, and the web work for any section.
- **Coverage:** every learning objective in a concept map needs a concept with a fact or a calculator. A misconception needs `corrected_by` facts of its concept, or a calculator signature.
- **Provenance:** every concept, fact, habitat, and misconception cites a passage ID that exists in the section's extract. Research sources must be pages its own web searches returned.
- **Validation:** `core/validation` checks schema, provenance, facts (quote and fields), calculator answers (recomputed), coverage, scope, and solvability. The pipeline must pass it, and the server runs it when loading a pack. Generated engines must also pass the sandbox gates.
- **License:** Biology 2e is CC BY-NC-SA 4.0. Packs derived from it carry attribution and stay non-commercial and share-alike.
- **Fallback opponent:** the game must still work with a scripted opponent if the LLM is unavailable.
- **Default branch:** `master`, not `main`.

## Grounding

How every explanation (scripted, templated, or from the LLM opponent) stays tied to the textbook (`core/grounding.py`):

1. **Facts come from the textbook or a calculator, not the LLM.** An explanation's claims are either textbook facts (`{fact}` or `{fact, field, value}`, which must be facts of that turn, with their passage cited and values equal to the book's) or calculator results (`{field, value}`). The Founders opponent gets cross results only through the `simulate_cross` tool, which calls `core/genetics`. Templated explanations quote the textbook ("The textbook says: “…”").
2. **The whole section goes in the prompt.** The opponent's system prompt holds all the section's passages, each tagged with its passage ID, and is prompt-cached. The prompt tells the model to explain using only those passages and to cite passage IDs.
3. **Explanations have a fixed shape.** Each explanation is structured output: `{text, citations: [passage_id], claims: [{type, value}]}`. Prose without citations is rejected.
4. **A deterministic check runs before the student sees anything.** No LLM is involved. It confirms that:
   - every cited ID exists in the extract and belongs to the turn's concept passages (from the concept map);
   - every fact claim matches the textbook fact, and every calculator claim equals the calculator result;
   - every fraction, ratio, or percentage in the text comes from the calculator result or a cited passage;
   - none of the section's `out_of_scope` terms appear.

   If the check fails, the opponent gets one retry. If it fails again, the game shows a templated explanation built from the facts (or calculator result) and their passages, the same one the scripted fallback opponent uses.
5. **The source passage is shown.** The UI displays the cited passage word for word next to the explanation.
6. **Everything is logged.** Each explanation, its citations, and the check result go to SQLite, so we can report a grounding failure rate.

**Storage decision:** content stays as validated JSON files (the extract, the concept map, and the packs). We are not using a vector DB or a graph DB.

- One section is about 77 KB (roughly 15–20k tokens) and fits in context, so retrieval adds nothing.
- The concept map is already the graph: it links each concept to its facts, passages, and any calculator, and each misconception to its concept and correcting facts.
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
5. **Add the LLM opponent.** Give it the tools `legal_moves`, `simulate_cross`, `get_learner_profile`, and `apply_move`; it only ever chooses among legal moves. Its explanations go through the Grounding post-check, with pytest cases for a bad citation ID, a wrong ratio, and an out-of-scope term. Each case must trigger the fallback.
6. **Write the skills** in pipeline order. Each skill must reproduce its golden example. If time allows only one skill before the prototype, build `concept-mapper`.

## Current status

Steps 1–5 below are the original build. Later work is on branch `adharsh` and is documented in `docs/docs.md` (developers) and `docs/user-guide.md` (students and instructors):

- the one-click pipeline and versioned libraries of engines, packs, settings, and game data;
- routing and instructor pages;
- generated engines in a subprocess sandbox;
- engine ranking and web research for any section, chapter, or unit;
- textbook facts and calculator plugins (Step 14), with §10.2 as the first non-genetics golden section.

This section gets a full rewrite in the final documentation pass.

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
  - `opponent.py`: the scripted opponent, which is also the fallback opponent.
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

Step 5 done (LLM opponent; not yet run against the live API):

- **Opponent interface:** `play(game, owed)` shows the explanation the student is owed (an `ExplanationRequest`) through `game.log_explanation`, then takes one action from `game.opponent_moves()`. `ScriptedOpponent` (`opponent.py`) and `LLMOpponent` (`llm_opponent.py`) both implement it. `Game(..., opponent=...)` picks one, and the server can swap it between rounds.
- **`grounding.py`:** the deterministic post-check, with no LLM involved. It checks:
  - the schema;
  - that each citation exists and is allowed. Allowed means the habitat's passages, its concept's passages, and the passages of any misconception relevant to this turn;
  - that each claim equals the adapter result, and that the claims include the phenotype ratio (or both ratios by sex for X-linked genes);
  - that every ratio, fraction, and percentage in the text appears in the adapter result or in a cited passage;
  - §12.2 scope, using `OUT_OF_SCOPE` from validation.

  Every explanation goes through it, templates included, and the result is logged as a `grounding` event.
- **`llm_opponent.py`:** each round is one tool-use conversation using `client.beta.messages.create`. It uses:
  - model `claude-opus-5-5`, effort `low`, and server-side refusal fallbacks;
  - five tools: `legal_moves`, `simulate_cross`, `get_learner_profile`, `apply_move`, and `submit_explanation` (the explanation schema);
  - a system prompt holding the rules plus all §12.2 passages tagged with their IDs. It is byte-stable and prompt-cached.

  `apply_move` refuses an action until the explanation is settled, and it allows only one action per turn. On trade rounds, the model can pick which pack trade offer to make (`trade:N`); pitches stay templated. A rejected explanation gets one retry, then the template is shown (`source: "fallback"`). An API error, a refusal, a turn ending with no move, or more than 6 requests all hand the turn to `scripted_turn`, which logs an `opponent_fallback` event.
- **Events:** opponent events carry `source` (`scripted`, `llm`, or `fallback`). `grounding` and `llm_turn` are system events that record check results and token usage.
- **Server:**
  - `POST /api/games {opponent}` and `POST /api/games/{id}/opponent {mode}` set the opponent.
  - `GET /api/opponents` lists the modes and whether each is available. The LLM needs `anthropic` plus `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, or an `ant` profile.
  - `GET /api/grounding` reports the first-try failure rate, from the SQLite `grounding` view.
  - Locks are per game, so one game's LLM turn doesn't block others.
  - Env: `FOUNDERS_LLM_MODEL`, `FOUNDERS_LLM_EFFORT`, `FOUNDERS_LLM=0`.
- **Web:** a Rival toggle in the HUD (Scripted / AI (Claude), remembered in localStorage), a source badge on each explanation, notices for fallbacks and mode switches, and a "thinking" coach line while Claude plays.
- **Tests:** `tests/founders/test_llm_opponent.py` uses a fake client. It covers bad citation IDs, wrong ratios (in a claim and in the text), wrong probabilities, out-of-scope terms, missing claims, and uncited prose, and each one triggers the template fallback after the retry. It also covers acceptance on retry, illegal and early moves, API failure and refusal, runaway loops, trade choice, and the grounding report.

Next: a live end-to-end run on chapter 10 (ranking, research, a generated fact-based engine), then the final documentation pass.
