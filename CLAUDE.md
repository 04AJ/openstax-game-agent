# openstax-game-agent

ELEC 631 (Rice, Fall 2026) team project: a framework that turns any OpenStax Biology 2e section into a playable educational game against a rival. The first topic tested was genetics, **Biology 2e §12.2 (Characteristics and Traits)**, but nothing outside the genetics calculator plugin and the engines built on it may assume it.

For people: `README.md` (overview, setup, running, Docker, how to play), `docs/user-guide.md` (for teachers, with screenshots), `docs/developer-docs.md` (for developers: setup, the code, every instructor control and endpoint, troubleshooting, the tests), `docs/add-an-engine.md`, `docs/agents.md` (every Claude call, its checks, and the data flow), and `docs/project-report.md` (the project's history from git, where it stands, and next steps).

## Core idea

A pipeline (`core/pipeline`, run by the server) turns a textbook section into a game: extract the section, map it to concepts and **textbook facts**, write a generated adapter for any calculation no calculator offers, then pick an engine (an existing kind of game, or a new one the concept-game-mapper skill designs and Claude writes) and build the game content.

**The textbook is the ground truth.** Every answer in every game is a fact the textbook states, stored with a word-for-word quote (`core/facts.py`), or an outcome a deterministic **calculator** computes (`core/calculators`; genetics is one plugin). A calculation no calculator offers gets a **generated adapter** (`packs/adapters/bio2e/`), kept only if it reproduces every result the book states, and served to students only after a person approves it. The game never relies on the LLM to get the science right. Add a row to `docs/agents.md` for any new Claude call (a test enforces it).

## §12.2's scope

A §12.2 game (Punnett Duel, Hex Settlers) covers only what §12.2 teaches:

- dominant and recessive alleles (phenotype vs. genotype);
- monohybrid crosses (Punnett square);
- test cross;
- incomplete dominance;
- codominance;
- multiple alleles;
- X-linked (sex-linked) traits;
- lethal alleles (recessive and dominant).

Topics from other sections are out of scope, even closely related ones: dihybrid crosses, independent assortment and epistasis (§12.3), linkage (Ch. 13). Every section's concept map lists its own `out_of_scope` terms, and validation and grounding enforce them; there is no global genetics fallback.

Teammates' game ideas (Bloodlines, Allele Arena, a Civ-style game, Gene Poker) reuse the same core. New kinds of game come from engine generation, checked by the sandbox gates, with two hand-written references: Cycle Sprint (§10.2, answers from facts) and Punnett Duel (§12.2, answers from the genetics calculator).

## Tech stack

Turn-based games only, so no game engine.

- **Frontend:** React, TypeScript, Vite 5, `react-router-dom`. Each engine has its own React screen, built separately with the screen kit and shown in a sandboxed iframe.
- **Backend:** Python and FastAPI; Pydantic and jsonschema; SQLite for the event log, the library index, pipeline runs, and the learner model.
- **AI:** the Anthropic Python SDK (`claude-opus-5-5`): structured output with validation-feedback retries for the pipeline, server-side web search for game research. Games play a scripted rival; Claude only builds them.
- **Content pipeline:** lxml for CNXML extraction, then Claude for concept maps, packs, and engines, each checked by `core/validation` and the sandbox gates.
- **Tooling:** pytest, pip with `pyproject.toml`, npm.

## Folder structure

```
openstax-game-agent/
├── content/
│   ├── extracted/bio2e-12-2.json, bio2e-10-2.json   # committed extracts
│   └── bio2e-index.json                            # every section of the book, for ranking
├── packs/
│   ├── concepts/bio2e-12-2.concepts.json           # golden concept maps (§12.2 facts + genetics,
│   ├── concepts/bio2e-10-2.concepts.json           #   §10.2 facts only)
│   └── adapters/bio2e/                             # generated adapters, registry.json (a person approves each)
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
│   ├── examples/cycle_sprint/, punnett_duel/       # hand-written reference engines
│   ├── shipped/<game id>/                          # approved generated games every clone starts with (python -m games.ship)
│   └── registry.py, scripted.py, builtins.py, ship.py
├── server/                                         # FastAPI: games, library, instructor, dashboard APIs
├── web/                                            # React client; web/engine-host/ hosts engine screens
├── skills/                                         # agent and orchestrator skills, each with its instructions
├── docs/
├── tests/
└── data/                                           # runtime state (gitignored)
```

Keep `games/`, `server/`, and `web/` thin; shared logic lives in `core/`.

## Rules

- **The textbook is the ground truth; never let the LLM write answer keys.** Every answer is a textbook fact (an exact quote from a passage of the fact's concept, with typed fields whose values appear in the quote) or a calculator result. Packs name facts (`"fact": id`) or calculator inputs; engines read the answer from them.
- **Never hardcode genetics.** Only `core/genetics`, `core/calculators/genetics.py`, and the engines built on it (Punnett Duel, Hex Settlers) may know about alleles, crosses, or inheritance patterns. Pipeline, ranking, research, grounding, validation, analytics, and the web work for any section.
- **Coverage:** every learning objective in a concept map needs a concept with a fact or a calculator.
- **No misconceptions:** concept maps from v0.3 have none (wrong ideas vary by school, the book rarely states them, and invented ones mislead). Older v0.1/v0.2 maps that list them still load.
- **Provenance:** every concept, fact, and habitat cites a passage ID that exists in the section's extract. Research sources must be pages its own web searches returned.
- **Generated adapters:** a concept whose calculation no calculator offers is `needs_adapter` (facts-only) until the adapter writer's code passes the gate (`core/validation/registry.py`). Only a person sets `"approved": true` in `packs/adapters/bio2e/registry.json`; the library won't approve a pack or game that needs an unapproved adapter.
- **Validation:** `core/validation` checks schema, provenance, facts, recomputed calculator answers, coverage, scope, and solvability. The pipeline must pass it, and the server runs it when loading a pack. Generated engines must also pass the sandbox gates.
- **Agent instructions** live in each skill's folder (`skills/<agent>/prompt.md`, or `skills/pack-builder/generated.md`), which the API path loads as the system prompt (`core/pipeline/prompts.py`). Edit an agent's rules there, never as a string in code.
- **License:** Biology 2e is CC BY-NC-SA 4.0. Packs derived from it carry attribution and stay non-commercial and share-alike.
- **Scripted rival:** games never call Claude while they are played; every game's rival is `games/scripted.py`, which plays the best-scored move the engine offers.
- **Default branch:** `master`, not `main`.

## Grounding

How every explanation the rival gives stays tied to the textbook (`core/grounding.py`):

1. **Facts come from the textbook or a calculator, not the LLM.** Claims are textbook facts (`{fact}` or `{fact, field, value}`, facts of that turn, passage cited, values equal to the book's) or calculator results (`{field, value}`), and the engine reads them from the pack's facts or the calculator.
2. **Explanations quote the section:** a fact's template quotes its passage word for word (`fact_request`), and a calculator's cites the concept's passages.
3. **Explanations have a fixed shape:** `{text, citations: [passage_id], claims: [{type, value}]}`. Prose without citations is rejected.
4. **A deterministic check runs before the student sees anything** (no LLM): every cited ID exists and belongs to the turn's concept passages; every fact claim matches the fact and every calculator claim the result; every fraction, ratio, or percentage comes from the calculator result or a cited passage; no `out_of_scope` term appears. Each result is logged; the sandbox gates run the check on every simulated game, so an engine whose explanations fail is never saved.
5. **The source passage is shown** word for word next to the explanation.
6. **Everything is logged** to SQLite, including each check's result.

**Storage decision:** content stays as validated JSON files (extract, concept map, packs); no vector or graph DB. A section (about 77 KB, 15–20k tokens) fits in context, the concept map is already the graph, and runtime data that needs queries goes in SQLite. Revisit if one game must cover many chapters.

## Current status

`docs/developer-docs.md` describes the code in detail.

- **Built:**
  - Shipped games: the approved generated games in `games/shipped/` (Heart Courier, Helixle, Hex Settlers) are seeded approved into every library, so a fresh clone can play them; `python -m games.ship` refreshes them. Students play only approved versions; drafts play only in the instructor preview.
  - Versioned libraries of engines, packs, settings presets, and game data. Versions never change; students see only approved game data.
  - Settings presets: rule overrides, claim-evidence-reasoning (off, optional, or mandatory; a length check), and concept focus.
  - The pipeline from section to concept map to pack to game data, for any section, on the server (API key) or in Claude Code (`/game-pipeline` and `/game-research` run the agent skills in subagents; `run-pipeline`, in `server/pipeline_cli.py`, runs the checks and saves the run).
  - Engine ranking and web research for a new kind of game; engine generation in a subprocess sandbox, checked by gates. Generated screens use the screen kit (`web/engine-host/kit.tsx`), and `/game-pipeline` reviews each screen with the user before saving.
  - Web app: game picker, play pages, and the instructor pages (Library, Generate, Runs, Settings, Pair, Dashboard). The run page's Pack panel is an editable tree of the pack.
  - **Instructor dashboard** (`/instructor/dashboard`, `core/analytics`): per chapter, a line on what to reteach, practice sessions and accuracy, and the topics sorted by need, each with a mastery status, its most common wrong answers (or, for calculated topics, tries to the first right answer), its learning curve, and its objectives and passage. Anonymous and class-level; refreshes live. `demo-class` seeds a simulated class into `data/demo.sqlite`, and `python -m server.demo` serves it on port 8001.
- **Verified live (2026-10-28):** chapter 10 → ranking → research → a fresh §10.2 concept map → a generated Cycle Line engine, about $2.22, every stage on its first attempt.
- **Tests:** about 1,100 pytest tests; every Claude call is tested with a fake client. Live runs are manual and need the cost approved first.
- **Deferred:** a CER rubric (CER is a length check today), an AI rival.

## Commands

Setup, Docker, and credentials are in `README.md`.

```bash
.venv/Scripts/python -m pytest                       # all tests (about 4 minutes); a folder runs one area
cd web && npm run build && cd ..                     # rebuild the web client after UI changes
.venv/Scripts/python -m uvicorn server.main:app      # http://127.0.0.1:8000, data/game-agent.sqlite
.venv/Scripts/python -m server.demo                  # http://127.0.0.1:8001, data/demo.sqlite
```

Servers don't reload code: restart one after changing Python. Extracts are pinned to `openstax/osbooks-biology-bundle` commit `89c14e6d065606fdbe1e696ce2e8d9612a080147`; passage IDs are the native CNXML element IDs (for example `fs-id1404094`).
