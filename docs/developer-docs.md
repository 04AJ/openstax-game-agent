# Developer documentation

This document is for people working on the code: how the framework is built, how to set it up and run it, every instructor control and API endpoint, and how to test and change it. Teachers using the app should read the [user guide](user-guide.md) instead; for writing a new kind of game, see [add-an-engine.md](add-an-engine.md). For running the project, see the [README](../README.md); for its goals and learning design, [learning-design.md](learning-design.md); for how it will be evaluated, [evaluation.md](evaluation.md).

The whole path has been run against the live API: on 2026-10-28, chapter 10 went through ranking, research, a fresh §10.2 concept map, and a generated engine, for about $2.22.

## Start here

**What to read, in order:**

1. The [README](../README.md): what the project is, and the two ways a game is made (Claude Code skills, or the server with an API key).
2. This page's [Overview](#overview) and [Repository layout](#repository-layout).
3. [agents.md](agents.md): every place Claude is called, what checks its output, and the whole data flow from a textbook section to a student's screen.
4. [add-an-engine.md](add-an-engine.md), before you write or change a kind of game.
5. [CLAUDE.md](../CLAUDE.md): the project's rules in one page (Claude Code reads it too).

**Your first hour:**

1. Set up and build ([Setup and commands](#setup-and-commands)).
2. Start the server, open http://127.0.0.1:8000, and play one of the shipped games (Heart Courier, Helixle, Hex Settlers). Use Chrome, Edge, Firefox or Safari: some embedded browsers block the sandboxed frame games run in.
3. Open http://127.0.0.1:8000/instructor and look at each tab. The [instructor tools](#instructor-tools-in-detail) section below says what every control does.
4. Run the tests (`.venv/Scripts/python -m pytest`, about 5 minutes). They need no Claude credentials.
5. To see Claude build a game, open the repository in Claude Code and run `/game-pipeline` (no API key needed), or add credentials and use the **Generate** page ([Claude credentials](#claude-credentials)). Either way, the result waits as drafts on the **Runs** page.

**Where to change what:**

| To change... | Look in |
|---|---|
| What an agent is told (its rules) | `skills/<agent>/prompt.md` (the pack builder's is `skills/pack-builder/generated.md`). Never a string in code: both paths read these files (`core/pipeline/prompts.py`). |
| What checks a Claude document | `core/validation/` (concept maps, designs, adapters), `core/sandbox/gates.py` (engines and packs), `core/grounding.py` (explanations) |
| A pipeline stage | `core/pipeline/runner.py` and the stage's module (see [Pipeline](#pipeline)) |
| A kind of game | its folder in the library, or a reference engine in `games/examples/` ([add-an-engine.md](add-an-engine.md)) |
| The look shared by every game screen | `web/engine-host/kit.tsx` and `kit.css` (the screen kit) |
| A student or instructor page | `web/src/pages/` and `web/src/instructor/` ([Web client](#web-client)) |
| An API endpoint | `server/app.py` (games), `server/library.py`, `server/instructor.py`, `server/dashboard.py` |
| The dashboard's numbers | `core/analytics/` ([Instructor dashboard](#instructor-dashboard)) |
| A setting from the environment | `core/config.py` ([Environment variables](#environment-variables)) |

## Overview

The framework turns a section of OpenStax Biology 2e into a turn-based game against a scripted rival. [Agents and data flow](agents.md) lists every Claude call (what it reads and writes, what checks it, its fallback and cost) and draws the whole flow from the textbook to a student's screen. Content flows through four layers:

```
textbook section ──pipeline──▶ concept map ──builder──▶ pack ─┐
                                                              ├─▶ game data ──server──▶ game
                                    engine ─────────────────┤
                                    settings preset ─────────┘
```

- An **engine** is game code: the rules and the screen (for example, Heart Courier). Every engine is generated (or written the same way by hand), lives in the library, and runs in the sandbox.
- A **pack** is game content built from one section: for Heart Courier, levels of questions that each name textbook facts, and the route the blood cell travels; for Cycle Sprint, a track of question spaces; for Hex Settlers, a fictional species, its genes, regions of hexes with colonies and habitats, and levels, each teaching one concept whose crosses the genetics calculator works out.
- A **settings preset** tunes a game: rule numbers, the claim-evidence-reasoning (CER) check, and a concept focus the engine may use.
- **Game data** pins one version of each of the three. Students play game data.

Two rules hold everywhere:

- **The textbook is the ground truth; the LLM never writes answers.** Every answer is a textbook fact, quoted word for word and checked against its passage (`core/facts.py`), or the result of a calculator that is itself checked against what the textbook states. The genetics adapters in `core/genetics` are the first calculator; Punnett Duel and Hex Settlers use them. Nothing else may assume genetics: the pipeline, ranking, research, grounding, validation, and the web work for any section.
- **Everything cites the textbook.** Concepts, facts, pack items, and explanations cite passage IDs that exist in the section's extract, and validation checks every one.

## Repository layout

| Path | What it holds |
|---|---|
| `core/facts.py` | Textbook facts: the fact kinds, the checks that tie each fact to its passage, and `FactBook` lookups. |
| `core/calculators/` | The calculator registry: optional plugins that compute answers, each checked against what the textbook states. `genetics.py` is the first plugin; `generated.py` serves the generated adapters. |
| `core/runtime/`, `core/adapters.py` | Generated adapters: loading `packs/adapters/<book>/registry.json`, the code scan, and running each adapter in its own isolated process. |
| `core/genetics/` | Genetics adapters (Punnett squares, test crosses, lethal alleles, X-linked traits), wrapped by the genetics calculator. Punnett Duel and Hex Settlers also import them directly. |
| `core/schema/` | JSON Schemas: concept map, adapter registry, game design, explanation, game settings, game data, generation request. An engine's pack schema is its own `pack.schema.json`. |
| `core/validation/` | `validate-pack` and the checks behind it, for concept maps, adapter registries, and game designs: schema, provenance, facts, recomputed answers, objective coverage, scope, and the generated-adapter gate (`registry.py`). Packs are checked by their engine's gates in the sandbox. |
| `core/library/` | The versioned library of engines, packs, settings, and game data. |
| `core/pipeline/` | The content pipeline: extract, concept map, generated adapters, game design, engine generation, pack builders, and the runner. |
| `core/game_interface.py` | The contract between the server and any engine. |
| `core/engine_base.py`, `core/engine_pack.py` | `BaseGame` and `EnginePack`: the shared half of every generated engine. |
| `core/grounding.py` | The grounding check every explanation passes, and `fact_request` for fact-based turns. |
| `core/sandbox/` | Runs generated engines in their own process, checks them (gates), and builds their UIs. |
| `core/analytics/` | The instructor dashboard: graded answers from the event log, tied to their section, chapter, and topic, and summarized per chapter. |
| `games/registry.py` | The `EngineSpec` for a library engine version (`engine_for`, `generated_spec`), and the library's sandboxed pack and settings checks (`library_hooks`). |
| `games/scripted.py` | The scripted opponent every game plays: it shows the explanation the student is owed and plays the engine's highest-scoring move. |
| `games/builtins.py` | Opens the library and seeds it from the repository: the `default` settings preset and the shipped games. |
| `games/shipped/` | The approved games every clone starts with (Heart Courier, Helixle, Hex Settlers: Island Crosses): each game's engine version, pack, and game data. |
| `games/ship.py` | `python -m games.ship`: copies approved games from a library into `games/shipped/`. |
| `games/generated/` | Source copies of engines the pipeline generated (Heart Courier, Hex Settlers), for reading and review. Nothing loads them. |
| `games/examples/cycle_sprint/` | A complete fact-based engine (§10.2) written the way generated engines are: answers from textbook facts. A generator reference. |
| `games/examples/punnett_duel/` | A complete calculator-based engine (§12.2): answers from the genetics calculator. A generator reference. |
| `server/` | The FastAPI server: games, the library API, the instructor API, and the dashboard API. `demo_class.py` (`demo-class`) seeds a simulated class for showing the dashboard, and `demo.py` runs the server on that database. |
| `web/` | The React client: game picker, the play page (which hosts each engine's screen), instructor pages. `web/engine-host/` hosts the engines' screens. |
| `skills/openstax-section-extractor/` | The CNXML extractor (command line and importable). |
| `content/extracted/` | Extracts committed to the repository (§12.2, §10.2, §12.3 and §40.3), so tests and those sections need no network. |
| `content/bio2e-index.json` | An index of every section in the book, for engine suggestions. |
| `packs/concepts/` | Concept maps: the hand-built golden maps for §12.2 (facts plus the genetics calculator) and §10.2 (facts only), and the maps the Heart Courier (§40.3) and Hex Settlers (§12.2) runs made. |
| `packs/adapters/bio2e/` | The generated adapters, their registry, and the concept maps whose checks gate them. |
| `tests/` | pytest suites, one folder per area. |
| `docs/` | This document, the user guide for teachers (its screenshots are in `docs/images/user-guide/`), agents and data flow, adding an engine, and the learning design and evaluation plans. |
| `data/` | Runtime state: SQLite, the library, and pipeline runs. Gitignored. |
| `Dockerfile`, `docker-compose.yml`, `.dockerignore` | The container image and how to run it (see Docker). |

## Setup and commands

Requirements: Python 3.11 or newer, and Node.js 18 or newer with npm.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # macOS/Linux: .venv/bin/python
cd web && npm install && npm run build && cd ..
```

| Task | Command |
|---|---|
| Run the server | `.venv/Scripts/python -m uvicorn server.main:app` then open http://127.0.0.1:8000 |
| Work on the client | the server command above, plus `npm run dev` in `web/` (Vite forwards `/api` to port 8000) |
| Run the tests | `.venv/Scripts/python -m pytest` |
| Type-check and build the client | `npm run build` in `web/` |
| Validate a concept map or pack | `.venv/Scripts/validate-pack <files>` |
| Extract a section | `.venv/Scripts/python skills/openstax-section-extractor/scripts/extract.py 12.2 --ref <sha>` |

### Docker

`Dockerfile` builds one image in two stages:

1. **web:** `node:22.11.0-bookworm-slim` runs `npm ci` and `npm run build` in `web/`.
2. **runtime:** `python:3.11.10-slim-bookworm` installs the package editable with the `server`, `llm`, and `extract` extras (editable, so the code finds `content/`, `packs/`, and `web/` beside it). It also gets the Node.js binary, `web/node_modules`, and `web/dist` from the first stage. Node and `node_modules` are there at run time because engine generation builds each new engine's screen with the client's Vite (`core/sandbox/ui_build.py`).

The server runs as a non-root `app` user on `0.0.0.0:8000`, and `/app/data` is its default data folder (`core/config.py`), so all runtime state is in the `/app/data` volume (the database is `/app/data/game-agent.sqlite`). A health check polls `/api/health`. `.dockerignore` keeps `.git`, `.venv`, `.env`, `data/`, build output, and `tests/` out of the image. `docker-compose.yml` publishes port 8000 on 127.0.0.1 only, passes `ANTHROPIC_API_KEY` through from the shell or `.env`, and keeps `/app/data` in the named volume `game-agent-data`.

The container also wraps the engine sandbox. A generated engine already runs in its own process with no Anthropic credentials; inside the container, that process can't reach the host's files either.

| Task | Command |
|---|---|
| Build and start | `docker compose up --build` |
| Stop (keep data) | `docker compose down` |
| Stop and delete the data | `docker compose down -v` |
| Logs | `docker compose logs -f app` |

The image has no `tests/`; run the tests with the virtual environment.

### Environment variables

| Variable | Default | Effect |
|---|---|---|
| `ANTHROPIC_API_KEY` or `ANTHROPIC_AUTH_TOKEN` | unset | Credentials for Claude. An `ant auth login` profile also works. Without credentials, the pipeline is off; games play the same, since no Claude call happens during play. |
| `GAME_AGENT_DB` | `data/game-agent.sqlite` | The SQLite file for events, the library index, and runs. |
| `GAME_AGENT_LIBRARY` | `library/` next to the database | Where library versions are stored. |
| `GAME_AGENT_JOBS` | `skill-jobs/` next to the database | Where the skills' jobs (`server/pipeline_cli.py`) are kept. |
| `GAME_AGENT_SHIPPED` | `games/shipped/` | The shipped games seeded into every library (the tests point it at an empty folder). |
| `GAME_AGENT_PIPELINE` | `1` | `0` turns the pipeline off. |
| `GAME_AGENT_PIPELINE_MODEL`, `GAME_AGENT_PIPELINE_EFFORT` | `claude-opus-5-5`, `high` | The pipeline's model and effort. |

`core/config.py` reads them all; new code reads settings only through `config.env(name)`.

### Claude credentials

Only making games uses Claude: the pipeline, and the Generate page's ranking and research. Playing, the library, approving, pairing, settings, and the dashboard work without credentials, and so do all the tests.

- **On your own machine:** run `ant auth login` (a browser sign-in to a Claude Console account; no key to copy), or set `ANTHROPIC_API_KEY`. Then restart the server: it reads credentials when it starts. `GET /api/instructor/status` (and the Generate page's banner) says whether the pipeline can call Claude, and why not.
- **In Docker:** set `ANTHROPIC_API_KEY` in your shell, or in a `.env` file next to `docker-compose.yml`.
- **Without credentials:** run the same agents in Claude Code with `/game-pipeline` and `/game-research` ([agents.md](agents.md#running-the-agents-in-claude-code)).
- **Cost:** the run page estimates each run's cost from its token counts. A live run (chapter 10 through ranking, research, a concept map and a new engine) cost about $2.22. Live runs are manual; agree on the cost first.

### Local data

Everything the server writes is under `data/` (gitignored), or wherever `GAME_AGENT_DB` points:

| Path | What it holds |
|---|---|
| `data/game-agent.sqlite` | The event log (`games`, `events`), the library index (`library`), and runs (`runs`, `run_outputs`). |
| `data/library/<kind>/<id>/v<n>/` | Library versions: an engine's files, a pack with its concept map and extract, a settings preset, game data. |
| `data/runs/<run id>/` | A pipeline run's request, extract, concept map, pack, and report. |
| `data/skill-jobs/<job>/` | Claude Code jobs (`run-pipeline`): each agent's task, response, and feedback files. |
| `data/demo.sqlite` | The simulated class for the dashboard (`demo-class`, served by `python -m server.demo` on port 8001). |

- **Start fresh:** stop the server and move `data/` aside. The next start seeds the `default` settings and the shipped games again.
- **A second database:** set `GAME_AGENT_DB` (and optionally `GAME_AGENT_LIBRARY`) before starting a server, for example to try something without touching your library.
- **Removing an entry:** versions never change and the API has no delete. To remove one by hand, stop the server, back up the database and the entry's folder (`data/_removed/` is gitignored), delete its rows from `library` and `run_outputs`, delete runs left with no outputs, and move its folder out of `data/library/`. Past play stays in the event log; the dashboard counts games whose pack is gone as unlinked and leaves them out.

## Game settings

Every game keeps its own copy of the rules. `BaseGame(pack, seed=..., opponent=..., settings=...)` takes a settings preset (`core/schema/game-settings.schema.json`), and `engine_rules(RULES, settings)` (`core/engine_base.py`) merges it onto the engine's own `RULES`. With no settings, a game uses the defaults. The `default` preset, seeded into every library, changes nothing.

A preset for Hex Settlers looks like this:

```json
{
  "schema_version": "0.1",
  "settings_id": "short-mandatory-cer",
  "name": "Short game, CER required",
  "rules": { "rounds": 16, "settle_points": 4 },
  "cer": { "mode": "mandatory", "min_chars": 20, "bonus": 1 },
  "concept_focus": ["codominance"]
}
```

- **`rules`** overrides any key of the engine's `RULES` (Hex Settlers: `rounds`, `settle_points`, `wrong_points`, `hex_points`, `test_cost`, `rival_pace`, `reserve`; Heart Courier: `rounds`, `wrong_steps`). Values whose default is a fraction are read as fractions. An unknown key, or `rounds` below 1, raises `ValueError`, so the preset can't be paired with that engine. `GET /api/library/engine-rules` lists every engine's rules and defaults for the Settings page.
- **`cer`** is a length check only: claim, evidence, and reasoning each need at least `min_chars` characters (default 15).
  - `off`: reasoning is ignored and earns nothing.
  - `optional` (the default): a complete CER earns `bonus` points (default 1).
  - `mandatory`: an answer is refused without a complete CER, and the game state is left unchanged. A complete one still earns the bonus.

  An engine may ask for CER on only some questions (`reasoning_asked`; see The engine contract).
- **`concept_focus`** is a list of concept ids the engine may use; `BaseGame` keeps it as `self.focus`. Hex Settlers starts at the first level that teaches one of them. Unknown ids raise `ValueError`, and pairing refuses a preset that focuses on concepts the pack's concept map doesn't define. Presets saved before v0.3 concept maps may still carry `misconception_focus`; it loads and is ignored.

The game's view for the client includes `rules` and `cer: {mode, min_chars, bonus, ask, prompt}`. The screen kit's `<Reasoning>` shows the CER boxes only when the view asks for them. The game's first event (`start`) records the rules in force.

## Section scope

Each concept map can list what its section does not teach:

```json
"out_of_scope": {
  "topics": ["dihybrid crosses", "independent assortment", "epistasis"],
  "terms": ["dihybrid", "epista*", "independent assortment", "linked genes"]
}
```

- **`terms`** are matched case-insensitively as whole phrases. A trailing `*` matches any word ending. A term never matches the end of a hyphenated word, so `linked genes` does not match "X-linked genes".
- **`topics`** are the readable names of what the section leaves out. They stay with the concept map, which the agents that write games for the section read, and a loaded pack carries them as `out_of_scope_topics`.
- Concept maps v0.2 must have the field. There is no fallback list: a v0.1 map without it gets no scope check (`scope_pattern` returns `NO_SCOPE`, which matches nothing), and validation warns.

`scope_pattern(concepts)` and `scope_topics(concepts)` build these. Validation checks concept maps (except the term list itself) against them, and every pack gets the same check (`generic_pack_issues`). A loaded `EnginePack` carries `section` and `scope`, which the grounding check uses (the instructions gate builds the same pattern from the concept map), so nothing says "12.2" unless the pack is §12.2.

## Textbook facts

Concept maps (schema v0.2) hold `facts`: the statements a section teaches, which every game answers from. The concept mapper writes them, once per section, for every engine to share.

```json
{"id": "hemizygous-definition", "concept": "x-linked", "kind": "definition",
 "statement": "Males are hemizygous: they have only one allele for each X-linked characteristic.",
 "passage": "fs-id1837277",
 "quote": "Males are said to be hemizygous, because they have only one allele for any X-linked characteristic",
 "fields": {"term": "hemizygous", "meaning": "only one allele for any X-linked characteristic"}}
```

- **Kinds and fields** (`core/facts.py` `KINDS`): `definition` {term, meaning}, `sequence` {sequence, item, position}, `ordering` {sequence, items}, `classification` {item, category}, `property` {subject, property}, `function` {structure, function}, `location` {item, place}, `cause_effect` {cause, effect}, `comparison` {subject, other, difference}, `quantity` {subject, value, unit?}, `example` {example, of}.
- **`fact_issues`** (deterministic, run by `validate_concepts`):
  - the passage exists and is one of the fact's concept's passages;
  - the quote is word for word in the passage (case, whitespace, curly quotes, and dashes normalized);
  - the fields are exactly its kind's;
  - an `ordering` lists two or more items, and the quote names them in that order ("prophase, prometaphase, metaphase, anaphase, and telophase"). Use `sequence` only when the quote states a position ("the first stage");
  - **every field value is in the quote.** A string must appear as a whole phrase (a plural ending may differ). A number must appear as digits, a number word, or an ordinal ("first" is 1). So a game asking "which stage comes first?" answers with words the textbook's own sentence contains. `statement` is the student-facing paraphrase; games answer from `fields`.
- **Coverage:** every learning objective needs a concept with at least one fact, or with a calculator (`adapter`).
- **Every fact:** a warning (`facts`) lists each cited body paragraph that no fact quotes, since its facts may be missing from the map. Reviewers and the concept mapper's retries use it; it never fails a map.
- **No misconceptions from v0.3.** Wrong ideas vary by school, the book rarely states them, and invented ones mislead, so the mapper doesn't write them and the schema forbids them. Maps made earlier (v0.1 and v0.2) still load, and their misconceptions are still checked: each needs `corrected_by` (facts of the same concept that show the idea is wrong) unless it has a calculator `signature`.
- **Calculators:** `adapter` is optional in v0.2. When set, it names a calculator operation (see Calculators). The concept needs `textbook_checks`, which are rerun through the calculator, plus whatever the plugin requires (genetics: `example_gene` and `problem_templates`). A concept with neither facts nor an adapter is a warning ("nothing a game can ask about").
- **v0.1** maps (from before facts) still validate, but can't hold facts or `corrected_by`.
- **Golden maps:**
  - **§12.2** is v0.3 with 40 hand-written facts. Its three concepts that no adapter computes (pedigrees, ZW sex linkage, haploid inheritance) are covered by facts. It validates with one warning, the every-fact list (13 cited paragraphs no fact quotes yet).
  - **§10.2 (The Cell Cycle)** is taught through facts alone: 7 concepts, 49 facts (definitions, the orders of the cell cycle, interphase, and mitosis, what happens in each stage, animal vs. plant cytokinesis, G₀). It is v0.3 and validates with one warning, the every-fact list (7 cited paragraphs no fact quotes yet).
- **`teachable_concepts(map)`** (`concept_map.py`) lists concepts with facts or a calculator. Run reports (`detail.facts`, `detail.teachable`) and the concept preview (`facts` per concept; `counts.facts`, `counts.teachable`) use it, and a run warns when fewer than 2 concepts are teachable.
- **`FactBook(concept_map)`**: `get`, `value(id, field)`, `for_concept`, `of_kind`, `sequence(name)` (sequence facts in order), and `order(name)` (a sequence's items, from its ordering fact, else its sequence facts).

## Grounding

Every explanation a student sees passes `core.grounding.check` (`BaseGame.log_explanation` runs it). The rival is scripted and shows the turn's template, so no explanation text comes from an LLM. Its claims are textbook facts or calculator results:

- **Fact claims:** `{"fact": id}`, or `{"fact": id, "field": f, "value": v}`. The check confirms:
  - the fact is in the concept map and is one of this turn's facts (`request.textbook_facts`);
  - the explanation cites the fact's passage;
  - a given field exists and its value equals the textbook's (strings compared normalized, numbers numerically, orderings item by item, in order).

  `request.required_facts` must all be claimed.
- **Calculator claims** (`{"field", "value"}`) must equal `request.facts`, the calculator result (`{}` for a fact-based turn).
- **Text:** every ratio, fraction, and percentage must be in the calculator result or a cited passage. A fact-based explanation therefore can't state "1/2 of mitosis" unless the textbook does. Citations must be allowed for this turn, and out-of-scope terms are refused.
- **`fact_request(pack, element, fact_ids, kind=, lead=)`** builds the `ExplanationRequest` for a turn whose answer is textbook facts. Its template opens with the engine's `lead` and then quotes each fact word for word ("The textbook says: …"). It claims each fact and cites each fact's passage, so the template passes the check by construction. The request may cite the facts' concepts' passages, and its `brief` lists the facts, for the record. `element` can be an id string.
- **Packs** expose `facts` (a `FactBook`): `EnginePack` loads it from the pack's concept map. The scripted rival (`games/scripted.py`) shows each request's template, so a fact-based engine needs nothing else.
- The explanation schema (`core/schema/explanation.schema.json`) allows both claim forms.
- **Logging:** each explanation is an `explanation` event, followed by a `grounding` event with the check's result (`passed`, `problems`, `source`). The `grounding` SQL view in `server/db.py` reads them. The sandbox gates refuse an engine unless every explanation in its simulated games passes, so a failed check in play points to a case the simulated games missed.

## Calculators

Some content is better computed than quoted, like every outcome of a Punnett cross. `core/calculators` is a registry of optional plugins for that. A concept names an operation as its `adapter`. Validation trusts a calculator only because it reruns the concept's `textbook_checks` (results the textbook states, with the passage that states them), and, in an older v0.2 map, confirms each misconception `signature` really is wrong.

- **A plugin** has a `name`, a `description`, and `operations`. Each `Operation` has a `label` (how an instructor would name it), a `description` (for prompts), and a `signal` (a regular expression for phrases showing a section teaches it). A plugin also implements:
  - `run(operation, inputs)`, returning a JSON-ready result or raising `CalculatorError`;
  - `concept_issues(operation, concept)`, the plugin's own rules for a concept that names it;
  - `describe()`, every operation for prompts.
- **Registry functions:** `register(plugin)` (operation names must be unique across plugins), `operation(name)` (bare `codominance` or qualified `genetics.codominance`), `run(name, inputs)`, `operations()`, `labels()`, `signals()`, `describe()`.
- **Genetics** (`core/calculators/genetics.py`) wraps `core/genetics`. Its operations are the eight adapters. Its inputs are `gene` (a `TEXTBOOK_EXAMPLES` key) plus `parent1`/`parent2`, or `phenotype` for `test_cross`. It requires `example_gene` and `problem_templates` and checks that they fit the operation. The concept map schema doesn't encode any of this: textbook checks and signatures hold `passage`/`expect` (or `field`/`wrong_answer`) plus free calculator inputs, and a template's `ask` is a string the plugin checks.
- **Callers:**
  - concept-map validation;
  - the book index's `signals`;
  - ranking's labels (`engine_fit.PATTERN_LABELS`);
  - research's pattern checks;
  - the concept-mapper and engine-generation prompts (`describe()`).

  Engines take answers from it through `core.calculators.run`; genetics engines (Punnett Duel, Hex Settlers) may import `core/genetics` directly.

### Generated adapters

A concept whose answers are a calculation no plugin offers is marked `needs_adapter: <name>` in its concept map (v0.3), with the results the book states as `textbook_checks` whose inputs are spelled out in full (and an optional `tolerance` when the book's result is approximate). Until its adapter exists the concept is facts-only, and validation warns that its checks were recorded but not run. A concept that names a calculation without any stated result gets `no_adapter_reason` instead: nothing could verify an adapter. `needs_adapter` may not name a hand-written operation (use `adapter` for that).

- **The registry** (`packs/adapters/<book>/registry.json`, `core/schema/adapters.schema.json`) lists each adapter: `name`, `file`, `description`, `asks`, `inputs`, an optional `sample_field`, `used_by` (concept map and concept), `generated`, `approved`, and `approved_by`. The adapters stage keeps a copy of each concept map whose checks gate an adapter under `packs/adapters/<book>/concepts/`, named by its content.
- **The runtime** (`core/runtime`) scans an adapter's code (only `fractions`, `math`, `statistics`, `random`, `itertools`, `collections`, `functools`, `dataclasses`, `re`, `typing`, `numpy` and `scipy`; no `open`, `eval`, `getattr`, dunder attributes, or other imports) and runs it in a separate `python -I` process with a 10-second limit. Its result must be a JSON object.
- **The gate** (`core/validation/registry.py`, `validate-pack packs/adapters/bio2e/registry.json`): every textbook check of every concept an adapter serves is reproduced, run twice with the same result; no stated result appears in the code as a literal (a lookup table); the name isn't a hand-written operation's; and at least one check exists.
- **The plugin** (`core/calculators/generated.py`) makes every registered adapter an operation (its label is its name in words), so validation, prompts and engines use them like genetics. Results are cached by code and inputs. Running one a person hasn't approved raises `CalculatorError`, except inside `calculators.allow_unapproved()`: validation, the pipeline, the sandbox gates, settings checks while pairing, and the instructor's preview of a draft game. A sandbox worker is started with the adapters folder and whether it may run unapproved ones, so a student's game never does. `OPENSTAX_ADAPTERS_DIR` points it elsewhere (the tests use a temporary folder).
- **Approval** is a person's: read the code against the cited passages, then set `"approved": true` and `"approved_by"`. `Library.approve` refuses a pack, or a game, whose concept map uses an unapproved generated adapter and names it. When the adapter-writer's code changes, the approval is withdrawn.

## Library

`core/library/store.py` stores four kinds of entries, each versioned:

```
data/library/
  engines/<id>/v<n>/manifest.json           (plus engine.py, pack.schema.json, example-pack.json, ui/ for generated engines)
  packs/<id>/v<n>/pack.json, concepts.json, extract.json
  settings/<id>/v<n>/settings.json
  games/<id>/v<n>/game.json                 (pins engine, pack, and settings versions)
```

- **Versions never change.** Each write creates the next version in a new folder. Only the status changes, from `draft` to `approved`.
- **Each version has `entry.json`** with its name, status, creation time, and parent version. The files are the source of truth. The `library` table in SQLite is an index rebuilt from them at startup (`Library.reindex`).
- **Packs are self-contained.** A stored pack points at the concept map and extract beside it, so the engine's `load_pack(entry.file, root=entry.path)` loads it as an `EnginePack`.
- **Checks come from the engines.** The library knows no engine itself: `open_library` gives it `library_hooks` (`games/registry.py`), which check a pack, and a settings preset when it is paired, in the sandbox against the latest version of the engine named by the pack's `game`. A pack for an engine the library doesn't have is refused.
- **IDs** are lowercase words joined by hyphens.

Main methods:

| Method | What it does |
|---|---|
| `put_pack(id, pack, concepts, extract, status)` | Stores a pack. Refused, with nothing left behind, if its engine's checks find problems (`generic_pack_issues`, then the engine's own `validate_pack`). `check_pack` runs the same checks in a scratch folder and saves nothing. |
| `put_settings(settings, status)` | Stores a preset after checking its schema. |
| `put_engine(manifest, status, files)` | Stores an engine manifest and files. Paths that escape the version folder are refused. |
| `pair(game_id, title, engine, pack, settings, status)` | Creates game data. Each part is `(id, version)`, where a version of `None` means the latest. |
| `approve(kind, id, version)` | Marks a version approved. Game data needs its three parts approved first. A pack or game whose concept map uses a generated adapter no person has approved is refused. |
| `get`, `versions`, `list(kind, status)`, `read`, `resolve_game` | Read entries. `list` returns the latest version of each ID (or the latest with that status). |

`pair` refuses game data when the pack is for a different engine, when the settings focus on concepts the pack's concept map doesn't define, or when the engine's settings check rejects the preset.

`games/builtins.py` `open_library()` seeds one approved entry of its own, the `default` settings preset (`seed_builtins`), which changes no rule. Seeding writes a new version only when the repository content has changed. There are no built-in engines: every engine is a library entry run in the sandbox.

**Shipped games.** `open_library()` then seeds the approved generated games kept in `games/shipped/<game id>/` (`seed_shipped`), so every clone and the Docker image start with them: Heart Courier, Helixle and Hex Settlers today (Mendel Circuit is left out on purpose). Each folder holds `game.json` (`{game_id, title, engine, pack, settings}`, ids only; `settings` is `default`, or a preset copied to `settings/settings.json`), `engine/` (the engine version's files: `manifest.json`, `engine.py`, `ui/` with its built `ui/dist`, ...) and `pack/` (`pack.json`, `concepts.json`, `extract.json`). Each part is written only when no version of that entry has the same content (files compared byte for byte, JSON by value; a game matches any version of the `default` preset), and is then approved; otherwise the newest matching version is used. So a library that already has a shipped game, or newer versions of its own, gets nothing new, and changing a shipped game in the repo adds one approved version everywhere. Engines are written approved without the instructions check, since a person approved them where they were shipped from and their instructions may predate today's limits; packs pass `put_pack`'s checks and games are approved like any other. `is_built_in` counts the shipped versions, so their runs are `built-in`. `GAME_AGENT_SHIPPED` points at another folder; the tests use an empty one (`tests/conftest.py`), except `tests/library/test_shipped.py`. `.gitattributes` keeps git from changing line endings under `games/shipped/`.

`python -m games.ship <game id>... [--all] [--library data/library]` (`games/ship.py`) writes a game's latest approved version, and exactly the engine and pack versions it pins, to `games/shipped/<game id>/`, replacing what was there. A game with no approved version, or one pinning a draft, is refused. `--all` ships every game with an approved version, so check what it adds.

## Server and API

`server/app.py` `create_app(...)` opens the library, seeds the `default` settings and the shipped games, and builds every game from game data. Every game runs in its engine's sandboxed process and plays the scripted rival. Games live in memory, and every event is also written to SQLite. Loaded game data is cached per (id, version), which is safe because versions never change.

**Concurrency.** FastAPI runs the endpoints in a thread pool, so requests run at the same time. The library (`Library`), the runs (`RunStore`), and the event log (`EventLog`) each share one SQLite connection between those threads, and every statement on it, reads included, runs under that store's lock. A library write also takes a second lock for its whole length, since the pack checks it runs can take seconds; reads wait only for single statements, never for a write's checks. `RunStore.adopt` runs one at a time, so a version never gets two runs. The dashboard opens its own read-only connection per request. `tests/test_concurrency.py` reads and writes from many threads at once.

| Parameter | Default | Meaning |
|---|---|---|
| `db_path` | `GAME_AGENT_DB` | The SQLite file. The library and runs live next to it unless `library_root` is given. |
| `library_root` | `GAME_AGENT_LIBRARY` | Where library versions are stored. |
| `pipeline_llm` | `"auto"` | `"auto"` (Claude when credentials exist), `None` (no pipeline), or a `StructuredLLM` (tests). |
| `web_dist` | `web/dist` | The built client. |

### Game endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/games` `{game_data_id, game_data_version?, seed?, opponent?, start_level?, preview?}` | Start a game of that game data (there is no default game; a request without `game_data_id` is a 422). `opponent` may only be `"scripted"` (the default); anything else is a 422. Which version: `game_data_version`, else the latest approved version (404 if there is none). Drafts are playable only in an instructor's preview (`preview: true`, or any `start_level`): then a missing version means the latest version, draft or not; a student's game that names a draft version is a 403. Every game view carries `how_to_play` and `tips` (rules filled in), `pack_levels` (`[{id, title}]`, the pack's `levels` list when it has one of objects with ids, else `[]`) and `start_level`. With `start_level` (the instructor preview's **Start at** menu), the game plays a copy of the pack whose `levels` start at that level: the first order the engine's pack checks (`Library.check_pack`) accept, of those `start_orders` lists (the levels from it on; all of them from it round to the start; then it, followed by the earlier levels right before it, so a level stays next to earlier ones it shares something with, such as a Hex Settlers region); it is written once to `<library>/.previews/<pack>-v<n>-<level>/` and cached, and the game logs a `start_level` event. 400 for a level the pack doesn't have, or one no order passes. The first level is the pack itself. |
| `GET /api/games/{id}` | The game's view for the student (see The engine contract): `id`, `engine`, `round`, `rounds`, `over`, `winner`, `rules`, `cer`, `section`, `topics`, `license`, `scores`, `student_moves`, `state`, `opponent` (always the scripted rival), and `events`, plus `game_data`, `engine_info`, `how_to_play`, `tips`, `pack_levels`, and `start_level`. |
| `POST /api/games/{id}/actions` | One student action (see below). Illegal actions return 400 and change nothing. |
| `GET /api/games/{id}/passages/{passage_id}` | A passage from the game's own pack, with attribution. |
| `GET /api/health` | `{"ok": true}`, for Docker's health check. |
| `GET /api/library/engine-rules` | Each engine's rule names and default values (latest versions), which the Settings page suggests. |

Each engine defines its own actions, and its `student_moves()` lists every legal one as a complete action dict, which the view carries as `student_moves`. Cycle Sprint's, for example:

```json
{"type": "choose", "space": "prophase-choose", "choice": "prophase"}
{"type": "order", "space": "mitosis-order", "items": ["prophase", "prometaphase", "metaphase", "anaphase", "telophase"],
 "reasoning": {"claim": "...", "evidence": "...", "reasoning": "..."}}
{"type": "pass"}
```

An action may carry `reasoning` (claim, evidence, reasoning) when the view's `cer.ask` is true.

### Library endpoints (`server/library.py`)

| Endpoint | Purpose |
|---|---|
| `GET /api/library/{kind}?status=` | The latest version of each entry. `kind` is `engines`, `packs`, `settings`, or `games`. |
| `GET /api/library/{kind}/{id}` | Every version of one entry. |
| `GET /api/library/{kind}/{id}/v/{n}` | One version and its content. Packs also return the concept map; game data returns its parts. |
| `POST /api/library/settings` | A settings preset, saved as a new draft version with a `settings` run. |
| `POST /api/library/games` `{game_id, title, engine, pack, settings, status?}` | Pair game data. Each part is `{id, version?}`. Records a `pair` run. |
| `POST /api/library/{kind}/{id}/v/{n}/approve` | Approve a version. |
| `GET /api/library/engines/{id}/v/{n}/overview` `?settings=&settings_version=` | The run page's engine panel (`core/overview.py`): `{name, description, genre, gameplay_loop, win_condition, how_to_play, content, origin}`, with placeholders filled from the engine's RULES and the settings preset's rules (and its reasoning step), when one is given. `origin.kind` is `described`, `research` (with `brief`, and `edited` when the request's gameplay differs from `brief.design`), or `hand-written`. |
| `GET /api/library/packs/{id}/v/{n}/overview` | A pack's concepts and cited passages: `{section, concepts, unselected, passages, counts, engine_content}`, built from the version's own concept map and extract. The run page no longer shows it (the pack editor replaced that panel). |
| `GET /api/library/packs/{id}/v/{n}/editor` | The pack editor's data: `{entry, pack, envelope, schema, concepts, facts, passages}`. `schema` is the engine's pack schema (its `pack.schema.json` from its latest version, the one that checks its packs), `concepts` carry their topic color (`core/topic_colors.py`), and `passages` are those the concept map's facts and concepts cite. |
| `POST /api/library/packs/{id}/v/{n}/check` `{pack}` | `{problems}`: what saving this edited pack would be refused for (`Library.check_pack`, the same checks as `put_pack`, run in a scratch folder). Nothing is saved. |
| `POST /api/library/packs/{id}/v/{n}/edit` `{pack, game?}` | Saves an edited pack as the next draft version (400 if nothing changed or it fails the checks). The envelope (`schema_version`, `game`, `pack_id`, `section`, `concepts`, `source`, `license`) comes from version `n`, as do the concept map and extract; only the content and `title` are the editor's. With `game` (game data playing pack `id`, else 400 before anything is saved), a new draft game version pins the new pack with the same engine and settings versions. Recorded as an `edit` run; returns `{run, pack, game, warnings}`. |

Errors return `{"detail": {"message": ..., "issues": [...]}}`, with one line per validation or pairing problem.

### Web client routing

Any path outside `/api` that isn't a real file in `web/dist` returns `index.html`, so client routes load directly. `index.html` is sent with `Cache-Control: no-cache`, so browsers recheck it and pick up a new build (whose hashed asset names change) instead of running an old client against a changed API. Files outside `web/dist` can't be reached, and unknown `/api` paths return 404.

## Web client

The client uses `react-router-dom` 6.26.2. Routes are declared in `web/src/main.tsx`.

| Route | Component | Purpose |
|---|---|---|
| `/` | `pages/GamePicker.tsx` | Approved game data, each linking to its game. |
| `/play/:gameDataId` | `pages/PlayPage.tsx` → `pages/EngineGame.tsx` | One game, on whichever engine its game data pins (every engine's screen is hosted the same way): the latest approved version ("This game isn't available yet." if none is). The game in progress is saved in localStorage per game data entry, and resumes only while it plays that version. |
| `/instructor/preview/:gameDataId` | `pages/PlayPage.tsx` | The same, playing the latest version (draft or not), with a banner for draft games, and, for an engine whose pack has levels, a **Start at** menu (`EngineGame.tsx`) that starts a new game at any level (`start_level`). |
| `/instructor` | `instructor/InstructorShell.tsx` + `LibraryPage.tsx` | The shell (tabs and an outlet) around the library: the latest version of each entry in four lists, a summary per row, Play or Preview, Approve, and a version history per entry. |
| `/instructor/generate` | `instructor/GeneratePage.tsx` | Section → concept preview (checkboxes with fact-count and calculator badges; concepts with facts or a calculator can be selected) → existing or new engine → settings, title, game id, theme, notes → start a run. `?from=<run id>` fills the form from `POST /runs/{id}/duplicate`. |
| `/instructor/runs` | `instructor/RunsPage.tsx` | Every run, newest first, filtered by kind (generated by default; All, Paired, Settings, Imported, Built in), with a Kind column. |
| `/instructor/runs/:runId` | `instructor/RunPage.tsx` | One run: stages, attempts, issues, warnings, token usage and an estimated cost, the drafts it saved (Engine and Pack rows open `instructor/DraftPanels.tsx`; the Pack panel is the pack editor, `instructor/PackEditor.tsx`), Preview, and Approve all. |
| `/instructor/settings` | `instructor/SettingsPage.tsx` | Settings presets: a form that saves a new version (rule overrides, CER mode, concept focus), and approval. |
| `/instructor/pair` | `instructor/PairPage.tsx` | Engine → its packs (filtered by the pack summary's `game`) → settings → title → game data, then preview and approve. |
| `/instructor/dashboard` | `instructor/DashboardPage.tsx` | The class dashboard (see Instructor dashboard): a chapter's topics with their status, wrong answers or tries, and learning curve (`components/charts/Charts.tsx`), refreshed every 5 seconds while the tab is visible. |
| anything else | `pages/NotFound.tsx` | |

**The play-page layout:** every page where a game is played shows `components/HomeButton.tsx`: in `EngineGame`'s header beside **New game** (outside the engine's iframe, so engine screens never need their own), and in the loading and error states of `EngineGame` and `PlayPage`. On `/play/...` it links to `/`. On `/instructor/preview/...` it reads **Back to instructor** and links to the router state's `from` (the Library, Pair, and run pages pass their own path as `state={{ from }}` on their Preview links), or `/instructor` without one. Leaving never ends a game: the game id stays in localStorage per game data entry, so coming back resumes it, as long as the page still plays that version (after a new version is approved, or a new draft is saved for a preview, a new game starts).

**How to play:** `EngineGame` shows **❓ How to play** in its header (beside **Home** and **New game**, outside the iframe) whenever the view has `how_to_play` steps, and opens `components/HowToPlay.tsx`'s generic `Walkthrough` with them. It opens by itself the first time a browser plays an engine (`engine.howto-seen.<engine id>` in localStorage). The `Walkthrough` shows one step at a time with **Skip**, **Back**, and **Next**. **Tips:** `components/Tips.tsx` `useTips` shows the view's `tips` one at a time in a `TipPopup` beside the game (bottom right, outside the iframe; it closes after 9 seconds, on **Got it**, or for good on **Turn off tips**, `tips.off`). A move's tip shows when the page sends that action type (`onMove`, for the iframe's `act` messages); from new events since the last view, `wrong` shows for a student event with `correct: false`, `rival` for any opponent event, and `end` for `game_over`; `start` shows when a game with no student events opens. A resumed game starts from its latest event, so old events don't replay tips. Tips wait while the walkthrough is open. Each shows once per engine (`tips.seen.<engine id>`); previews don't remember them, so an instructor sees every tip. The Library's engine rows show a **no instructions** tag and **Add instructions** (which polls the job with `finishJob`) instead of **Approve** when `summary.instructions` is false, or a **long instructions** tag and **Shorten instructions** when `summary.outdated_instructions` is true (the older format); engine summaries also carry `how_to_play`.

`web/src/api.ts` wraps every endpoint. `ApiError` carries `issues` from library and instructor errors. Citations fetch passages through the game, so each game shows its own pack's text.

### Instructor pages

- **`instructor/common.tsx`** holds what the pages share: `useAction()` (returns `[busy, problem, run, clear]`; `run(fn)` sets busy and turns any thrown error into a problem), `ProblemBanner` (a message plus the `issues` list from an `ApiError`), `StatusBadge`, `slugify` (titles and names to ids), `formatDate`, and `estimatedCost(usage)` (dollars from token counts at Opus 5.5 prices, cache reads and writes included).
- **Data:** pages read the library through `GET /api/library/{kind}`, whose rows include a `summary` (an engine's description, a pack's engine and section, a preset's rules and CER mode, the versions a game pins). Pairing sends exact versions, so the game pins what the instructor saw.
- **Generate** reads `GET /api/instructor/status` and disables generation, with the reason, when the pipeline can't call Claude. Concept preview is `POST /api/instructor/preview-concepts`, which returns a preview job; while it's `working`, the page polls `GET /api/instructor/preview-concepts/{id}` every 2 seconds with `finishJob` (`instructor/common.tsx`; a token stops the polling when the section changes, a newer preview starts, or the page closes), and a `failed` job shows its message and issues. Under **A new kind of game**, **💡 Suggest a game** researches the part-1 section with `useResearch` (`GameResearch.tsx`, the same hook as the ranking box) and shows the briefs with `GameResearch` (`editLabel` "Use this design"); the results clear when the section changes. **Use this design** (and **Edit it in the form first** in the ranking box) calls `editDesign`, which fills Name and Gameplay and attaches the brief (`{name, brief, section}`); `submit` sends it as `engine.new.brief`, and the form shows it with **Remove** and a note when it was researched for another section. Duplicating a run restores its brief. Starting a run posts a generation request and navigates to its page. The game id follows the title until the instructor edits it.
- **Run page polling:** `RunPage` fetches `GET /api/instructor/runs/{id}` every 2 seconds while the run is `queued` or `running`, and stops when it ends or the page unmounts. Planned stages (with `engine` only for `{new: ...}` requests) are shown with the report's stages filled in as they finish. Token usage is summed over every stage, including failed ones. A reused concept map reports `reused: true` with no attempts or usage, so it adds no cost. Once the run succeeds, the page loads the game data version from `report.outputs.game` with its parts.
- **Approve all** approves the drafts among the engine, pack, settings, and game in that order, since a game can't be approved before its parts.
- **Settings:** the rule-name box suggests every engine's `RULES` keys with their defaults (`GET /api/library/engine-rules`). Whole numbers are sent as numbers, anything else (such as `1/4`) as a string. The library checks rules against the engine when the preset is paired, not when it is saved.

## Instructor dashboard

`/instructor/dashboard` shows how the class does, chapter by chapter: which topics to reteach, what students get wrong on them, and whether practice is helping. It is anonymous and class-level, since no game records who played. Everything comes from the event log (`server/db.py`); nothing new is stored.

### Answers and topics (`core/analytics/attempts.py`)

`load(conn, pack_info)` reads every game and its events, and attaches each `system/asked` event to the answer it names.

- **Game data:** a game's `system/game_data` event names its game data, engine, and pack version.
- **Previews:** a game is a *preview* when that game data was not approved, or when it started at a chosen level (`start_level`).
- **Unlinked games:** games without a `game_data` event (older ones), or whose pack is gone from the library, are counted as unlinked and left out.
- **Graded answers:** a student event with a boolean `correct`. Each becomes an `Attempt`: its section, its topic, right or not, whether all three CER parts were written, which answer on that topic it was within the game (`n_in_game`), its position in the game, the pack id it was about (`item`), and the answer given (`answer`).
- **Chapters:** the section comes from the pack's `section`, and its chapter and title from `content/bio2e-index.json`.

Events don't name their topic, so `TopicIndex` finds it in the pack the game played. It assumes no engine's field names. The first rule that matches wins:

1. The event's own `concept`.
2. A value that is the `id` of a pack object carrying a `concept`, or a `fact`/`facts` (the concept map gives each fact's concept). Examples are habitats, questions, track spaces, and challenges.
3. An integer `level`, read as `levels[level - 1]`.
4. A value inside an object that a topic-bearing object refers to, such as a hex in a region that a level names. When several topics refer to it, the level the game is on decides.
5. The topic of the level the game is on. That level comes from `start_level`, the last `level_up` (`next`, or Heart Courier's `level`), or the last event that named a `level`.

The dashboard reports how many answers it could tie to a topic. New engines can log `concept` with each answer to be exact.

### The summary (`core/analytics/dashboard.py`, `server/dashboard.py`)

| Endpoint | Returns |
|---|---|
| `GET /api/instructor/dashboard/chapters?include_previews=` | Chapters with graded answers: games, answers, accuracy, sections. |
| `GET /api/instructor/dashboard?chapter=12&include_previews=` | One chapter: `overview`, `topics`, `sections`, `mastery_rule`. |

Both leave previews out unless `include_previews` is true, and report how many they hid (`previews_hidden`). Each response carries `latest` (the newest event's rowid), so the page, which polls every 5 seconds while the tab is visible, re-renders only when something new was logged. The router reads through its own read-only connection.

A *session* is one game a student started; with no student identity, it stands in for a student.

- **Overview:** sessions, accuracy, answers, and the share of answers tied to a topic.
- **Topics** are grouped by (section, concept). Each carries three measures chosen from the learning analytics literature:
  - **Mastery:** the share of sessions whose last answers on the topic (the last `MASTERY_LAST` = 3, or all of them if it answered fewer) were all right, the "success on the last N attempts" rule mastery-learning systems use. The games keep asking after a topic is learned, so a session's latest answers say where it ended up.
  - **Most common wrong answers:** the top 3 (question, answer) pairs among the wrong answers, each with the right answer when known (`expected`). `given_answer` reads the answer from the first of `ANSWER_KEYS` the event has (`choice`, `answer`, `guess`, ...), flattened to short text. The question is the prompt the student saw (see below). Answers logged before prompts were recorded name what their question tests instead (`"asked": false`): the pack item, labelled by its `name` or `title`, its fact's statement, or the id itself.
  - **Tries to first right answer** (`tries`), for calculated topics (concepts with an `adapter`, `"calculated": true`): the median number of answers sessions took to get the topic right the first time, over those that did, and how many never did. The page shows it instead of the wrong answers, because computed answers (ratios, chances) differ with every problem and rarely repeat.
  - **Learning curve:** the share right on the 1st, 2nd, 3rd, 4th, and 5th-or-later answer on the topic within a session. DataShop plots the error rate, which falls as students learn; the dashboard shows the same curve as accuracy, so rising means learning and it matches the Accuracy number.
- **Status:** from mastery: `reteach` (under 40%), `developing` (under 70%), `mastered`, or `not_enough` (fewer than 3 sessions answered it). These thresholds are the dashboard's own choices, not values from the literature; `mastery_rule` reports them so the page can explain them.
- **Order:** topics are sorted by status (reteach first), then by mastery, then by accuracy. Each also carries its name, topic color (`core/topic_colors.py`), learning objectives, and primary passage from the pack's extract.
- **Sections:** each section's number and title, for grouping the topics when a chapter has several.

**Sources for the three measures** (the learning analytics literature they come from):

- **Mastery per topic:** Aleven, Xhakaj, Holstein & McLaren (2016), "Developing a Teacher Dashboard For Use with Intelligent Tutoring Systems", IWTA 2016, [CEUR Vol. 1738](https://ceur-ws.org/Vol-1738/IWTA_2016_paper4.pdf). Their Luna dashboard opens with "How many students have mastered the skills?". The rule that decides mastery here (the last 3 answers right) is the dashboard's own, as are the status thresholds.
- **Most common wrong answers:** Gurung, Baral, Vanacore, McReynolds, Kreisberg, Botelho, Shaw & Heffernan (2023), "Identification, Exploration, and Remediation: Can Teachers Predict Common Wrong Answers?", LAK23 (13th International Learning Analytics and Knowledge Conference), pp. 399–410, [PAR](https://par.nsf.gov/servlets/purl/10443561).
- **Learning curve per topic:** Martin, Mitrovic, Koedinger & Mathan (2011), "Evaluating and improving adaptive educational systems with learning curves", *User Modeling and User-Adapted Interaction* 21(3), 249–283, [PDF](https://ir.canterbury.ac.nz/server/api/core/bitstreams/e95039d3-ab5f-4ceb-979b-5e3306736f18/content).

### What was asked (`core/analytics/asked.py`)

The wrong-answer list needs the question the student saw and the right answer. An engine logs both in its answer event, as `prompt` and `expected`: Cycle Sprint and Punnett Duel do, and the engine generator's instructions (`skills/engine-generator/prompt.md`) ask every new engine to. Engines already in the library don't, and their versions never change, so the server records them (`POST /api/games/{id}/actions`) for any engine that lists `student_moves`:

1. Before the action, `before_answer` plays it on a copy (`try_move`: `SandboxGame.try_action` in the engine's process, or a deep copy) to see whether it is a graded answer.
2. The prompt comes from the view the student was looking at: the `prompt` of the object whose `id` the answer names, or for a fill-in-the-blank its sentence with the blank (`before` ___ `after`). When no object is named, the view's prompt is used only if it has exactly one, so a prompt is never guessed.
3. For a wrong answer, it plays up to 12 other legal moves of the same type (about the same question) on copies and takes the answer of the first one the game marks right. The game decides, as it does for the student; no LLM is involved.
4. After the action, the server logs `system/asked` `{answer: <seq>, prompt, expected}`, and `load` attaches it to that answer.

This costs one extra copy of the game per action, plus a few more after a wrong answer. Typed answers (no list of choices to try) get a prompt but no right answer.

### The demo class (`server/demo_class.py`, `server/demo.py`)

`demo-class [--plays 60] [--weeks 4] [--seed 1] [--games id,...] [--reset]` plays simulated games into `data/demo.sqlite` (for example `--games heart-courier,helixle`). It refuses the real database.

- **What it plays:** every approved game data by default (the latest approved version), for real, through the server's API (`TestClient`), so they are logged as a student's games are.
- **Telling right from wrong:** before each move the simulated student tries the legal moves (`student_moves()`) on a copy of the game, with `SandboxGame.try_action`, the worker's `try_action`, which deep-copies the game in the engine's process. Every engine runs in the sandbox, so this works for any game.
- **How often it's right:** with probability `sigmoid(ability + topic ease + practice + 0.2 x week)`. Practice grows toward 1.8 over a game's answers on that topic.
- **Afterwards:** the game's times are moved back to its simulated day.
- **Skipped games:** a game whose move list never includes a right answer (students type those answers, and the list only offers examples) is skipped and its games are removed, because the class could only be wrong at it.

`python -m server.demo [--port 8001]` runs the server on `data/demo.sqlite` with the real library (the `server-demo` launch config). For a live demo, play an approved game in one tab and keep the dashboard open in another.

## Engines

`core/game_interface.py` defines the contract:

- **`GameProtocol`**: `id`, `seed`, `round`, `over`, `events`, `rules`, `opponent`, and the methods `act`, `view`, `log_event`, `log_explanation`, `opponent_moves`, `apply_opponent_move`, `trade_moves`, `choose_trade`, `learner_profile`. Illegal actions raise `ValueError`.
- **`OpponentProtocol`**: `mode`, `describe()`, `play(game, owed)`. An opponent shows the explanation the student is owed (if any) through `game.log_explanation`, then makes exactly one move.
- **`PackProtocol`**: `data`, `passages`, `section`.
- **`EngineSpec`**: how the server loads an engine's packs, creates games, checks settings, and builds opponents.
- **`missing_members(obj, Protocol)`**: what an object lacks, for conformance checks.

`games/registry.py` builds the `EngineSpec` for any library engine version (`engine_for`, which calls `generated_spec`; see Generated engines). There is no list of built-in engines: an engine version without an `engine.py` can't be played (`EngineUnavailable`, a 400). The server builds packs, games, and opponents only through the game data's `EngineSpec`.

## The rival

Every game plays a scripted rival; there is no AI rival, and no Claude call happens during play.

- **Its moves come from the engine.** `opponent_moves()` lists the rival's legal moves, each `{"id": ..., <score_field>: n}` plus `{"id": "pass"}`, and `apply_opponent_move(move_id, source)` plays one. How the rival plays (how fast it races, which hex it takes, when it catches up after a wrong answer) is the engine's own code in `engine.py`.
- **`games/scripted.py` `GenericScriptedOpponent`** chooses among those moves through the interface alone: it shows the explanation the student is owed (the request's template), then plays the legal move with the highest score in the manifest's `score_field`, or passes when no move scores above 0. It runs inside the engine's sandbox worker (`core/sandbox/worker.py`), and it is what the simulated games in the gates play against.
- **`POST /api/games`** accepts only `opponent: "scripted"`, and `SandboxGame` refuses any other opponent. The view's `opponent` is `{"mode": "scripted", "label": "Scripted rival"}`.
- **Events:** the rival's moves and explanations are `opponent` events with `source: "scripted"`; each explanation is followed by a `grounding` system event with the check's result. `learner_profile()` (`BaseGame`) summarizes the student's actions and scores so far.

## Pipeline

`core/pipeline` turns a generation request into library drafts.

| Stage | Module | What happens |
|---|---|---|
| 1. Extract | `extract.py` | Reuses `content/extracted/bio2e-<section>.json` when its commit matches the request, so §12.2 needs no network. Otherwise fetches the section from the OpenStax bundle repository with `extract_section()`. |
| 2. Concept map | `concept_map.py` | Claude reads every passage, the calculators (`core/calculators` `describe()`, generated adapters included), and three worked examples: §10.2 (facts only), §12.2 (facts plus the genetics calculator), and an excerpt of §12.3 with `needs_adapter` concepts. The prompt makes the textbook the ground truth: thorough facts quoted word for word, field values taken from the quote, `ordering` vs. `sequence`, no misconceptions, and calculators only for content they compute. The fields that come from the extract (section, source, license, learning objectives) are filled in by code. A map is accepted only if `validate_concepts` finds no errors. |
| 3. Adapters (only when a concept is `needs_adapter`) | `adapter_writer.py` | For each adapter the map needs: an approved one that passes the gate is reused at no cost; otherwise Claude writes it (task `adapter-<name>`, instructions in `skills/adapter-writer/prompt.md`) and the gate is its check, with up to 2 retries. It is saved to `packs/adapters/bio2e/`, unapproved, even in a rehearsal (later stages need it), and its concepts switch to `adapter: <name>` with the writer's problem templates. A concept without textbook checks, or whose adapter is rejected, stays facts-only and the run goes on. Every later stage uses the switched map. The whole run runs inside `allow_unapproved()`. |
| 4. Design (new engines only) | `design.py` | the concept-game-mapper designs the game; see Game designs. The design becomes the engine brief (`with_design` keeps a researched brief's name, `screen` design, inspirations, and sources). |
| 4a. Screen design (new engines whose brief has no `screen`) | `screen_builder.py` | When the instructor described the game themself, nothing researched its screen, so `build_screen` (task `screen-design`, instructions in `skills/screen-builder/prompt.md`) writes `layout`, `board`, `pieces`, `interaction`, `focus`, and `encoding` (`game_research.SCREEN_FIELDS`) from the gameplay, notes, brief, and the selected concepts' names and fact kinds (never the facts). `screen_problems` sends back a textbook quote or answer (the instructions' answer check), an out-of-scope term, a hex color, or a file name. It is saved as `screen.json` in the run folder, recorded in the stage's `detail.screen`, and added to the brief, which `brief_lines` passes to the engine generator. A researched brief skips the stage. |
| 5. Engine (new engines only) | `engine_gen.py` | See Generated engines. |
| 6. Pack | `builders/generated.py` | For a new engine, the engine's validated example pack is the run's pack, and this stage only records that. For an existing engine, the one pack builder (`build_generated_pack`, instructions in `skills/pack-builder/generated.md`) reads the engine's latest library version (manifest, `engine.py`, pack schema, example pack) and writes a pack for the section; the envelope is filled in by code. It must use only the selected concepts' facts and pass the engine's gates on the new pack, with 2 simulated games. |
| 7. Save | `runner.py` | The pack and its paired game data are saved to the library as drafts. |

### Claude calls (`llm.py`)

`StructuredLLM.generate(system, prompt, schema, check)` returns one JSON document that passes `check`.

- **Requests:** `claude-opus-5-5` at effort `high`, streamed, with server-side refusal fallbacks. The system prompt is cached, so retries reuse it.
- **Structured output:** used only when `api_schema(schema)` can express the schema in the subset the API accepts: a `$ref` must stand alone, and free-form values (`{}`), free-form objects, and maps are not allowed. The concept map schema doesn't qualify (it holds free-form adapter outputs in textbook checks and signatures), so the concept mapper asks Claude for JSON in text, as does any call whose schema doesn't qualify. Correctness never depends on this: every document is checked against the full schema and core/validation.
- **Retries:** every problem from `check` goes back to Claude, up to 2 retries. Output cut off at the token limit is retried. A refusal stops immediately with `GenerationError`.
- **Server tools:** `generate(..., tools=[...], structured=False, on_response=...)` offers server tools such as web search. A response that stops with `pause_turn` is sent back as is (up to 5 times per attempt) so the server resumes it, and retries keep the whole turn. `structured=False` asks for JSON in the text, since search results come back with citations. `on_response` sees each raw response before `check`. Usage includes `web_search_requests`.
- **Task names:** every caller passes `task=` (`concepts`, `adapter-<name>`, `design`, `scout`, `design-scouted`, `screen-design`, `pack`, `engine`, `fit`, `research`, `instructions`). The API ignores it; the Claude Code handoff names its files by it.

### Claude Code instead of the API (`handoff.py`, `server/pipeline_cli.py`)

**Agent instructions live in skills.** Each agent's system prompt is a file in its skill folder (`skills/concept-mapper/prompt.md`, `skills/pack-builder/generated.md`, …), loaded by `core/pipeline/prompts.py` `skill_prompt()`, which fills in `{name}` placeholders (the instructions writer's limits, the researcher's fact kinds and calculators) and leaves other braces alone. Edit an agent's rules there; the API and Claude Code both use them. `tests/pipeline/test_prompts.py` checks that every agent skill links its instructions and that `.claude/skills/` registers every skill.

Without an API key, the same pipeline runs inside Claude Code: the orchestrator skills `game-pipeline` and `game-research` hand each task to its agent skill in a subagent. `HandoffLLM` has `StructuredLLM.generate`'s signature but works in a job folder, `data/skill-jobs/<job>/`:

- **No response yet:** it writes `<task>.task.md` (the system prompt and the prompt) and `<task>.schema.json`, and raises `AwaitingDocument`.
- **A response:** it loads `<task>.response.json`, inlines any `{"$file": name}` values from the job folder (for long source files), and runs the caller's own `check`, so every check and every field code fills in is the same as on the API. A failing response is moved to `<task>.response-<n>.json`, its problems go to `<task>.feedback.md` and `<task>.attempts.json`, and `DocumentRejected` is raised; after `max_retries + 1` failures, `GenerationError`.
- **Research:** Claude Code logs every URL its searches returned in `research.searched.json`, and `HandoffLLM` passes them to `on_response` as search result blocks. The "sources come from your searches" check then trusts that log rather than the API's own blocks.
- **Usage** is empty: the run page shows the attempts but no cost.

`Runner.rehearse(request, folder, stop_after=None)` runs a request's stages (the same `_stages` as `execute`) with no run record and nothing saved, and returns the report and the error that stopped it. With `stop_after`, it stops once that stage passes (`report["stopped_after"]`). `run-pipeline` (`server/pipeline_cli.py`) drives it: `new`/`edit` write the request, `step` rehearses and prints the next document to write (`WAITING`, exit 2), its problems (`REJECTED`, exit 1) or `READY` (exit 0) (`--stop-after STAGE` prints `STOPPED after STAGE` instead, and a later `step` resumes, checking every earlier document again), and `save` runs `Runner.submit` with the documents replayed, on the server's own database and library (`GAME_AGENT_DB`, `GAME_AGENT_LIBRARY`). The run, its drafts and `run_outputs` then show on the instructor pages like any other. `rank`, `research` and `instructions` do the same for the engine fit judge, the game researcher and the instructions writer. `adapters JOB` lists the generated adapters the job's concept map uses or needs, with their approval and how to give it. `design JOB` prints the job's game design (mechanic, scores, shortcuts, levels) for the design checkpoint. `reset JOB TASK` starts a task over (its attempts too) along with every task after it, for sending a problem back to the agent that owns it (`adapters` resets every `adapter-*` task; `design` resets `design`, `scout` and `design-scouted`). It counts round trips in `resets.json` and refuses a third for the same task without `--force`. `screen JOB [--serve]` is the screen review for a new engine: the rehearsal keeps the engine that passed in `rehearsal/engine/` (with its built screen), and `core/sandbox/screen_review.py` plays one example game of it in the sandbox (a seeded student who prefers real moves to passing), writes `data/skill-jobs/<job>/screen/` (the built screen, every view in `review.js`, and a page that hosts the screen in the play page's sandboxed frame, 780 tall and the page's full width by default, and steps through the views; `?step=`, `?width=` (a fixed width such as the play page's 1100), and `?sandbox=off` for browsers that block sandboxed frames) and serves it on `127.0.0.1:8765`. Actions the screen sends are logged and checked against the snapshot's legal moves, not played; the log is in the snapshot details, a side panel that starts closed, and a notice in the header opens it when an action is checked. `revise JOB TASK --notes ...` sends a task that passed back to its agent with a reviewer's changes (`HandoffLLM.request_revision`: `<task>.revision.md`, and `revising` in `<task>.passed.json`): the task waits until the response changes, the changed response is checked as the agent's next attempt (not a person's edit), and the revision ends when it passes. It counts rounds in `revisions.json` and refuses a fourth without `--force`, and never revises a person's edit.

**A person's edits survive.** When a response passes, `HandoffLLM` records its hash (of the document with every `{"$file"}` inlined) in `<task>.passed.json`. A response that changes after that was edited by a person: it is checked again and kept, marked `edited`, and `step` lists it, so the orchestrator never hands it back to its agent. If the edit fails its checks, `EditRejected` leaves the file as it is (not moved aside, no attempt counted), and `step` prints `EDITED` with the problems and exits 4: they are for the person, not the agent. `reset` refuses to discard an edited response without `--discard-edits`.

### Runs

A generation request (`core/schema/generation-request.schema.json`):

```json
{
  "schema_version": "0.1",
  "section": "12.2",
  "concepts": ["monohybrid-cross", "incomplete-dominance", "codominance"],
  "engine": {"existing": "hex-settlers"},
  "settings": {"id": "default"},
  "game_id": "snapdragon-island",
  "title": "Snapdragon Island",
  "theme": {"species_name": "reefling", "species_description": "A fictional reef fish."}
}
```

`engine.existing` names any engine in the library (here the shipped Hex Settlers; the other shipped engines are `heart-courier` and `helixle`, and a hand-written engine such as `punnett-duel` can be used once it is saved there as in [add-an-engine.md](add-an-engine.md)). `engine` can also be `{"new": {"name", "description"}}` to generate a new engine (see Generated engines).

`Runner` records each run in the `runs` table and a folder `data/runs/<run_id>/` with `request.json`, `extract.json`, `concepts.json`, `pack.json`, and `report.json`. The report lists each stage with its status, issues, warnings, attempts, and token usage, plus the saved outputs. Statuses are `queued`, `running`, `succeeded`, and `failed`. Concept maps are cached per (section, commit) and generated one at a time. Each run records the process executing it (`owner`). When a runner starts, it marks failed only the runs whose owner process is no longer running, so a server and a script can share the database.

### Runs for every library version (`core/runs.py`)

`RunStore` owns the `runs` table (with a `kind` column, added as `generate` to older databases) and `run_outputs`, which indexes each run's `report.outputs` (`engine`, `pack`, `settings`, `game`) by library kind, id, and version, so `run_for(kind, id, version)` finds the run that made a version (the first one recorded). The kinds: `generate` (the pipeline), `pair` and `settings` (recorded by `POST /api/library/games` and `/settings` as `succeeded` runs with `request` = `{title, game_id, engine, pack, settings}` or `{title, ...preset}`), `edit` (recorded by the pack editor's `POST /api/library/packs/{id}/v/{n}/edit`, `request` = `{title, note, pack, game_id?}` naming the version it was edited from), `import`, and `built-in`. `adopt(library, built_in)` gives every version without a run one: each orphan game version takes its orphan pinned parts in one run, and the rest get a run each; a group that is all built-in (`games.builtins.is_built_in`: the seeded, approved `default` settings, and the versions `seed_shipped` wrote or found for the shipped games) is `built-in`, anything else `import` (`request` = `{title, note}`). The server adopts at startup and whenever the library API lists or reads entries, so versions a script saves get an `import` run without a restart. Every entry the library API returns carries `run`. The server makes one `RunStore` and shares it with the `Runner` (`Runner(..., runs=store)`) and both routers; runs are readable without Claude.

**Engine and pack panels (`core/overview.py`, `instructor/DraftPanels.tsx`).** In the Drafts table, the Engine and Pack names (and an **Open ▸** toggle) open a panel in a full-width row under them, one at a time. Each panel fetches its `/overview` endpoint the first time it opens and keeps the result for the page (versions never change). Neither needs Claude or runs engine code:

- `engine_rules(manifest, dir)`: the `RULES = {...}` literal in `engine.py`, read with `ast.literal_eval` without running the engine. The engine panel passes the game's settings, so its numbers match the preview.
- `engine_origin(manifest, version, run_of, parent_of)`: the generated run behind the version, or behind the version it was made from (Add instructions saves a next version), gives the instructor's `engine.new` description and the request's `notes`, plus the brief when there is one. The brief's `design` holds the researched name and gameplay (the Generate page keeps it when the instructor edits the design first), so the panel can show both texts. Without a generated run, a manifest `brief` still means research; otherwise the engine is hand-written.
- `pack_overview(pack, concepts, extract, selected)` finds references by id: any string in an item that is a fact, concept, or passage id of the version's concept map or extract (item `id`s are skipped), or a misconception id of an older (v0.2) map. A fact adds its concept and passage; a misconception adds its concept and passages. Items are the top-level list entries (named by `id`, else `name`, else position) and top-level objects (named by key); envelope fields are skipped. `selected` is the generated run's `concepts`, else the concepts the pack uses. The cited passages are those the items reach plus the passages of the concepts the pack applies, in extract order, each with `cited_by: {concepts, items}`. `counts` gives items, concepts used and total, and passages cited, cited by items, and total. The endpoint adds `engine_content`, the pack's engine's content manifest, which the panel uses to show matching fact kinds in blue.

**The pack editor (`instructor/PackEditor.tsx`).** The Pack panel draws the pack as a node-link tree (`buildTree`) from its JSON and the engine's pack schema, with nothing written for one engine: the pack is the root, a list of objects is a list node whose items are nodes (labelled by `title`, `name`, or `id`), and a nested object is a node; an object with exactly one list of objects (a level and its `questions`) has that list's items as its children directly. The tree starts collapsed to the root; a node's toggle shows its number of children. A node with a `concept` (and everything under it) takes the concept's topic color (`--topic-<color>` in `styles.css`). Selecting a node opens its other fields in a side panel, with inputs from the schema (`enum` a choice, an array of enums toggles, integers a number with the schema's bounds, booleans a switch, a list of strings chips, anything else its JSON). Some fields get pickers by name or schema description: `fact` (or "fact id") a list of the concept map's facts grouped by concept, `wrong` (or "fact ids") a list of fact chips, `concept` the concept ids, `field` the fields of the node's fact, a string named after a top-level list (`route` for `routes`) that list's ids, and a list of strings matching the ids of the node's own children (a level's `need`) toggles for them. The panel shows the node's fact (or the fact chip last clicked) with its quote, the answer highlighted. Every edit replaces the draft JSON (with an undo history of 50); the JSON tab edits the same draft. The editor posts the draft to `/check` 500 ms after the last edit and places each problem on its node: a check names a place as a path by index or by id (`levels[1].questions[0].fact`, or `validate_pack: levels[receive-or-pump].ra-receive`, where a bare id after a dot is an item in one of the lists under it). Save posts to `/edit` with the run page's game, then opens the new run.

On the run page, generated runs show their stages; the others show a one-line summary of what saved them. When `report.outputs` has a `game`, the page lists the game and its pinned parts (wherever they came from, with a link to another run when they did) and **Approve all** approves every draft among them in order; otherwise it lists the outputs. `LibraryPage` links each name to `/instructor/runs/<run>` and each version number in **Versions** to its own run, and `PairPage` links a new game to its run.

### Instructor endpoints (`server/instructor.py`)

| Endpoint | Purpose |
|---|---|
| `GET /api/instructor/status` | Whether the pipeline can call Claude, why not, and the model. |
| `POST /api/instructor/preview-concepts` `{section, ref?}` | Starts mapping the section in a background thread and returns the preview job `{id, section, ref, status, started, finished, preview, error}`. It waits up to `PREVIEW_WAIT` (1 s) first, so a section the runner has already mapped comes back `done` at once; a preview of a section already being mapped joins that job, so a section is never mapped twice at the same time. A malformed section is a 400 straight away. Mapping a new section takes minutes, and no request stays open that long. |
| `GET /api/instructor/preview-concepts/{id}` | One preview job: `working`; `done`, with `preview`, the concept map summarized (each concept's fact count and calculator: `adapter`, its `calculator` label, `computed`; counts `concepts`, `computed`, `facts`, `teachable`; warnings); or `failed`, with `error: {message, issues}` (an extract error, or the concept map's last validation issues). Jobs live in memory with the runner's concept map cache (the last 50 are kept), so after a restart the id is a 404. |
| `POST /api/instructor/runs` | Start a run in the background. Invalid requests return 422 with issues. |
| `GET /api/instructor/runs` `?kind=`, `GET /api/instructor/runs/{id}` | Every run (one kind: `generate`, `pair`, `settings`, `edit`, `import`, `built-in`; another is a 400), or one. No Claude needed. `POST /runs/{id}/duplicate` works only for generated runs (400 otherwise). |
| `POST /api/instructor/runs/{id}/duplicate` | The run's request with a free game ID and title, ready to edit and resubmit. |
| `POST /api/instructor/suggest-engines` `{query, claude?}` | Engines ranked by fit for a section, chapter, unit, or topic (see Engine suggestions). Claude judges fit by default when the server has credentials; `claude: false` skips it, `claude: true` requires it. |
| `POST /api/instructor/research-game` `{query}` | Starts researching 2–3 engine briefs for a new kind of game with web search (see Engine suggestions) in a background thread, and returns the research job `{id, query, label, status, started, finished, research, error}` after waiting up to `RESEARCH_WAIT` (1 s). Research for the same sections already running is joined. A query that names nothing is a 400, and so is a scope with no content at all, straight away. Sections the runner has mapped (a preview or a run) are judged by their concept maps. |
| `GET /api/instructor/research-game/{id}` | One research job: `working`; `done`, with `research` (`{scope, proposals, usage, attempts, searches}`); or `failed`, with `error: {message, issues}`. In memory like preview jobs, so a 404 after a restart. |
| `POST /api/instructor/engines/{id}/v/{n}/instructions` | Starts Claude writing `how_to_play`, `tips`, `move_names`, `gameplay_loop`, and `win_condition` for an engine version that has none, or whose instructions are the older long kind (see Instructions on how to play) and returns the job `{id, engine_id, version, name, status, engine, error}`. 400 for an engine version that already has instructions, or one with no pack to check against. |
| `GET /api/instructor/instructions/{id}` | One instructions job: `working`; `done`, with `engine` (the new draft version's entry, its `how_to_play`, `usage`, and `attempts`); or `failed`. |

Without Claude credentials, every instructor endpoint except `status` and `suggest-engines` returns 503 with the reason (`suggest-engines` then returns the pre-score alone, unless `claude: true`).

## Engine suggestions

The Generate page can rank the existing engines for any part of the book, so an instructor can see which kind of game suits it before starting a run. Nothing here assumes genetics: a section's content is the textbook facts it states, plus calculators only where a plugin computes something.

### The book index (`core/pipeline/book_index.py`)

`content/bio2e-index.json` lists all 208 sections of Biology 2e at the extract's pinned commit: number, module id, title, chapter, unit, learning objectives, glossary terms, and `signals`, how many times the section's text names what each calculator operation computes (each operation's `signal` from `core/calculators`). It reads raw CNXML text instead of running the extractor, which only accepts the block types the pipeline's sections use. Rebuild it after changing the signals or the pinned commit:

```bash
.venv/Scripts/python -m core.pipeline.book_index --ref 89c14e6d065606fdbe1e696ce2e8d9612a080147
```

It takes about 10 seconds (one fetch per module). Signals are a keyword count, not a concept map: 11 sections name a computable pattern, led by §12.2 (all 8) and §12.3.

### Content manifests (`core/pipeline/engine_content.py`)

An engine's manifest has a `content` key saying what its packs are made of: `{"fact_kinds": [...], "min_facts": n, "calculators": [...]}`. Hex Settlers declares every genetics operation; Cycle Sprint declares `classification`, `definition`, and `ordering` facts with `min_facts: 6`; Punnett Duel declares the cross operations. Engine generation derives it from the example pack (`pack_content`: the fact kinds the pack uses, half its distinct facts as `min_facts`, and the calculators of its concepts when the engine imports one). An engine without `content` (older generated engines) is judged by what its packs have used; ranking always adds what the packs used to the declared content.

A section's content is `{kinds: {kind: count}, calculators: {op: weight}, source}`:

- **`mapped_section(concepts)`:** exact, from a concept map in the library (`source: "concept map"`).
- **`estimate_section(entry)`:** from the book index (`source: "text"`). Each glossary term counts as one definition. `KIND_CUES` are words in the title and learning objectives that suggest the other kinds ("stages", "phases" → ordering and sequence; "compare", "distinguish" → comparison; "explain how", "mechanism" → cause and effect; and so on), each worth a few facts. Calculators come from the signals (`section_weight`: one mention ≈ 0.29, about ten or more = 1). The estimate only ranks engines; a pack is always built from the real concept map.

`playable(engine_content, section_content)` is how much of a pack the section can supply, 0 to 1: the share of the section's calculator weight the engine computes, or the engine's fact kinds the section states divided by `min_facts` (capped at 1), whichever is higher.

### Ranking (`core/pipeline/engine_fit.py`)

- **`resolve_scope(query, index)`:** `12.2` (or `§12.2`) is a section, `12` or `chapter 12` a chapter, `unit 3` a unit. Other text matches unit titles, then chapter titles (when exactly one matches), then section titles and glossary terms. Unknown queries raise `ScopeError` (the API answers 400).
- **Content (`fill_needs`):** each section's content, mapped or estimated (see Content manifests). The scope also sums the calculator weights (`patterns` in the result) and the fact counts by kind (`kinds`). Each section in the result lists its `kinds`, `facts`, `patterns`, learning objectives, and `source`.
- **Engine profiles:** every engine's latest version, with its genre, its content (declared plus what its packs used), and the sections it has packs for.
- **Pre-score (0–100):** 70 × the average of `playable` over the scope's sections, plus 15 × the topic overlap (the share of the scope's glossary terms, or the engine's if fewer, that also appear in the sections the engine was built for), plus 15 if it already has a pack for a section in the scope. An engine the scope can't supply at all scores 0. With `FIT_SCORE` (60) or more it `fits`; the result's `fits` says whether any does. Ties go to approved engines, then by name. Each engine also gets `content_fit`, `playable_sections` (those supplying at least half a pack), `covers` and `missing` (calculators), `kinds` (the scope's fact kinds it plays), `built_for`, and a one-line `reason`. A scope with no glossary terms, objectives, or concept map anywhere gets a `note`.
- **`claude_ranking(llm, scope, result)`**: the Claude fit judgment, on by default in the server. Claude gets the scope's sections (learning objectives, fact kinds and counts, whether the counts are exact, calculators) and every engine (genre, gameplay, content, sections built, pre-score), and returns `{ranking: [{engine_id, reason, fits}], new_game?: {name, description}}`. The check requires every known engine exactly once with a non-empty reason, and refuses `fits: true` for an engine with a pre-score of 0 (one retry with the problems). Each engine gets `claude_reason` and `claude_fits`, and the result's `fits` becomes Claude's judgment. Scores, content, and engines still come from the pre-score. `claude.usage` reports the tokens. The server skips Claude when the scope has a `note`.

### Research when nothing fits (`core/pipeline/game_research.py`)

`research_new_game(llm, scope, ranking)` is a research agent: one `StructuredLLM.generate` call with the server-side web search tool (`web_search_20260209`, at most 8 searches per attempt, one retry). The prompt gives the scope's sections (learning objectives, fact kinds and counts, calculators), every fact kind with its fields, the calculators the scope needs (or "use facts only"), the existing engines (so it proposes something different), and the framework's limits (turn-based, student against a rival, one section, 6–16 rounds, a screen drawn with shapes, color, and text at about 900 × 760, organisms drawn only when the content is about organisms and always fictional, every answer from textbook facts or a calculator, the rival quotes the textbook). It returns 1–3 engine briefs, best first:

| Field | What it is |
|---|---|
| `genre`, `name`, `description` | The genre, a title, and the gameplay (each turn, the rival, scoring, the end; 200–1800 characters). |
| `content` | `{fact_kinds, calculators}`: what one pack is made of. |
| `answers` | How the engine derives each correct answer and the wrong choices from that content. |
| `objectives` | The learning objectives it teaches, word for word from the sections (stored in the book's exact wording). |
| `ui` | What the screen shows and what the student clicks, in short. |
| `screen` | The screen design, researched with the gameplay: `layout`, `board` (what the play area shows), `pieces` (what the game's things are drawn as, and how each shows its state), `interaction` (board clicks versus buttons), `focus` (what the current problem shows), and `encoding` (what colors and symbols mean), 20–400 characters each (`SCREEN_FIELDS`). The research cards show it under **Screen design**, and `brief_lines` passes each part to engine generation as a "Screen …" line. |
| `why`, `inspirations`, `sources` | Why it fits, what it borrows from, and the pages it relied on. |

The check refuses:

- content with no fact kinds and no calculators, a calculator that doesn't exist, or one the scope doesn't need;
- an objective none of the scope's sections states;
- a source URL that the agent's own searches didn't return (`searched_urls` collects URLs from search result blocks, dynamic filtering's code output, and text citations, never from the model's own text);
- two designs of the same genre, and anything outside the schema (e.g. a description under 200 characters).

Nothing is generated until the instructor approves a design. Approval is an ordinary run: `{"engine": {"new": {"name", "description", "brief"}}}` with the design's gameplay as the description and the rest of it as the `brief` (the generation request schema's `$defs/brief`), which engine generation builds to (see Generation).

### Client

`instructor/EngineSuggestions.tsx` sits in a collapsible box in the Generate page's "Kind of game" panel. Its query follows the section field until edited. Results show the scope, its fact kinds with counts (blue `tag facts`) and any calculators (green `tag computed`), and a card per engine: genre, fit bar, Claude's verdict (`claude-yes` / `claude-no` tags) and reason, its content manifest (fact kinds in blue when the scope states them, grey otherwise), and its playable sections. Buttons fill the form: **Use this engine**, a link for each section with content (a run covers one section), and **Describe a new kind of game instead** (pre-filled with Claude's `new_game` idea, if any). When no engine fits, a banner offers **Research a new kind of game** (and **Research a new kind of game anyway** when one does). The no-fit banner says whether Claude judged it or the scores did. `instructor/GameResearch.tsx` shows each brief as a card (a `dl.brief`: Made of, Answers, Teaches, Screen) with its sources and a section picker (defaulting to the section that states most of the design's objectives, then its fact kinds and calculators, then the most facts). **Ask Claude** is ticked by default. **Approve and generate** calls `GeneratePage`'s `approveDesign`, which starts the run with the form's settings, theme, title (or "<name>: <section title>"), and selected concepts when the form previewed that section, then opens the run page. **Edit it in the form first** fills the form instead, keeping the brief. Both research buttons use `useResearch`, which starts a research job and polls it with `finishJob`.

Preview and research jobs share `server/jobs.py`: a `JobBoard` runs each job's work in a daemon thread, keyed so a second start for the same key (a section and ref, or a scope's section numbers) joins the running job, waits briefly so quick work answers in one request, and keeps the last 50 finished jobs. Work raises `JobFailed(message, issues)` to fail with problems; any other exception fails the job with its message. `Runner.cached_concept_maps()` returns the maps previews and runs have made (by section, without waiting for one in progress), and `rank_engines(scope, library, extra)` uses them ahead of estimates, so ranking and research for a previewed section read its real fact kinds.

## Generated engines

The pipeline can write a new engine from an instructor's description of the gameplay. A generated engine is a folder (a library engine version):

| File | What it is |
|---|---|
| `manifest.json` | `engine_id`, `name`, `description`, `score_field`, `content` (its content manifest, derived from the example pack), `genre` and `brief` when built from an approved brief, and the names of the files below. Written by code. |
| `engine.py` | `class Game(BaseGame)` and `validate_pack(pack) -> list[str]`. Written by Claude. |
| `pack.schema.json` | The JSON Schema for the engine's part of a pack. Written by Claude. |
| `example-pack.json` | A pack for the requested section. Written by Claude, with the envelope filled in by code. |
| `ui/Game.tsx` | The engine's React component. Written by Claude. |
| `ui/dist/` | The built UI, when Node.js is available. |

Two complete engines are written the same way. They are the references Claude reads, the test fixtures for everything below, and the starting points for writing an engine by hand ([add-an-engine.md](add-an-engine.md)):

- **Cycle Sprint** (`games/examples/cycle_sprint/`, §10.2) takes every answer from textbook facts. Its board is a race along a path: one track of question spaces from Start to Finish, through the section's topics in order. A right answer moves the student's token onto the space ahead; a wrong one leaves it and gives the rival an extra step; the rival moves one space every `rival_pace` rounds. The first to Finish wins (`finished()` and `winner()`), or whoever is further along when the rounds run out. Each space names facts and asks one of four kinds of question: choose (the term a definition means, or a classification's category), fill in the blank in the fact's own quote (a word bank from the same field of other facts), match terms to meanings, or put an ordering's items in order. The engine reads every answer and wrong choice from `self.pack.facts`, never from the pack. Only the harder match and order spaces ask for claim-evidence-reasoning (`reasoning_asked(action)`). Each answer is explained with `fact_request`. It needs no calculator and no genetics.
- **Punnett Duel** (`games/examples/punnett_duel/`, §12.2) computes every answer with the genetics calculator. The student predicts a phenotype's probability, and from round `square_from` (4 by default) fills in the cross's Punnett square instead, as in Hex Settlers: the view gives each parent's gametes, the student says what each box's offspring looks like, and the square is right only if every box matches the calculator's.

### The engine contract

- **`core/engine_base.py` `BaseGame`** implements `GameProtocol` around an engine's own rules. It handles ids and seeds, rounds and game over, settings (`engine_rules` applies rule overrides, the CER length check, and concept focus), the event log, the grounding check on every explanation, and the student's view. The engine writes `RULES` (with `"rounds"`) and the hooks `setup`, `student_moves` (every legal action, each a complete action dict), `apply_student` (raise `ValueError` for anything illegal; return an `ExplanationRequest` when the action has an answer), `opponent_moves` (each with an `id` and a score field), `apply_opponent_move`, `end_round`, `scores`, and `view_state`. The view also carries `topics`, concept id to `{name, color}` (`core/topic_colors.py`): every concept of the section gets its own color of the screen kit's twelve-color palette, handed out in concept map order with hints from its name and summary (plants green, energy gold, DNA violet), so screens color topics the same way in every game (`topicColor` in the kit). Two more tier claim-evidence-reasoning by level: `reasoning_asked(action)` (whether a question asks for CER: `action` is the answer being applied, or `None` for the turn as a whole, the view's `cer.ask`, which the screen kit's `<Reasoning>` and `withReasoning` follow, and `reasoning_bonus` ignores CER on a question that doesn't ask) and `reasoning_prompt()` (`cer.prompt`, what the boxes ask when it isn't the question itself). A game design's levels say which: `reasoning` none, end or each. Two optional hooks let the engine's own rules end the game: `finished()` (true ends it before the rounds run out, checked after each round) and `winner()` (`"student"`, `"opponent"`, or `"tie"`; `None`, the default, means the higher score wins). The winner goes in the `game_over` event and the view's `winner`. `reasoning_bonus(action)` applies the CER check.
- **`core/engine_pack.py`** loads a pack folder into an `EnginePack` (`data`, `concepts`, `passages`, `section`, `scope`, `root`, `facts`, and `allowed_passages(...)`; `misconceptions` is filled only from an older v0.2 map), so engines never parse files. `generic_pack_issues` runs the checks every pack gets: the common envelope, the engine's schema, provenance (every `passage`, `passages`, and `citations` value is a real passage id; every `concept` exists, and in a pack from a v0.2 map every `misconception`), and section scope.
- **`core/grounding.py`** holds the grounding check. Any pack with `passages`, `scope`, `section`, and `facts` works with it. See Grounding with facts.
- Answers come from the pack's facts (`self.pack.facts`) or a calculator (`core.calculators`; genetics engines may import `core.genetics`).

### The sandbox (`core/sandbox`)

Each generated engine runs in its own Python process (`worker.py`, started with `-I -B`), with a minimal environment (no Anthropic credentials), a temporary working directory, and a time limit on every call (10 s by default; a call that runs too long stops the process). The worker speaks JSON lines: `probe`, `check_settings`, `validate_pack`, `new_game`, `call` (a game method), and `try_action` (an action played on a deep copy of the game, returning the events it would add; the demo class seeder uses it). A `ValueError` from the engine comes back as "illegal" (the server answers 400); anything else is a crash, reported with its traceback. `print()` in engine code goes to stderr, never into the protocol.

`SandboxGame` (`process.py`) implements `GameProtocol` over that protocol and keeps the server's copy of the event log, so the server treats every game the same way. Every game plays the generic scripted rival, which runs inside the worker (see The rival). Engine processes are stopped when the server exits.

The sandbox contains crashes, hangs, and stray output from generated code. It is not a security boundary against deliberately hostile code: the process runs as the same user. Instructors preview and approve every engine.

### Gates (`core/sandbox/gates.py`)

`run_gates(engine_dir, pack, concepts, extract)` returns the problems that keep an engine from being saved:

1. **Conformance:** `engine.py` loads, defines `Game` (a `BaseGame` subclass with its hooks and `RULES`) and `validate_pack`, and the game has every `GameProtocol` member.
2. **Example pack:** passes `generic_pack_issues` and the engine's own `validate_pack`.
3. **Simulated games:** 4 seeded games, a student picking random moves from `student_moves()` against the generic scripted rival. Each must reach game over within 200 actions, with no crash, no hang, and no refused legal move. An unknown action type must be refused. Every explanation must pass the grounding check, and there must be at least one. Each game's report also records the move types it offered (`move_types`) and its `rules`.
4. **Instructions:** `core.instructions.instruction_problems(manifest, rules, move_types, concepts, pack)` on the manifest's `how_to_play`, `tips`, and `move_names` (below).

### Instructions on how to play (`core/instructions.py`)

Students learn a game from short pop-ups, not a manual (demo feedback: the old 3 to 6 long steps went unread). Every engine's manifest carries:

- `how_to_play`: the startup tutorial, 2 or 3 `{title, body}` steps (titles up to 40 characters, bodies up to 140): the goal in one sentence, then the basic controls;
- `tips`: shown while playing, each once, up to 140 characters: one per student move type (keyed by the type, naming its button), and optionally one per moment in `MOMENTS` (`start`, `rival`, `wrong`, `end`; `wrong` needs the engine to log graded student actions with `correct` in the event data, as the references do);
- `move_names`: each student move type mapped to its button's name;
- `gameplay_loop`: for instructors, up to 600 characters on what happens each round;
- `win_condition`: for instructors, up to 300 characters on how the game ends and who wins.

The run page's engine panel shows the last two. The check:

- `shape_problems(manifest)`: the steps, tips (a tip for every move in `move_names`, and no tip for anything else), names, gameplay loop, and win condition exist and have the right shape. `outdated(manifest)` is true for instructions in the older long format: they still play, the library summary says so (`outdated_instructions`), and a new version needs the short one. `Library.approve` and `put_engine(..., "approved")` refuse an engine that fails it, except a shipped engine (`put_engine(..., check_instructions=False)`, which `seed_shipped` uses).
- Placeholders (in the steps, the tips, the gameplay loop, and the win condition): every `{key}` is a `RULES` key, and any number of 2 or more that equals a numeric `RULES` value must be its placeholder, so settings presets that change a rule change the text.
- Moves: every move type the simulated games offered has a name in `move_names`, and its tip names it.
- No answers: no instruction text repeats 6 consecutive words of a used fact's quote, contains a used fact's field value of 12 or more characters, or names two consecutive items of an ordering or a sequence in order. The section's `out_of_scope` terms don't appear.

`fill_text(text, rules)` fills one text; `fill(steps, rules, cer)` replaces the placeholders with a game's rules and adds a short **Explain your thinking** step when its claim-evidence-reasoning mode is optional or mandatory; `fill_tips(tips, rules)` fills the tips. The server adds them to every game view as `how_to_play` and `tips` (`GameData.how_to_play`, `GameData.tips`), and the engine panel shows both. Generation asks Claude for `how_to_play`, `tips`, `move_names`, `gameplay_loop`, and `win_condition` in the same document as the engine (both reference manifests show the style) and copies them into the manifest.

**Add instructions** (`core/pipeline/instructions_gen.py`): `write_instructions(llm, engine_dir, pack, concepts, extract)` asks Claude for the instruction fields only, from the engine's manifest, `engine.py`, and `ui/Game.tsx`, and checks a copy of the engine with them through every gate (2 seeds) on a pack the engine already has, sending problems back (up to 2 retries). `POST /api/instructor/engines/{id}/v/{n}/instructions` runs it as a job and saves the result, with the version's other files, as the engine's next draft version.

### Game designs (`core/pipeline/design.py`, `core/validation/design.py`)

Every new kind of game is designed before it is written, by two shared skills, concept-game-mapper and game-idea-scout, used unchanged: their `SKILL.md` and `references/` are the system prompts.

- **The concept-game-mapper** (task `design`) gets "the supplied chapter": the selected concepts (objectives, answer source, calculator and templates, facts), the passages they cite, the calculators they use, the constraints (introductory college biology, a web game, 15 to 20 minutes), the instructor's name and gameplay, and any researched brief they approved. It answers `selected` with a design, `needs_scout` with a handoff packet, or `no_match`.
- **A design** (`core/schema/game-design.schema.json`, v0.2: `platform` can only be `web`, and `concept_map` is only for design files) holds one objective and its transfer task, the mechanic (a card id from `skills/concept-game-mapper/references/game-pool.json`, its summary, and why it fits), alternatives, the five 0 to 2 fit scores, the shortcut audit, limits, and levels: id, title, concept, prerequisites, task, answer (`{adapter, asks}` from the concept's calculator, or `{facts}` of the concept), randomness, mastery evidence, retry feedback, transfer variant, and minutes. There is no misconception field.
- **`validate_design(design, concepts)`** checks the selection rule (structural fit and reasoning necessity 2, no 0, total at least 8), unique levels with earlier prerequisites, each level's concept and answer against the concept map (a `needs_adapter` concept is facts-only; asks must be in the concept's templates or the generated adapter's asks), the time (a warning), and scope. The stage also requires a pool card that isn't `rejected_for_concept` (or a scout card), only the request's selected concepts, and, with an approved researched brief, only the fact kinds and calculators it names. `validate-pack` checks a design file against its `concept_map`.
- **The scout fallback:** on `needs_scout`, the game-idea-scout (task `scout`, with web search) gets the packet and returns source-backed cards, each URL one its searches returned. The mapper is asked again (task `design-scouted`) with the cards, and must select or say `no_match`. Either `no_match` raises `NoMatch`, which fails the run at the design stage.
- **`design_to_brief(design, concepts)`** makes the engine brief: the card's `family` as the genre, its title as the inspiration and its checked sources, the fact kinds and calculators the levels use, the concepts' learning objectives word for word, the gameplay as the mechanic's summary, and the new brief fields `objective`, `transfer_task`, `levels`, `bypass_audit` and `limits`. A researched brief keeps its name, inspirations and sources. The run saves the design as `design.json` and records its id, card, levels, and any scouted cards.

### Generation (`core/pipeline/engine_gen.py`)

`generate_engine(llm, request, concepts, extract, engine_id, ui_builder)` asks Claude for one JSON document (`engine_py`, `pack_schema`, `example_pack`, `ui_game_tsx`, `score_field`, `how_to_play`, `move_names`, `gameplay_loop`, `win_condition`). Claude sees both reference engines, the calculators, and the contracts (`engine_base`, `engine_pack`, `facts`, `grounding`). The prompt makes the textbook the ground truth: answers come from the pack's facts, or from a calculator for concepts that have one. It says whether any selected concept has a calculator. The default selection is every teachable concept (facts or a calculator). With a brief (`engine.new.brief`: from the design, or from research), the prompt adds it (genre, content, how answers are derived, learning objectives, the screen, why, inspirations, and a design's objective, levels, transfer task, shortcuts and limits) and tells Claude to build to it: each level in order, with its answers from exactly the facts or calculator it names and the next level unlocked only by its mastery evidence on a fresh case. Every engine also grades a prediction before showing any sampled outcome. Each attempt is written to its own scratch engine folder and must pass, in order:

- **A static check:** imports `core.engine_base`; takes answers from the textbook, meaning it reads `pack.facts` or imports `fact_request`, or it imports `core.calculators` or `core.genetics`; uses no network or subprocess modules.
- **Selected concepts only:** the example pack uses only the request's concepts and only facts of those concepts (`selection_problems(pack, selected, concepts)`).
- **The brief's content:** with a brief that names fact kinds, the example pack uses no other kinds (`brief_problems`).
- **The gates.**
- **The UI build**, when a UI builder is given.

Every problem goes back to Claude, up to 2 retries. The engine's manifest gets its `content` from the passing example pack (`pack_content`). The validated example pack becomes the run's pack. Each later run for that engine (another section, another title) uses `builders/generated.py`. It reads the engine's own files and runs the same gates on the new pack, with 2 simulated games. It accepts any teachable concept and checks fact selection the same way.

Every pack also gets fact provenance (`generic_pack_issues`): each `fact` value, and each `facts` entry, must name a fact in the concept map.

### Engine UIs (`core/sandbox/ui_build.py`, `web/engine-host/`)

`ui/Game.tsx` default-exports `Game({ view, act, passage, busy, error })`. `web/engine-host` supplies the rest: `index.html`, `main.tsx` (mounts the component), `bridge.ts` (the `postMessage` protocol and types), the screen kit (`kit.tsx`, the app's look (`web/src/styles.css`) as components, and `kit.css`, the app's color tokens in light and dark mode, which `main.tsx` imports for every screen; `tests/sandbox/test_screen_kit.py` keeps the tokens equal to `web/src/styles.css`), `vite.config.mjs`, and a lenient `tsconfig.json`. `build_ui(engine_dir)` copies the host and the engine's `ui/*.tsx` into `web/.engine-builds/<id>/` (so React and Vite resolve from `web/node_modules`), type-checks it with `tsc`, and builds it with Vite into `ui/dist`. TypeScript and build errors go back to Claude. The host's own files can't be replaced. Without Node.js, the reason is reported and the engine plays in the generic view.

### Library, registry, server, and client

- **Library:** `open_library` gives the library its hooks (`games/registry.py` `library_hooks`). Packs for a generated engine are checked in the sandbox against the engine's latest version before they are stored, and pairing checks settings with the engine's `RULES`.
- **Registry:** `engine_for(entry, library)` returns `generated_spec(engine_dir, manifest)` for every engine. That spec loads `EnginePack`s in the server and runs each game in a `SandboxGame`.
- **Server:** games are built through `engine_for`. Responses include `engine_info` (`id`, `version`, `name`, and `ui`: the URL of the built UI, or `null`). `GET /engines/{id}/v/{version}/{path}` serves an engine's built UI with `Access-Control-Allow-Origin: *` (the iframe is sandboxed without same-origin access, so its module scripts are cross-origin) and a `Content-Security-Policy` with `connect-src 'none'` (the UI can't make requests).
- **Runner:** an `{"engine": {"new": ...}}` request runs an `engine` stage. It picks a free engine id from the name, calls `generate_engine` (with `build_ui` when Node.js is available), and saves the engine as a draft. The pack stage then uses the engine's validated example pack. The report's `engine` stage lists the simulated games, and `outputs` names the engine.
- **Client:** `/play/:gameDataId` finds the game data's latest approved version and shows it in `pages/EngineGame.tsx`. `EngineGame` hosts the engine's UI in `<iframe sandbox="allow-scripts">` and relays its `act` and `passage` messages to the API (checking that each message comes from that iframe). Without a built UI, it shows the legal moves as buttons and the engine's state. Either way it lists the rival's explanations with clickable citations. `/instructor/preview/:gameDataId` is the same page with a draft banner, playing the latest version, draft or not (`preview: true`).

Some embedded browsers refuse sandboxed iframes; regular browsers (Chrome, Edge, Firefox, Safari) load them.

## Instructor tools in detail

What every control on the instructor pages (http://127.0.0.1:8000/instructor) does. The [user guide](user-guide.md) walks a teacher through the everyday steps; this is the full reference. The tabs are **Library**, **Generate**, **Runs**, **Settings**, **Pair**, and **Dashboard**; [Web client](#web-client) says how each page is built.

### How the library works

A playable game (**game data**) combines three parts:

| Part | What it is |
|---|---|
| **Engine** | A kind of game: its rules and screen. The shipped games bring three; Claude can write new ones, and a teammate can write one by hand. |
| **Pack** | Game content built from one textbook section: for Heart Courier, its levels of questions (each naming textbook facts) and the route the blood cell travels. |
| **Settings** | A preset for game length and the engine's other numbers, the claim-evidence-reasoning check, and concept focus. |

Everything starts as a **draft**. Students see a game only once it and all three of its parts are **approved**.

Nothing in the library is ever overwritten. Changing something creates a new version, and a game always plays the exact versions it was created with. So publishing a new settings version never changes a game students are already playing.

A fresh server starts with the `default` settings preset (which changes nothing) and the approved games kept in the repository (`games/shipped/`): Heart Courier (§40.3), Helixle (§14.3) and Hex Settlers: Island Crosses (§12.2), each with its engine, pack, and game data, already approved. Claude generated them and a person approved them. Your own versions of them are never replaced. To share a game you made and approved with everyone who clones the repository, run `.venv/Scripts/python -m games.ship <game id>` and commit `games/shipped/`.

### Library

The **Library** tab has four lists: **Game data**, **Packs**, **Settings**, and **Engines**. Each row shows the newest version, whether it is a draft or approved, and a short summary (for a game, which engine, pack, and settings versions it pins).

- **The name** links to the run that made that version, the same page the Runs tab opens. Everything that needs approving can be approved there: a game's run lists its engine, pack, and settings too, and **Approve all** approves every draft among them.
- **Play** opens an approved game; **Preview** opens a draft one, so you can try it before students see it.
- **Approve** publishes the newest version if it is a draft.
- **Versions** lists every version, newest first, with its date and which version it was made from. Each version number links to its own run, and older drafts can be approved from there too.

A game can only be approved after its engine, pack, and settings versions are approved; if one isn't, the error names it.

An engine can only be approved if it has instructions on how to play. Engines made before instructions were required show a red **no instructions** tag and an **Add instructions** button instead of **Approve**. Engines whose instructions are the older, longer kind show an orange **long instructions** tag and a **Shorten instructions** button; students can still play them. Either way, Claude reads the engine's code and screen and writes the short tutorial and tips (a few cents, a few seconds), the same checks run, and the result is the engine's next draft version. Preview a game on it to read them, then approve the new version. This needs Claude credentials and a pack for the engine.

### Generating a game from a textbook section

This needs Claude credentials on the server. If the server has none, the **Generate** page says why and points you to **Pair** instead, or to Claude Code.

**Without credentials, in Claude Code:** open this repository in Claude Code and run `/game-pipeline` (and `/game-research` to find or research a kind of game first). It asks for the same choices as this page (section, concepts, kind of game, settings, title), stops after the concept map so you can choose concepts, after any generated adapters (see below), after the design of a new kind of game, and again after writing it. Each document passes the same checks as on this page. When it's done, the run appears on the **Runs** page with its drafts: preview and approve it there as below. The run page shows no cost, since nothing used the API.

The page has three parts:

**1. Textbook section.** Type a section number (for example `10.2`) and click **Preview concepts**. Any section of the book works. The first preview of a section takes a few minutes (3 to 7 for the sections of chapter 10) while Claude maps it; after that it is instant until the server restarts. The server maps it in the background, so you can leave the page: preview the same section again later to pick up the result, without paying to map it twice. The page then lists the section's concepts, each with badges:

- **N facts** (blue): how many textbook facts Claude found for the concept, each checked against a word-for-word quote. Every answer in a game is one of these facts.
- **calculator** (green): the concept's answers can also be computed, for example a Punnett-square cross. Only a few topics have one.
- **no facts** (grey): nothing a game can ask about. These can't be selected.

Every concept with facts or a calculator can be played, and all of them start selected. The line above the list counts them and the section's facts (for example, 7 of 7 concepts and 82 facts for §10.2; the counts differ a little each time Claude maps a section). Untick the concepts you don't want; **Select all playable** ticks them all again. Any warnings from the concept map are listed under the concepts.

**2. Kind of game.** Choose **An existing engine** (a shipped game's engine, such as Heart Courier or Hex Settlers, or an engine Claude wrote earlier) to build a new pack for it, or **A new kind of game** (see [below](#creating-a-new-kind-of-game)). Not sure which? See [Finding the best kind of game](#finding-the-best-kind-of-game).

**3. Settings and name.**

- **Settings preset:** the preset the game uses (`default` unless you made others on the **Settings** page).
- **Title:** what students see on the start page. The **Game id** fills itself in from the title; change it if you like (lowercase words joined by hyphens).
- **Organism** (optional): a fictional organism for games that have one, with a short description. Never a human.
- **Notes for the builder** (optional): anything else for Claude, such as "Keep card prompts to one sentence."

The page lists anything still missing above the **Start the run** button. Click it, and the run's page opens.

### Finding the best kind of game

On the Generate page, open **Find the best-fitting kind of game** (under "2. Kind of game"). Type part of the book and click **Rank engines**:

- a section: `12.2`;
- a chapter: `12` or `chapter 12`;
- a unit: `unit 3`;
- or a topic, matched against unit, chapter, and section titles and glossary terms: `genetics`, `blood types`.

The box starts with the section from part 1. The answer is instant and free. It shows:

- **What this part of the book offers a game.** Every answer in a game comes from the textbook: facts it states (definitions, stage orders, categories, functions, causes and effects, and so on), and, for a few topics such as inheritance, a calculator that computes outcomes. A section that already has a pack, or that you've previewed since the server started, is judged by its concept map; other sections are estimated from their glossary terms and learning objectives.
- **Every engine, best fit first**, with a fit score out of 100: how much of a pack each section here could supply for the engine (the kinds of facts or the calculator its games are made of), plus a bonus when the engine was built for similar topics and another when it already has a pack for a section here.

Each engine shows its genre, its fit score, what its games are made of (fact kinds in blue when this part of the book states them, grey when it doesn't; **calculator** for engines that compute answers), and, for a chapter or unit, which sections could supply a game.

When the server has Claude credentials, Claude also judges the ranking (the **Ask Claude** box is ticked by default): it reorders the engines by how well their gameplay suits the sections' learning objectives, marks each **Claude: fits** or **Claude: doesn't fit**, gives a reason, and, if nothing fits well, suggests a new kind of game. This takes about a minute and costs a few cents (the page shows the estimate). Untick the box for the instant, free score alone. Claude can't change the scores, and it can't call an engine a fit when the section can't supply its content.

**When no engine fits** (Claude says none does, or, without Claude, none scores 60 or more), the page says so and offers **Research a new kind of game**. Claude searches the web for game genres and gameplay that suit these sections (game-based learning studies, classroom games for the topic, well-known turn-based games) and proposes 2 or 3 designs, best first. It takes a minute or two and needs Claude credentials; the page shows what it cost. Each design is a brief for the new engine:

- its genre and a name;
- the gameplay: what the student does each turn, what the rival does, how points are scored, and how it ends;
- **Made of:** the kinds of textbook facts (and any calculator) its games are made of;
- **Answers:** how each correct answer and the wrong choices come from those facts;
- **Teaches:** the learning objectives it covers, in the book's words;
- **Screen:** what the student sees and clicks;
- why it fits these sections and the games it borrows from;
- its sources, as links (only pages Claude's searches actually found).

Pick the section to **Build it for** (a game covers one section; it starts on the best match), then:

- **Approve and generate** starts a run for a new kind of game built to that brief, using the settings, title, and species in the form (the title defaults to the design's name and the section). The run page opens, and the run goes through the usual checks for new engines, plus one more: the example game may use only the kinds of facts the brief names. Nothing is built until you approve.
- **Edit it in the form first** copies the design into "A new kind of game" so you can change it before starting the run yourself, and keeps the design's brief with it (see [Creating a new kind of game](#creating-a-new-kind-of-game)). It also switches part 1 to the **Build it for** section, so click **Preview concepts** for that section before you start.

If an engine does fit, you can still click **Research a new kind of game anyway**.

Then, for the ranked engines:

- **Use this engine** picks it in the form.
- For a chapter or unit, click a section (for example **§12.3**) to use it: a game covers one section. You'll need to preview its concepts again.
- **Describe a new kind of game instead** switches the form to a new kind of game.

If Claude suggested a new kind of game, **Describe a new kind of game instead** starts from that idea, which you can edit.

Any part of the book can become a game, since every section states facts. Only a part with no glossary terms, learning objectives, or concept map at all gets a note saying there's nothing to build from.

### Following a run

Every library version has a run, so every one has a page. The **Runs** tab lists them, newest first, with a filter by kind (generated runs are shown first):

| Kind | Made by | Its page shows |
|---|---|---|
| **Generated** | the Generate page | the stages, cost, drafts, **Preview the game**, and **Approve all** |
| **Paired** | the Pair page | the engine, pack, and settings it pins, **Preview the game**, and **Approve all** |
| **Settings** | the Settings page | the preset's rules and reasoning mode, and **Approve it** |
| **Imported** | anything saved another way (a script, for example), or before runs were kept | what was saved, **Preview the game** for a game, and **Approve all** |
| **Built in** | the server, from the repository | the `default` settings, and the shipped games' engines, packs, and games, already approved |

Only generated runs need Claude; the others finish the moment their parts are saved, and every run page opens without credentials. A part that came from another run (for example the default settings in a paired game) says so, with a link to that run.

A generated run's page updates by itself while the run works. Each step takes a few minutes. It shows:

- **The stages:** extract the section, map its concepts, write and check the new engine (new kinds of game only), build the pack, and save drafts to the library. Each stage shows how many attempts Claude needed and the problems its checks found. If the concept map was made earlier for this section, the page says it was reused at no new cost.
- **Tokens and cost:** the tokens Claude used so far and an estimated cost in dollars.

When the run **succeeds**, a **Drafts** table lists what it saved (the pack and game, plus the engine for a new kind of game). Click **Preview the game** and play it through. When you're happy, click **Approve all**: it approves the engine, pack, settings, and game in that order, and the game appears on the students' start page.

Before approving, open the **Engine** and **Pack** rows to see what you're approving. Click a name or **Open ▸**; one panel is open at a time. This works on every run page, for drafts and approved versions alike, and needs no Claude.

- **The engine panel:**
  - the **gameplay loop** (what happens each round);
  - the **win condition**;
  - **where it came from:**
    - your own gameplay text and notes, word for word;
    - or, for a researched design, its genre, what inspired it, why it fits, what it's made of, and its sources (if you edited the design before starting the run, both texts are shown);
    - or "Written by hand" when no run or brief says where it came from;
  - the **How to play** cards students see first, and the **tips** they see while playing (each move's, and the moments: first turn, the rival's first turn, the first wrong answer, game over).

  Numbers come from the game's settings, so a short preset shows its own round count. An engine made before these fields existed says "Not written yet"; use **Add instructions** in the Library.
- **The pack panel** is the pack as a tree you can edit (the **pack editor**):
  - **The tree:** a diagram of the pack, growing to the right, that starts collapsed to the pack itself. The number on a node is how many branches it has; click it to open them (**−** closes them again). For Heart Courier, the pack opens to its levels and its route, a level to its questions, and the route to its legs. A level, and everything under it, takes the color of the concept it teaches, the same color the game uses for it. **Expand all** and **Collapse all** open or close the whole tree.
  - **Editing:** click a node to open its fields beside the tree: choices for anything with a fixed set of values (how a question asks, a level's concept or route, which field of the fact is the answer), a list of the concept map's facts for a question's fact and its wrong choices, numbers, switches, and text. You never type an answer: answers are facts you pick. For a question, the textbook's words for its fact are shown underneath, with the answer highlighted. **+ field…** adds a field the engine allows that the node doesn't have; **✕** beside a field removes it. At the top, **↑ ↓** reorder the node, **⧉** duplicates it (with a new id), and **✕** deletes it; **+ Add question** (or level, leg, ...) adds a copy of the last one to edit.
  - **The JSON tab** shows the pack's JSON as you edit, and you can edit it there too (the tree follows once it parses).
  - **Checks as you go:** half a second after each edit, the engine's own pack checks run on it. The bar says **✓ Passes the pack checks** or how many problems there are; problems are listed above the tree (**Show** opens the tree to the node and selects it), and a red **!** marks the node and every node above it. **Undo** steps back one edit; **Discard changes** goes back to the saved version.
  - **Saving:** **Save as v2 (draft)** (the next version number) is enabled once there are changes and no problems. It keeps the version you opened as it was and saves a new draft version of the pack, with the same concept map, extract, section, and license (only the content and title change). If the run page has a game that plays the pack, a new draft version of the game is saved too, playing the edited pack with the same engine and settings. You land on the new **Edited** run, where you can **Preview the game** and **Approve all**. Until you approve it, students keep playing the approved version.

When the run **fails**, the error at the top says what went wrong, and the failed stage lists every problem from Claude's last attempt (earlier attempts are under **Earlier attempts**). Common causes are a section with too few concepts a game can use, or content that kept failing the textbook checks.

**Duplicate and edit** opens the Generate page filled in with the run's choices and a new title and game id. Change what you need and start again.

The **Runs** tab lists every run with its game, section, engine, status, and start time. Click one to open its page.

Every pack the pipeline builds passes its engine's checks: every citation is a real textbook passage, every answer is a textbook fact (or computed, where a calculator applies), the section's off-limits topics never appear, the engine's own rules for its packs hold, and simulated games on the pack play to the end. Generated games still deserve a playthrough before you approve them.

### Creating a new kind of game

Instead of building a new pack for an engine you already have, a run can ask Claude to write a new kind of game (a new **engine**) from your description of the gameplay. On the Generate page, choose **A new kind of game**, give it a **Name**, and describe the **Gameplay** in plain terms: what the student does each turn, what the rival does, and how points are scored. For example:

> Each round, three question cards are on the table: a stage's place in mitosis, what a term means, or where a structure is found. The student picks one and answers from the choices; the rival then claims one of the remaining cards.

**Not sure what kind of game to make?** Click **💡 Suggest a game** (above Gameplay). Claude searches the web for game genres and gameplay that suit the section in part 1, and proposes 2 or 3 designs, best first, as cards like the ones in [Finding the best kind of game](#finding-the-best-kind-of-game). It takes a minute or two and costs about $0.50 (the cards show what it cost), needs Claude credentials, and doesn't need the concept preview first, though a previewed section gets designs matched to its real facts. On a card:

- **Use this design** fills in the Name and Gameplay, and attaches the design's **brief**: what the game is made of, how answers are found, what it teaches, and its screen. A note under Gameplay shows it. You can still edit the name and gameplay; the brief goes with the run, and the example game must use only the kinds of facts it names. **Remove** detaches it. If you change the section afterwards, the note says the design was researched for another section.
- **Approve and generate** starts the run straight away with the form's settings and title.

**Suggest again** searches again (and costs again). Changing the section clears the designs. You can leave the page while Claude searches; click **Suggest a game** again later for the same section to pick up the search still running, without paying twice.

The run gets two extra stages before the pack. First Claude **designs** the game with the concept-game-mapper: it picks one learning objective, chooses a mechanic from a pool of well-reviewed simple games whose recurring decision needs the concept (searching the web for more when none fits), scores the fit, lists the shortcuts a student could use to win without the concept and how the rules close them, and plans a few short levels, each unlocked only by showing mastery on a fresh case. Every level's answers come from the section's facts or a calculator. If no mechanic fits, the run stops and says what is missing. If you described the game yourself (rather than starting from a researched design, which already has one), Claude then **designs the screen**: what the board shows, what the pieces are, what the student clicks, and what colors and symbols mean, drawing creatures only when the game is about organisms. The run page shows it in the screen-design step. Then Claude writes the game's rules to that design, its screen, and a pack for the section. Before anything is saved, the new engine must pass automatic checks:

- **It runs:** the code loads and follows the framework's game interface.
- **Its pack is sound:** every citation is a real textbook passage, it uses only the concepts you selected, and it avoids the section's off-limits topics.
- **It plays:** four simulated games, with a student picking random legal moves, all reach the end without crashing or getting stuck. Unknown moves are refused, and every explanation the rival gives passes the textbook check.
- **Its screen builds**, if the server has Node.js.
- **It explains itself:** 2 or 3 short **How to play** cards for students (the goal, then the controls), and a tip for each move, shown the first time a student makes it. Every move's tip names its button, numbers from the rules follow the game's settings, and no step gives away a textbook answer. Students see them on the play page; check them in the preview before you approve.

If a check fails, the problems go back to Claude for another try (up to two). The run page shows each attempt's problems, and the simulated games once they pass.

**What you get:** a draft engine, a draft pack, and a draft game. Preview the game from the run page and play it through before clicking **Approve all**. In a preview, **🏠 Back to instructor** at the top returns to the page you opened it from (the run, the Library, or Pair). When the game has levels (Heart Courier, for example), a **Start at** menu beside it starts a new game at any level, so you can show each kind of question without playing through the levels before it. Students never see this menu.

**How it plays:** the engine's own screen appears in the middle of the page, and **💬 Rival's explanations** opens the rival's explanations, with clickable textbook citations, beside it. If the screen couldn't be built, the page lists the legal moves as buttons instead, so the game is still playable. Like every game, it plays a scripted rival: the engine's rules say what the rival may do, and its explanations quote the textbook.

**Reusing an engine:** once an engine exists, it appears under **An existing engine** on the Generate page. Pick it to build a new pack for it (another section, or another title). The new pack goes through the same checks.

Every answer in a generated game still comes from the section's textbook facts (or a calculator, where one applies); Claude only writes the rules and the screen. A teammate can also write an engine by hand and add it to the library ([add-an-engine.md](add-an-engine.md)); it then appears under **An existing engine** like any other.

### Calculations with no calculator (generated adapters)

Some sections teach a calculation the framework has no calculator for, such as a dihybrid cross or an epistasis ratio in §12.3. The concept map then marks the concept as needing an **adapter** and records every result the book states for it (9:3:3:1, 9 agouti : 3 solid color : 4 albino, ...). Claude writes the adapter, a short Python calculation, and it is kept only if it reproduces every one of those results. Until then, and if it never does, the concept is taught through its facts alone.

A kept adapter is saved in `packs/adapters/bio2e/` in the repository, **unapproved**. You can preview a game that uses it, but neither its pack nor the game can be approved for students until a person approves the adapter: read its code (`packs/adapters/bio2e/<name>.py`) against the passages it cites, check that it computes the rule rather than looking answers up, then set `"approved": true` and `"approved_by": "<your name>"` for it in `packs/adapters/bio2e/registry.json`. **Approve all** names any adapter still waiting. If the adapter's code is ever rewritten, its approval is withdrawn. Approving adapters on a page of their own is planned.

### Settings presets

The **Settings** tab lists the presets on the left. Click **New preset** to make one, or click a preset's name to make a new version of it (the id stays the same).

- **Name and id:** the id fills itself in from the name for a new preset. A **Description** is optional.
- **Rules:** override any of the engine's numbers. Type a rule name (the box suggests the rules of the engines in the library, with each engine's default) and a value; leave a value empty to keep the engine's default. **Add a rule** adds a row, and ✕ removes one. Each engine has its own rules. Hex Settlers', for example, are `rounds` (default 30), `settle_points` (3, for a right cross), `wrong_points` (1, the rival's for a wrong one), `hex_points` (1, for each hex the rival settles), `test_cost` (1), `rival_pace` (3, rounds between the rival's settlements), and `reserve` (2); Heart Courier's are `rounds` (120) and `wrong_steps` (1, how far the rival's cell moves after a wrong answer). A rule the engine doesn't have is refused when the preset is paired with it, so a preset that changes rules suits one engine; a preset with no rules suits any.
- **Claim, evidence, reasoning:** the **Mode** is **Off** (not asked), **Optional** (earns a bonus; the default), or **Mandatory** (required to answer). **Minimum characters per part** (default 15) and **Bonus** (default 1) set the check. It is a length check only; it does not grade what students write.
- **Concept focus** (optional): concept ids, separated by commas (for example `codominance`). An engine may use them: Hex Settlers starts at the first level that teaches one of them; an engine that doesn't use a focus ignores it. The ids are in the concept map and in the concept preview; they are checked when the preset is paired into a game. Presets made earlier may carry a misconception focus, which is now ignored.

**Save preset** (or **Save a new version**) always creates a new draft version and a **Settings** run for it; **Approve it** publishes it. Approve a preset before using it in a game you want to publish.

### Pairing a game by hand

The **Pair** tab makes a game from parts already in the library, with no Claude call. Use it to give an existing pack different settings, for example a short version of a game with mandatory reasoning.

1. Pick the **Engine**. The **Pack** list shows only packs built for that engine.
2. Pick the **Pack** and the **Settings** preset. The newest version of each is used.
3. Give it a **Title**; the **Game id** fills itself in.
4. Click **Create the game**. Then **Preview it**, and **Approve** it when it's ready, or **Open its run** to approve it together with any parts that are still drafts.

The game is refused if the settings focus on concepts the pack doesn't have, or if a rule isn't valid for the engine; the page lists each problem.

### The class dashboard

The **Dashboard** tab shows how students do in the games, one chapter at a time. Results are anonymous and for the whole class; the games don't record who played, so a *practice session* (one game a student started) stands in for a student. The page refreshes every few seconds while it's open, so a game played in another tab shows up without reloading.

- **Chapter:** pick one of the chapters students have answered questions in.
- **Options → Include instructor previews:** your own previews (draft games, or games started at a chosen level) are left out unless you tick this.

From top to bottom:

1. **What to reteach:** one line naming the topics that need reteaching first.
2. **Two numbers:** **Practice sessions** (every time a student started a game in the chapter, replays included; it is not the number of games assigned) and **Accuracy** (the share of answers that were correct). Hover over (or tab to) a title for its definition.
3. **Topics,** most in need first, grouped by section when the chapter has several. Each shows a status, its **mastery** (the share of sessions that ended the topic with their last 3 answers right), and how many sessions and answers it rests on.
   - **Needs reteaching:** under 40% of sessions mastered it.
   - **Developing:** 40% to 70%.
   - **Mastered:** 70% or more.
   - **Not enough data yet:** fewer than 3 sessions answered it.

   **Details** opens:
   - for a topic whose answers are calculated (a Punnett cross, a probability), **tries to first right answer**: how many answers sessions usually took to get it right once, and how many never did. Calculated answers differ with every problem, so a list of wrong answers wouldn't repeat;
   - for other topics, the **most common wrong answers**: the question students saw ("Q:"), what they answered and how often, and the right answer. Answers from before questions were recorded show what the question tests ("Tests:") instead;
   - the **learning curve**, the share right on the 1st, 2nd, 3rd… answer on the topic in a session (rising means practice is helping; flat and low means reteach rather than assign more practice);
   - the topic's **learning objectives**, and **The textbook says**, which opens the textbook passage the topic comes from.

A note at the bottom says how many answers could be matched to a topic, and how many preview games are hidden.

**Why these views.** Each comes from the learning analytics literature on teacher dashboards:

- **Mastery per topic:** Aleven, Xhakaj, Holstein & McLaren (2016), [Developing a Teacher Dashboard For Use with Intelligent Tutoring Systems](https://ceur-ws.org/Vol-1738/IWTA_2016_paper4.pdf). Their Luna dashboard opens with "How many students have mastered the skills?"
- **Most common wrong answers:** Gurung, Baral, Vanacore, McReynolds, Kreisberg, Botelho, Shaw & Heffernan (2023), [Identification, Exploration, and Remediation: Can Teachers Predict Common Wrong Answers?](https://par.nsf.gov/servlets/purl/10443561), LAK23, pp. 399–410.
- **Learning curve per topic:** Martin, Mitrovic, Koedinger & Mathan (2011), [Evaluating and improving adaptive educational systems with learning curves](https://ir.canterbury.ac.nz/server/api/core/bitstreams/e95039d3-ab5f-4ceb-979b-5e3306736f18/content), *User Modeling and User-Adapted Interaction* 21(3), 249–283.

**Showing it before students have played.** Fill a separate database with a simulated class, then start the demo server, which plays from your library but logs to that database:

```powershell
.venv/Scripts/demo-class --reset
```

```powershell
.venv/Scripts/python -m server.demo
```

Open http://127.0.0.1:8001/instructor/dashboard. To show it updating live, open http://127.0.0.1:8001 in a second tab and play an approved game there. Games that ask students to type their answers (where the simulated class can't find a right answer to choose) are skipped, and the seeder says which.

## Scripting the API

Everything the instructor pages do goes through the server's API, which is useful for scripting. The server has a built-in page for trying it: open http://127.0.0.1:8000/docs, expand an endpoint, click **Try it out**, and **Execute**. When a request is refused, the response explains why, with one line per problem under `issues`. [Server and API](#server-and-api) and [Instructor endpoints](#instructor-endpoints-serverinstructorpy) describe every endpoint.

| Task | Endpoint |
|---|---|
| List the library, or one entry's versions | `GET /api/library/{kind}`, `GET /api/library/{kind}/{id}` (`kind` is `engines`, `packs`, `settings`, or `games`) |
| Approve a version | `POST /api/library/{kind}/{id}/v/{version}/approve` |
| Save a settings preset | `POST /api/library/settings` |
| Pair a game | `POST /api/library/games` |
| Check whether generating is available | `GET /api/instructor/status` |
| Preview a section's concepts | `POST /api/instructor/preview-concepts` `{"section": "12.2"}` starts a preview job; poll `GET /api/instructor/preview-concepts/{id}` until its `status` is `done` (the concepts are in `preview`) or `failed` |
| Start, list, and follow runs | `POST /api/instructor/runs`, `GET /api/instructor/runs`, `GET /api/instructor/runs/{id}` |
| Copy a run's request to edit | `POST /api/instructor/runs/{id}/duplicate` |
| The class dashboard | `GET /api/instructor/dashboard/chapters`, `GET /api/instructor/dashboard?chapter=12` (add `include_previews=true` to count previews) |
| Rank engines for part of the book | `POST /api/instructor/suggest-engines` `{"query": "chapter 10"}` (add `"claude": false` for the free score alone) |
| Research designs for a new kind of game | `POST /api/instructor/research-game` `{"query": "chapter 10"}` starts a research job; poll `GET /api/instructor/research-game/{id}` until its `status` is `done` (the designs are in `research`) or `failed` |

A settings preset:

```json
{
  "schema_version": "0.1",
  "settings_id": "short-cer-required",
  "name": "Short game, CER required",
  "rules": { "rounds": 16, "settle_points": 4 },
  "cer": { "mode": "mandatory", "min_chars": 20, "bonus": 1 },
  "concept_focus": ["codominance"]
}
```

A pairing of that preset with the shipped Hex Settlers engine and pack (leaving out a part's `version` uses the newest):

```json
{
  "game_id": "hex-settlers-short",
  "title": "Hex Settlers (short)",
  "engine": { "id": "hex-settlers" },
  "pack": { "id": "hex-settlers-island-crosses" },
  "settings": { "id": "short-cer-required" }
}
```

A generation run (`engine` can instead be `{"new": {"name": "...", "description": "..."}}`; leaving out `concepts` uses every concept with facts or a calculator):

```json
{
  "schema_version": "0.1",
  "section": "12.2",
  "concepts": ["monohybrid-cross", "incomplete-dominance", "codominance", "x-linked"],
  "engine": { "existing": "hex-settlers" },
  "settings": { "id": "short-cer-required" },
  "game_id": "snapdragon-island",
  "title": "Snapdragon Island",
  "theme": { "species_name": "reefling", "species_description": "A fictional reef fish." },
  "notes": "Keep habitat descriptions to one sentence."
}
```

```bash
curl -X POST http://127.0.0.1:8000/api/instructor/runs -H "Content-Type: application/json" -d '{"schema_version":"0.1","section":"12.2","engine":{"existing":"hex-settlers"},"game_id":"snapdragon-island","title":"Snapdragon Island"}'
```

(On Windows, run `curl` in Git Bash, or adapt the quoting for PowerShell.)

## Troubleshooting

**Developing:**

| What you see | What to do |
|---|---|
| A Python change has no effect | The server doesn't reload code. Restart it (or start it with `--reload` while you work). |
| A client change has no effect | Rebuild with `npm run build` in `web/`, or work through `npm run dev` (Vite forwards `/api` to port 8000). |
| A game's screen is blank in an editor's or Claude's built-in browser | Those browsers block the sandboxed frame a game runs in (`ERR_BLOCKED_BY_CLIENT`). Use Chrome, Edge, Firefox, or Safari. A screen review page (`run-pipeline screen`) has `&sandbox=off` for this. |
| `Address already in use` on port 8000 | Another server is running. Stop it, or pass `--port 8002` to uvicorn. |
| An approved game in your own library won't start ("has no engine.py to run") | Its engine is a manifest without code, for example a game made by an older version of the project. Remove its entries as [Local data](#local-data) describes. |
| The tests take minutes | Normal: sandbox tests start subprocesses. Run one folder while you work (`pytest tests/pipeline`), the whole suite before a commit. |
| Git warns "LF will be replaced by CRLF" | Harmless: Git converts line endings on commit and checkout. |

**Using the instructor pages:**

| What you see | What to do |
|---|---|
| A preview says it was forgotten when the server restarted | The server restarted while Claude was mapping the section. Click **Preview concepts** again. |
| The Generate page says it can't call Claude | The server has no Anthropic credentials, or `GAME_AGENT_PIPELINE=0` is set. The banner gives the reason. Restart the server with credentials to generate ([Claude credentials](#claude-credentials)); runs, the library, pairing, and settings still work. |
| A game isn't on the start page | It, or one of its parts, is still a draft. Click its name in the Library to open its run, then **Approve all**. |
| "approve these before game ..." | Approve the listed engine, pack, or settings version first. |
| A run shows "the process running it stopped before it finished" | The server (or script) running it was stopped. Click **Duplicate and edit** and start it again. |
| The Pack list on the Pair page is empty | No pack exists for that engine yet. Build one on the Generate page. |
| "no games entry ..." when opening a game | The link points at a game that doesn't exist on this server. Go back to the game list. |
| A new engine's run failed at the engine stage | Read the stage's problems. Common causes: the gameplay needs answers the section's facts don't give, or the game never ends. Rephrase the gameplay and start again with **Duplicate and edit**. |
| "engine … has no instructions on how to play" when approving | Click **Add instructions** on the engine's Library row, then approve the new version it makes. |
| A generated game shows a list of moves instead of a screen | The server had no Node.js when the engine was made, so its screen wasn't built. The game still plays. |

## Testing

`.venv/Scripts/python -m pytest` runs every suite. No test calls the real Claude API: the pipeline's agents are tested with fake clients.

| Folder | Covers |
|---|---|
| `tests/genetics/` | Adapters, and every ratio §12.2 states. |
| `tests/validation/` | The golden files, deliberately broken copies, section scope, and facts (`test_facts.py`: quote support, each kind of unsupported fact, coverage by facts, v0.3 without misconceptions, and the v0.1 and v0.2 rules kept for older maps). |
| `tests/pipeline/test_extractor.py` | Markup found across the whole book (empty labels, untitled sections, cross-module and broken links, subscripts in glossary terms). |
| `tests/library/` | Versions, validation on write, pairing, approval, seeding, and the shipped games (`test_shipped.py`: approved and playable in a new library, seeded once, a library's own versions left alone, `games.ship` writing back what is shipped). |
| `tests/analytics/` | The instructor dashboard: tying answers to topics for any engine, reading the log and previews, mastery, status, tries, wrong answers with their questions (`test_dashboard.py`), and recording what was asked (`test_asked.py`). `tests/server/test_dashboard_api.py` covers the API and the demo class seeder. |
| `tests/server/` | Games from game data, the library API, the web client fallback, runs for every library version (`test_runs.py`), the run page's engine and pack panels (`test_overview.py`), the pack editor's endpoints (`test_pack_editor.py`), and the preview's level jump (`test_start_level.py`). |
| `tests/test_concurrency.py` | The SQLite stores under concurrent requests: library reads and writes, run adoption, and the event log from many threads at once, and reads that never wait for a slow write's checks. |
| `tests/test_config.py` | `core/config.py`: the `GAME_AGENT_` settings, the database file, the pipeline switch's message, and no module reading a setting without `core/config.py`. |
| `tests/test_container.py` | The Docker files: exact base image versions, `.dockerignore` covering everything `.gitignore` does plus `.git` and `.env`, copied paths that exist, and a non-root server on `0.0.0.0` with its data in `/app/data`. |
| `tests/test_agents_doc.py` | `docs/agents.md` against the code: every module that calls Claude is in its table, every agent is in the data-flow diagram, the diagrams are well formed, and links resolve. |
| `tests/test_game_interface.py` | Conformance, the registry, the generic opponent. |
| `tests/test_fact_grounding.py` | Fact claims (each kind of wrong one), `fact_request` templates, and a tiny fact-based engine on §10.2 played to the end by the scripted rival with every explanation grounded. |
| `tests/test_calculators.py` | The calculator registry: lookups, genetics through the registry, clashes, and a toy plugin that validation and the book index pick up with no genetics involved. |
| `tests/runtime/` | Generated adapters: the code scan, isolated runs and the time limit, the calculator plugin (unapproved ones refused outside `allow_unapproved`, the cache), the gate (wrong answers, lookup tables, unseeded simulations, unsafe code, missing evidence), and the sandbox worker's approval mode. `tests/conftest.py` gives every test its own empty adapters folder. |
| `tests/pipeline/test_handoff.py` | The handoff's files, attempts and `$file` references, the runner rehearsing one document at a time, a person's edits (kept and marked, an edit inside a `$file`, a failing edit left in place and sent to the person), and stopping after a stage. `tests/server/test_pipeline_cli.py` runs the same through `run-pipeline`, with the round-trip limit and `--discard-edits`. |
| `tests/pipeline/test_screen_builder.py` | The screen builder: a good design reaches the brief, answers, scope terms, hex colors, and files are sent back, a design that never passes fails, and the design stage keeps a researched `screen`. |
| `tests/pipeline/test_design_stage.py` | Game designs: the design skills sent unchanged, the selection rule, levels against the concept map, the brief, and through the handoff: pool and rejected cards, selected concepts, an approved brief's content, the scout fallback, and `no_match` as a hard stop. `tests/fixtures/designs/` holds a design for §12.2 and one for §10.2. |
| `tests/pipeline/test_adapter_stage.py` | The adapters stage through the handoff on §12.3: the task, gating, saving, switching concepts, reuse of approved adapters, approval kept or withdrawn, rejected and skipped adapters, and the library refusing to approve a pack that needs an unapproved adapter. |
| `tests/pipeline/` | Structured-output schemas, retries, each stage, runs, the instructor API, and engine suggestions (`test_engine_fit.py`: the committed index, scopes, content manifests and section estimates, ranking for genetics and for chapter 10, Claude's fit judgment and its checks, `pause_turn` resumption, research briefs and their source, objective, and calculator checks, the endpoints). |
| `tests/sandbox/` | The sandbox, the gates (against deliberately broken copies of the example engine), engine generation, UI builds (skipped without Node.js), and a new engine end to end through the server. `test_fact_engine.py` covers Cycle Sprint: its gates, sandbox play with quoted explanations, its own pack checks, fact provenance and selection, generating a fact-based engine for §10.2 (with and without an approved brief, and the brief's content check), its pack builder, and its UI build. `test_heart_courier_questions.py` covers Heart Courier's typed (`type`: the textbook's sentence with a blank to type in, graded ignoring case, punctuation, a leading article and plural endings) and `match` questions (two to four facts of one kind, each `by` value matched to its `field`): what the screen is shown, the moves offered, the grading, and its pack checks; and a level's `opens`, the question it asks first wherever the cell is (the §40.3 pack's levels 4 to 8 open with a typed or match question). |

Tests that need helpers from another test module import it by name (for example, `from test_pipeline import FakeClient`). pytest puts each test file's folder on the import path, so this works within a folder.

## Conventions

- **Line endings:** the repository mixes LF and CRLF, and Git converts on commit. Scripted edits should keep each file's existing line endings.
- **Branches and commits:** the default branch is `master`. Work on a branch, one commit per change, and merge through a pull request. Commits are attributed to the team: don't add AI co-author trailers.
- **No hardcoded genetics:** genetics wording and logic live only in `core/genetics`, `core/calculators/genetics.py`, `games/examples/punnett_duel/`, and genetics engines in the library such as Hex Settlers (`games/shipped/hex-settlers-island-crosses/`). New code that needs a computed answer adds a calculator plugin (see Calculators); everything else works from textbook facts.
- **New Claude calls:** add a row and a section to [agents.md](agents.md); `tests/test_agents_doc.py` fails until you do.
- **Fake Claude in tests:** every LLM path (concept mapping, packs, engine generation, ranking, research, the opponent) is tested with a fake client. Live runs are manual and need the user's approval for the cost.
- **License:** content derived from Biology 2e is CC BY-NC-SA 4.0. Packs and concept maps carry attribution and stay non-commercial and share-alike.
