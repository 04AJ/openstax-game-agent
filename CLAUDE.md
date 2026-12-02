# openstax-game-agent

ELEC 631 (Rice, Fall 2026) team project. We are building a framework that turns any OpenStax Biology 2e section into a playable educational game against an AI opponent. The first prototype is **Founders**, using **Biology 2e §12.2 (Characteristics and Traits)**. Genetics is only the first topic tested: nothing outside the genetics calculator plugin and Founders may assume it.

Textbook: [OpenStax Biology 2e](https://openstax.org/details/books/biology-2e)

## Core idea

A pipeline (`core/pipeline`, run by the server) turns a textbook section into a game content pack:

1. Extract the section text.
2. Map it to concepts and **textbook facts**.
3. Write a generated adapter for any calculation no calculator offers (kept only if it reproduces every result the book states).
4. Pick an engine (an existing kind of game, or a new one: the concept-game-mapper skill designs it, then Claude writes it), then build the game content from those concepts.

**The textbook is the ground truth.** Every answer in every game is a fact the textbook states, stored with a word-for-word quote (`core/facts.py`), or, for the few topics that have one, an outcome a deterministic **calculator** computes (`core/calculators`; genetics is one plugin). A calculation no calculator offers gets a **generated adapter** (`packs/adapters/bio2e/`), kept only if it reproduces every result the book states for it, and served to students only after a person approves it. The game never relies on the LLM to get the science right, and any chapter can become a game. `docs/agents.md` lists every Claude call (agent) with its checks and fallback, and diagrams the full data flow; add a row there for any new Claude call (a test enforces it).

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

Teammates have other game concepts (Bloodlines, Allele Arena, a Civ-style game, Gene Poker). They reuse the same core. New kinds of game come from engine generation (a design from the concept-game-mapper skill, optionally within a researched brief, then Claude writes the engine to its levels, checked by the sandbox gates), with two hand-written references: Cycle Sprint (§10.2, answers from facts) and Punnett Duel (§12.2, answers from the genetics calculator).

## Tech stack

All our games are turn-based with no physics or real-time action, so we don't need a game engine.

- **Frontend:** React, TypeScript, and Vite 5, with `react-router-dom`. Founders draws its board as an SVG hex grid. Each generated engine has its own React screen, built separately and shown in a sandboxed iframe.
- **Backend:** Python and FastAPI for the game server; Pydantic and jsonschema for schemas and validation; SQLite for the event log, the library index, pipeline runs, and the learner model.
- **AI:** the Anthropic Python SDK (`claude-opus-5-5`): tool use for the Founders AI rival, structured output with validation-feedback retries for the pipeline, and server-side web search for game research.
- **Core logic:** textbook facts (`core/facts.py`) and calculator plugins (`core/calculators`, with genetics adapters in `core/genetics`), the only sources of answers.
- **Content pipeline:** lxml for CNXML extraction, then Claude for concept maps, packs, and new engines, each checked by `core/validation` and the sandbox gates.
- **Tooling:** pytest, pip with `pyproject.toml`, and npm.

## Folder structure

```
openstax-game-agent/
├── content/
│   ├── extracted/bio2e-12-2.json, bio2e-10-2.json   # committed extracts
│   └── bio2e-index.json                            # every section of the book, for ranking
├── packs/
│   ├── concepts/bio2e-12-2.concepts.json           # golden concept maps (§12.2 facts + genetics,
│   ├── concepts/bio2e-10-2.concepts.json           #   §10.2 facts only)
│   ├── adapters/bio2e/                             # generated adapters, registry.json (a person approves each)
│   └── founders/bio2e-12-2.json                    # golden Founders pack
├── core/                                           # shared logic, pip-installable
│   ├── facts.py, calculators/, genetics/           # where answers come from
│   ├── adapters.py, runtime/                       # generated adapters: code scan, isolated runs
│   ├── schema/, validation/                        # JSON Schemas, validate-pack
│   ├── grounding.py                                # the explanation check
│   ├── game_interface.py, engine_base.py, engine_pack.py   # the engine contract
│   ├── library/                                    # versioned engines, packs, settings, game data
│   ├── analytics/                                  # the instructor dashboard: answers per topic and chapter
│   ├── pipeline/                                   # extract, concept map, ranking, research, engine generation, builders, runner
│   └── sandbox/                                    # subprocess runner, gates, UI builds for generated engines
├── games/
│   ├── founders/                                   # the built-in engine and its rivals
│   ├── examples/cycle_sprint/, punnett_duel/       # hand-written reference engines
│   └── registry.py, scripted.py, builtins.py
├── server/                                         # FastAPI: games, library API, instructor API
├── web/                                            # React client; web/engine-host/ hosts engine screens
├── skills/openstax-section-extractor/              # the CNXML extractor (CLI and importable)
├── docs/                                           # docs.md, user-guide.md, add-an-engine.md
├── tests/
├── Dockerfile, docker-compose.yml                 # the container image (see docs/docs.md, Docker)
└── data/                                           # runtime state (gitignored)
```

Keep `games/`, `server/`, and `web/` thin; shared logic lives in `core/`. Claude skills (`SKILL.md` wrappers around `core/pipeline`) are deferred: the server runs the pipeline directly.

## Rules

- **The textbook is the ground truth; never let the LLM write answer keys.** Every answer is a textbook fact (an exact quote from a passage of the fact's concept, with typed fields whose values appear in the quote) or a calculator result. Packs name facts (`"fact": id`) or calculator inputs; engines read the answer from them.
- **Never hardcode genetics.** Only `core/genetics`, `core/calculators/genetics.py`, Founders, and Punnett Duel may know about alleles, crosses, or inheritance patterns. Pipeline, ranking, research, grounding, validation, and the web work for any section.
- **Coverage:** every learning objective in a concept map needs a concept with a fact or a calculator.
- **No misconceptions:** concept maps from v0.3 have none (wrong ideas vary by school, the book rarely states them, and invented ones mislead). Older v0.1/v0.2 maps that list them still load, so library versions made from them keep working.
- **Provenance:** every concept, fact, and habitat cites a passage ID that exists in the section's extract. Research sources must be pages its own web searches returned.
- **Generated adapters:** a concept whose calculation no calculator offers is `needs_adapter` (facts-only) until the adapter writer's code passes the gate (`core/validation/registry.py`: every textbook check reproduced twice, no answers copied in, safe imports only). Only a person sets `"approved": true` in `packs/adapters/bio2e/registry.json`; the library won't approve a pack or game that needs an unapproved adapter.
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
- The concept map is already the graph: it links each concept to its facts, passages, and any calculator.
- Runtime data that needs real queries (attempts, mispredictions, the learner model) goes in SQLite.

Revisit this if one game ever has to cover many chapters at once. Passages already carry IDs and heading paths, so embeddings could be added later without changing the data format.

## Current status

Everything below is on branch `adharsh`. `docs/docs.md` describes the code, `docs/user-guide.md` covers students and instructors, and `docs/add-an-engine.md` explains how to add a kind of game.

- **Built:**
  - Founders on §12.2, with a scripted rival and the AI rival (both grounded).
  - Versioned libraries of engines, packs, settings presets, and game data. Versions never change, and students see only approved game data.
  - Settings presets: rule overrides, claim-evidence-reasoning (off, optional, or mandatory; a length check), and concept focus.
  - The one-click pipeline from section to concept map to pack to game data, for any section.
  - Engine ranking (a pre-score plus Claude's fit judgment) for a section, chapter, unit, or topic; web research for a new kind of game when nothing fits.
  - Engine generation from an approved brief, run in a subprocess sandbox and checked by gates (conformance, example pack, simulated games, grounding, the screen build).
  - Routed web app: game picker, play pages, and the instructor pages (Library, Generate, Runs, Settings, Pair).
- **Verified live (2026-10-28):** chapter 10 → ranking → research → a fresh §10.2 concept map → a generated Cycle Line engine, about $2.22, every stage on its first attempt.
- **Tests:** about 870 pytest tests; every Claude call is tested with a fake client. Live runs are manual and need the cost approved first.
- **Agents as skills** (branch `skills-pipeline-iteration-1`): every pipeline agent is a skill in `skills/` (registered in `.claude/skills/`): `concept-mapper`, `pack-builder`, `engine-generator`, `instructions-writer`, `engine-fit-judge`, `game-researcher`. **Each skill folder holds its agent's instructions** (`prompt.md`, or `founders.md`/`generated.md`), which the API path loads as the system prompt (`core/pipeline/prompts.py`); edit an agent's rules there, never as a string in code. Without an API key, the orchestrator skills `game-pipeline` and `game-research` run the agents in subagents: `core/pipeline/handoff.py` hands each prompt over as a file and runs the agent's own check on the answer, and `run-pipeline` (`server/pipeline_cli.py`) steps through a run and saves it to the server's library and runs. Choices are made in Claude Code; queueing them from the Generate page is iteration 2.
- **Screen kit and screen review** (branch `skills-pipeline-iteration-3`): generated screens are built with the screen kit (`web/engine-host/kit.tsx` and `kit.css`, Founders' look), and Punnett Duel's screen is the reference the engine generator follows. Before saving, the `game-pipeline` skill reviews the screen with the user (`run-pipeline screen`, which shows it at every move of an example game) and sends their changes back to the engine generator (`run-pipeline revise`).
- **Pack editor** (branch `feature-pack-visualizer`): the run page's Pack panel draws a pack as a collapsible node-link tree (pack → levels → questions, colored by concept), built from the pack's JSON and its engine's pack schema, so it works for any engine. Selecting a node opens its fields beside the tree; instructors pick facts (never type answers), the engine's pack checks run as they type, and Save makes a new draft pack version (and re-pins the run's game to it) as an `edit` run.
- **Instructor dashboard** (branch `feature-student-dashboard`): `/instructor/dashboard` reports each chapter's play from the event log (`core/analytics`): a line on what to reteach, practice sessions and accuracy, and the topics sorted by need, each with a mastery status, its most common wrong answers (or, for calculated topics, tries to the first right answer), its learning curve, and its objectives and passage. It is anonymous and class-level and leaves previews out; it refreshes live. `demo-class` seeds a simulated class into `data/demo.sqlite`, and `python -m server.demo` serves it.
- **Deferred:** a CER rubric (CER is a length check today), the AI rival for generated engines.

## Running it

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"      # macOS/Linux: .venv/bin/python
cd web && npm install && npm run build && cd ..
.venv/Scripts/python -m uvicorn server.main:app      # then open http://127.0.0.1:8000
.venv/Scripts/python -m pytest
```

Or, with Docker: `docker compose up --build` (data in the `founders-data` volume; see `docs/docs.md` → Docker).

Set `ANTHROPIC_API_KEY` (or run `ant auth login`) before starting the server to enable the AI rival and the pipeline. Without credentials, the scripted rival, the library, settings, and pairing still work, and games are generated in Claude Code with `/game-pipeline` (`.venv/Scripts/run-pipeline` underneath).

Extracts are pinned to `openstax/osbooks-biology-bundle` commit `89c14e6d065606fdbe1e696ce2e8d9612a080147`. Passage IDs are the native CNXML element IDs (for example `fs-id1404094`); cite those for provenance.
