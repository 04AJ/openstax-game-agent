# Agents and data flow

Claude is called from twelve places. This page lists them together and shows how a textbook section becomes a game a student plays. It also shows where Claude's output is checked before anything is saved or shown.

The rule behind every row: **the textbook is the ground truth.** Claude writes structure, wording, and design. Every answer a student is marked on is either a textbook fact, stored with a word-for-word quote, or the result of a deterministic calculator. Every Claude output passes a deterministic check (no LLM) before it is saved or shown.

For how each module works inside, see [docs.md](docs.md). For the instructor's side, see the [user guide](user-guide.md).

## The agents

| Agent | Module | Runs when |
|---|---|---|
| Concept mapper | `core/pipeline/concept_map.py` | A run, or the concept preview, needs a section's concept map that the server doesn't already hold. |
| Adapter writer | `core/pipeline/adapter_writer.py` | A run's concept map marks a concept `needs_adapter` and no approved adapter by that name fits it. |
| Founders pack builder | `core/pipeline/builders/founders.py` | A run uses the Founders engine. |
| Generated pack builder | `core/pipeline/builders/generated.py` | A run uses a generated engine that is already in the library. |
| Engine fit judge | `core/pipeline/engine_fit.py` | The instructor ranks engines for a section, chapter, unit, or topic, and the server has credentials. |
| Game researcher | `core/pipeline/game_research.py` | No engine fits, or the instructor clicks **Suggest a game** or **Research a new kind of game**. |
| Game designer | `core/pipeline/design.py` | A run asks for a new kind of game: before the engine generator. |
| Game idea scout | `core/pipeline/design.py` | The game designer finds no fit in its pool of games and hands off. |
| Screen builder | `core/pipeline/screen_builder.py` | A run asks for a new kind of game the instructor described themself (its brief has no researched screen design): after the game designer, before the engine generator. |
| Engine generator | `core/pipeline/engine_gen.py` | A run asks for a new kind of game. |
| Instructions writer | `core/pipeline/instructions_gen.py` | The instructor clicks **Add instructions** on an engine that has none, or **Shorten instructions** on one with the older long kind. |
| Founders AI rival | `games/founders/llm_opponent.py` | Each round of a Founders game played against the AI rival. |

All twelve use `claude-opus-5-5`. The pipeline agents go through `core/pipeline/llm.py` (`StructuredLLM`): one JSON document per call, with high effort and streaming. The caller checks the document, and any problems go back to Claude as the next turn, up to the retry limit. The rival uses tool use at low effort, to keep rounds quick.

Costs below are from the live runs (2026-10-26 to 2026-10-28), priced the way the run page estimates them. They vary with the section and the number of attempts.

### Concept mapper

- **Reads:** every passage of the section's extract (with passage IDs), the calculators `core/calculators` offers (genetics, and the generated adapters already in `packs/adapters/bio2e/`), and two worked examples: §10.2 (facts only) and §12.2 (facts and the genetics calculator).
- **Writes:** a concept map (`core/schema/concepts.schema.json`, v0.3) with concepts, textbook facts, and out-of-scope terms. It has no misconceptions: wrong ideas vary by school, the book rarely states them, and invented ones would mislead. Code, not Claude, fills in the section, source, license, and learning objectives.
- **Tools:** none.
- **Checked by:** `validate_concepts`:
  - every passage ID exists;
  - every fact's quote appears word for word in its passage, with its field values inside the quote;
  - every textbook check reruns correctly through its calculator;
  - a concept whose calculation no calculator offers is marked `needs_adapter`, with the results the book states as textbook checks (inputs spelled out); it is facts-only until the adapter writer's adapter passes the gate;
  - every learning objective has a concept with a fact or a calculator;
  - the section's scope holds.
- **Retries:** 2, with the problems sent back each time.
- **Never decides:** what the textbook says. A fact is only accepted when its quote is the book's own words.
- **Without Claude, or if it fails:** a run can't start without credentials. A failed run shows Claude's last attempt and its problems. A map made earlier for the same section is reused at no cost.
- **Cost:** about $0.62 for §10.2 (one attempt) and $0.83 for §12.2 (two attempts).

### Adapter writer

- **Reads:** the concepts marked `needs_adapter: <name>`, their textbook checks and cited passages, the adapters already registered, and the worked example (`skills/adapter-writer/examples/`, §12.3's `two_gene_cross`).
- **Writes:** one adapter: Python code (`def run(inputs) -> dict`), its registry entry (description, asks, inputs, sample field), and problem templates for each concept it serves.
- **Tools:** none.
- **Checked by:** the gate (`core/validation/registry.py`), the same one `validate-pack packs/adapters/bio2e/registry.json` runs:
  - the code scan: only maths imports (standard library, numpy, scipy), no files, network, or dynamic code;
  - every textbook check of every concept it serves reproduced, run twice in an isolated process (a simulation must be seeded);
  - none of the book's stated results written into the code as literals (a lookup table is not a calculation);
  - its name isn't a hand-written calculator's;
  - templates ask only what it answers, with its inputs as placeholders, and stay in scope.
- **Retries:** 2.
- **Never decides:** a result. The book's stated results are the gate; the adapter only reproduces them, and a person approves it (`"approved": true` in `registry.json`) before any student plays a game that uses it. The library refuses to approve a pack or game that needs an unapproved one, and new code withdraws an approval.
- **Without Claude, or if it fails:** its concepts stay facts-only and the run goes on. A concept without textbook checks is never sent: nothing could verify its adapter. An approved adapter that fits is reused at no cost.
- **Cost:** not yet measured live.

### Founders pack builder

- **Reads:** the concept map, the selected concepts that have a calculator, and the instructor's title and theme.
- **Writes:** a Founders pack (`founders-pack.schema.json`):
  - a fictional species with one gene per inheritance pattern;
  - habitats in tiers;
  - starting colonies and a parent pool;
  - trade offers that test a concept (an animal hiding a recessive allele);
  - a hex map.

  Code fills in the ids, paths, license, title, theme, and the concepts left out.
- **Tools:** none.
- **Checked by:** `validate_pack`:
  - provenance (every habitat and offer cites a passage of its concept);
  - calculator answers, recomputed by `core/genetics`;
  - scope;
  - solvability (every habitat's phenotype can be bred by its tier);
  - only selected concepts are used.
- **Retries:** 2.
- **Never decides:** a cross's outcome. Every ratio comes from the genetics calculator.
- **Without Claude, or if it fails:** the run fails with its report. The golden §12.2 pack ships with the repo.
- **Cost:** about $0.32 for §12.2 (one attempt).

### Generated pack builder

- **Reads:** the engine's description, `engine.py`, pack schema, and example pack, plus the section's concept map and extract.
- **Writes:** a pack for that engine and section. Its items name facts by id (`"fact": id`) or calculator inputs. Code fills in the envelope.
- **Tools:** none.
- **Checked by:** the same gates the engine's example pack passed:
  - the generic pack checks;
  - the engine's own `validate_pack`;
  - simulated games on the new pack;
  - only facts of selected concepts are used.
- **Retries:** 2.
- **Never decides:** an answer. The engine reads it from the named fact or calculator.
- **Without Claude, or if it fails:** the run fails with its report.
- **Cost:** not yet measured live.

### Engine fit judge

- **Reads:** the scope's sections (objectives, fact kinds, calculators) and each engine's content manifest, its pre-score, and the sections it already plays.
- **Writes:** every engine ranked, each with a reason and whether it fits, plus an optional idea for a new kind of game.
- **Tools:** none.
- **Checked by:** `claude_ranking`'s check. Every engine is ranked exactly once, with no unknown ids and no empty reasons. An engine whose pre-score is 0 (this part of the book can't supply its content) can't be judged to fit.
- **Retries:** 1.
- **Never decides:** whether the book can supply an engine's content. That's the deterministic pre-score (`rank_engines`).
- **Without Claude, or if it fails:** the pre-score ranking is shown on its own. It's instant and free.
- **Cost:** not measured on its own. Ranking and research together came to about $0.40 for chapter 10 (the rest of that $2.22 run was the concept map and the engine).

### Game researcher

- **Reads:** the scope's sections and the ranking, with why nothing fit.
- **Writes:** two or three engine briefs, best first, each from a different genre: gameplay, content (fact kinds and calculators), how answers are derived, the learning objectives in the book's words, the screen in short and its design (layout, board, pieces, clicks, focus, colors and symbols), why it fits, inspirations, and sources.
- **Tools:** server-side web search (`web_search_20260209`, at most 8 searches per attempt).
- **Checked by:**
  - the brief schema;
  - every source URL was returned by its own searches (no invented sources);
  - the calculators are known and needed by the scope;
  - the objectives are copied word for word from the sections;
  - each design has a different genre.
- **Retries:** 1.
- **Never decides:** what gets built. The instructor approves a brief, which then rides in the run request.
- **Without Claude, or if it fails:** the job fails with its problems. The instructor can describe a game in their own words instead.
- **Cost:** see the engine fit judge; each search adds $0.01.

### Game designer

The **concept-game-mapper** skill, sent unchanged (`skills/concept-game-mapper/SKILL.md` and its `references/`: the pool guide, the design contract, and the pool of 18 checked game cards).

- **Reads:** "the supplied chapter": the selected concepts (each with its objectives, answer source, calculator and problem templates, and facts), the passages they cite, the calculators they use, the constraints (introductory college biology, a web game, 15 to 20 minutes), the instructor's name and gameplay for the game, and any researched brief they approved.
- **Writes:** `selected` with a design (`core/schema/game-design.schema.json`): one objective and its transfer task, the mechanic (a pool card) and why it fits, the alternatives, the five fit scores, the shortcut audit, and a few levels, each with its concept, task, answer (the concept's calculator, or some of its facts), mastery evidence, retry feedback, transfer variant and minutes. Or `needs_scout` with its handoff packet, or `no_match`. There is no field for misconceptions.
- **Tools:** none.
- **Checked by:** `validate_design` (`core/validation/design.py`) against the concept map:
  - the selection rule: structural fit and reasoning necessity both 2, no 0, a total of at least 8;
  - every level's concept exists and was selected, and its answer is that concept's own calculator (asking only what it answers) or that concept's facts; a `needs_adapter` concept is facts-only;
  - prerequisites are earlier levels;
  - the card is in the pool (not a rejected one) or came from the scout;
  - an approved researched brief's content (fact kinds, calculators) is respected;
  - the section's scope holds.
- **Retries:** 2 each time it is asked (`design`, and `design-scouted` after the scout).
- **Never decides:** an answer. A level names where its answers come from; the engine reads them from the facts or the calculator.
- **Without Claude, or if it fails:** the run fails at the design stage. `no_match`, even after the scout, stops the run and names the missing mechanic.
- **Then:** `design_to_brief` makes the engine brief: the card's family as the genre and its checked sources, the content the levels use, the concepts' learning objectives word for word, and the levels, transfer task and shortcut audit, which the engine generator implements.
- **Cost:** not yet measured live.

### Game idea scout

The **game-idea-scout** skill, sent unchanged (`skills/game-idea-scout/SKILL.md` and its research protocol).

- **Reads:** the game designer's handoff packet: the objective, the concept model, the constraints, the rejected cards and why, and the missing thinking action.
- **Writes:** `candidates_found`, `provisional`, or `no_match`, with source-backed game cards in the pool's format, and exclusions.
- **Tools:** server-side web search (`web_search_20260209`, at most 8 searches per attempt).
- **Checked by:** the card fields, and every source URL was returned by its own searches.
- **Retries:** 2.
- **Never decides:** the mechanic. Its cards go back to the game designer, which applies the same fit rubric and shortcut audit and must select one or say `no_match`.
- **Without Claude, or if it fails:** the run fails at the design stage; `no_match` stops it.
- **Cost:** not yet measured live; each search adds $0.01.

### Screen builder

Game research decides a design's screen (its `screen`: layout, board, pieces, clicks, focus, colors and symbols). When the instructor writes their own game idea instead, the screen builder decides it, so the engine generator doesn't have to guess.

- **Reads:** the instructor's gameplay and notes, the engine brief made from the game design, and the selected concepts' names with the kinds of facts and the calculators they offer (never the facts themselves).
- **Writes:** `layout`, `board`, `pieces`, `interaction`, `focus`, and `encoding`, 20 to 400 characters each.
- **Tools:** none.
- **Checked by:** `screen_problems`: the schema; no textbook quote or answer (the instructions writer's answer check); no out-of-scope term; no hex color or image file (the screen kit draws everything).
- **Retries:** 2.
- **Never decides:** an answer, or what the screen shows during play: it describes the look, and the engine's screen shows only what the game's state holds.
- **Without Claude, or if it fails:** the run fails at the screen-design stage. A researched brief that already has a screen design skips the stage.
- **Cost:** not yet measured live (a short document).

### Engine generator

- **Reads:**
  - the instructor's description and notes, and the brief made from the game design (with any researched brief it was made within): the levels, each with its mastery evidence, the transfer task, and the shortcuts to close, and the screen design (researched, or from the screen builder);
  - the concept map;
  - two complete reference engines with their screens (Cycle Sprint for facts, a race along a path; Punnett Duel for a calculator, a card table);
  - the screen kit (`web/engine-host/kit.tsx`), which every screen is built with;
  - the contracts (`engine_base`, `engine_pack`, `facts`, `grounding`).
- **Writes:** one document containing:
  - `engine.py` (a `BaseGame` subclass);
  - the pack schema;
  - an example pack;
  - `ui/Game.tsx`;
  - the instructions (`how_to_play`, `tips`, `move_names`, `gameplay_loop`, `win_condition`).
- **Tools:** none.
- **Checked by:**
  - static checks: answers come from `pack.facts` or a calculator, no network or subprocess imports;
  - the brief's content kinds;
  - the sandbox gates (`core/sandbox/gates.py`):
    - conformance;
    - the example pack;
    - simulated games run to the end, with every explanation grounded;
    - the instructions gate;
    - the UI build.
- **Retries:** 2.
- **Never decides:** an answer. Engines compute rules; answers come from the pack's facts or a calculator. Generated engines run in a subprocess sandbox.
- **Without Claude, or if it fails:** the run fails with every problem from the last attempt.
- **Cost:** about $0.79 for §12.2 and $1.20 for §10.2 (one attempt each).

### Instructions writer

- **Reads:** the engine's manifest, `engine.py`, `ui/Game.tsx`, and the reference engines' instructions.
- **Writes:** `how_to_play` (2 or 3 short startup steps), `tips`, `move_names`, `gameplay_loop`, and `win_condition`, saved as the engine's next draft version.
- **Tools:** none.
- **Checked by:** every sandbox gate (2 seeds) on a pack the engine already has, including the instructions gate (`core/instructions.py`):
  - rule numbers are placeholders;
  - every move is named;
  - no textbook answers, quotes, or orders;
  - no out-of-scope terms.
- **Retries:** 2.
- **Never decides:** the rules. It describes what the code already does.
- **Without Claude, or if it fails:** the engine stays unapprovable and its panels say "Not written yet".
- **Cost:** small (a short document); not yet measured live.

### Founders AI rival

- **Reads:** the game rules and every passage of the pack's section, tagged with passage IDs, in a prompt-cached system prompt.
- **Writes:** the rival's move, and an explanation `{text, citations, claims}` of the student's cross.
- **Tools:**
  - `legal_moves`;
  - `simulate_cross` (runs `core/genetics`, the only source of numbers);
  - `get_learner_profile`;
  - `apply_move` (one legal move by id; it never edits game state);
  - `submit_explanation`.
- **Checked by:** the grounding check (`core/grounding.py`):
  - citations belong to the turn's concept passages;
  - fact claims match the textbook;
  - calculator claims equal the calculator result;
  - every number in the text comes from the result or a cited passage;
  - no out-of-scope terms.
- **Retries:** 1 for an explanation.
- **Never decides:** the cross's outcome or whether the student was right; the game and the calculator do.
- **Without Claude, or if it fails:**
  - without credentials, the scripted rival plays;
  - if the API fails or no legal move is made, the scripted rival takes that turn;
  - an explanation rejected twice is replaced by the templated one, which quotes the textbook.
- **Cost:** not yet measured per game; low effort and the cached section keep each round small.

Every explanation, its citations, and the check result go to SQLite, so the grounding failure rate can be reported.

## The full data flow

Purple boxes are Claude, green hexagons are deterministic checks, yellow is the textbook and what's taken word for word from it, grey cylinders are storage, and white boxes are people, pages, and code that isn't Claude. Dashed arrows are optional paths or writes to storage. Every arrow back into a purple box carries the problems a check found.

```mermaid
flowchart TB
  subgraph TB1["Textbook: the ground truth"]
    CNXML[("OpenStax Biology 2e CNXML<br/>pinned bundle commit")]
    EXTRACTOR["Section extractor<br/>skills/openstax-section-extractor"]
    EXTRACT[("Extract<br/>passages with IDs and heading paths")]
    BOOKINDEX[("Book index<br/>content/bio2e-index.json")]
    CNXML --> EXTRACTOR --> EXTRACT
    CNXML -.-> BOOKINDEX
  end

  subgraph CH["Instructor choices: Generate page"]
    SCOPE(["Section, chapter, unit, or topic"])
    PRESCORE{{"Pre-score<br/>engine_fit.rank_engines"}}
    FIT["Engine fit judge"]
    RESEARCH["Game researcher<br/>with web search"]
    BRIEF[/"Engine brief<br/>approved by the instructor"/]
    REQUEST[/"Run request<br/>section, concepts, engine, settings, title"/]
    SCOPE --> PRESCORE --> FIT
    BOOKINDEX --> PRESCORE
    FIT -- "an engine fits" --> REQUEST
    FIT -- "nothing fits" --> RESEARCH --> BRIEF --> REQUEST
  end

  subgraph PL["Pipeline run: core/pipeline/runner.py"]
    MAPPER["Concept mapper"]
    VCONCEPTS{{"validate_concepts<br/>quotes, fields, calculators,<br/>coverage, scope"}}
    CONCEPTMAP[("Concept map<br/>concepts, facts, scope")]
    ADAPTERWRITER["Adapter writer"]
    VGATE{{"Adapter gate<br/>code scan, every textbook check twice,<br/>no copied answers"}}
    ADAPTERS[("Generated adapters<br/>packs/adapters/bio2e, approved by a person")]
    ENGINEGEN["Engine generator"]
    GATES{{"Sandbox gates<br/>conformance, example pack,<br/>simulated games, instructions, UI build"}}
    PACKBUILDER["Pack builder<br/>Founders or generated"]
    VPACK{{"validate_pack or the engine's gates<br/>provenance, facts, answers,<br/>scope, solvability"}}
    REQUEST --> MAPPER
    EXTRACT --> MAPPER --> VCONCEPTS
    VCONCEPTS -- "problems, up to 2 retries" --> MAPPER
    VCONCEPTS -- "passes" --> CONCEPTMAP
    CONCEPTMAP -. "needs_adapter" .-> ADAPTERWRITER --> VGATE
    VGATE -- "problems, up to 2 retries" --> ADAPTERWRITER
    VGATE -- "passes: the concept switches over" --> ADAPTERS
    ADAPTERS -.-> CONCEPTMAP
    DESIGNER["Game designer<br/>concept-game-mapper"]
    SCOUTER["Game idea scout<br/>with web search"]
    VDESIGN{{"validate_design<br/>selection rule, levels from<br/>the concept map, scope"}}
    REQUEST -- "a new kind of game" --> DESIGNER
    CONCEPTMAP --> DESIGNER --> VDESIGN
    VDESIGN -- "problems, up to 2 retries" --> DESIGNER
    DESIGNER -. "no pool card fits" .-> SCOUTER -. "source-backed cards" .-> DESIGNER
    SCREENB["Screen builder"]
    VSCREEN{{"screen_problems<br/>no answers, scope,<br/>no colors or files"}}
    VDESIGN -- "passes: the design becomes the engine brief" --> ENGINEGEN
    VDESIGN -. "the instructor's own idea: no screen design yet" .-> SCREENB --> VSCREEN
    VSCREEN -- "problems, up to 2 retries" --> SCREENB
    VSCREEN -- "passes: the brief's screen design" --> ENGINEGEN
    CONCEPTMAP --> ENGINEGEN --> GATES
    GATES -- "problems, up to 2 retries" --> ENGINEGEN
    GATES -- "passes" --> PACKBUILDER
    REQUEST -- "an existing engine" --> PACKBUILDER
    CONCEPTMAP --> PACKBUILDER --> VPACK
    VPACK -- "problems, up to 2 retries" --> PACKBUILDER
  end

  subgraph LB["Library and approval"]
    DRAFTS[("Draft versions<br/>engine, pack, settings, game data")]
    RUNREC[("Runs<br/>core/runs.py: the run behind every version")]
    RUNPAGE["Run page<br/>engine and pack panels, Preview, Approve all"]
    INSTRUCTIONS["Instructions writer"]
    APPROVED[("Approved versions<br/>what students can play")]
    VPACK -- "passes" --> DRAFTS
    DRAFTS --- RUNREC
    DRAFTS --> RUNPAGE -- "instructor approves" --> APPROVED
    DRAFTS -. "engine without instructions" .-> INSTRUCTIONS
    INSTRUCTIONS -. "next draft version, after the gates" .-> DRAFTS
  end

  subgraph PLAY["Play"]
    ENGINE["Engine<br/>Founders in-process, generated in the sandbox"]
    ANSWERS{{"Answers<br/>textbook facts or a calculator"}}
    RIVAL["Founders AI rival<br/>scripted rival when Claude is unavailable"]
    GROUNDING{{"Grounding check<br/>citations, claims, numbers, scope"}}
    TEMPLATE["Templated explanation<br/>quotes the textbook"]
    STUDENT(["Student: the explanation<br/>beside the cited passage"])
    APPROVED --> ENGINE
    ENGINE --> ANSWERS
    ENGINE <--> RIVAL
    EXTRACT -. "whole section in the cached prompt" .-> RIVAL
    ANSWERS --> GROUNDING
    RIVAL --> GROUNDING
    GROUNDING -- "rejected: 1 retry" --> RIVAL
    GROUNDING -- "rejected twice" --> TEMPLATE --> STUDENT
    GROUNDING -- "passes" --> STUDENT
  end

  subgraph ST["Storage"]
    FILES[("Files<br/>data/library, data/runs")]
    SQLITE[("SQLite<br/>runs, library index, event log,<br/>learner model, grounding results")]
  end
  DRAFTS -.-> FILES
  RUNREC -.-> SQLITE
  ENGINE -. "moves, predictions, reasoning" .-> SQLITE
  GROUNDING -. "every explanation and its check" .-> SQLITE

  classDef agent fill:#ece3ff,stroke:#6b4fbb,color:#24164d
  classDef check fill:#dcf3e5,stroke:#2f8a57,color:#123d25
  classDef truth fill:#fff3cc,stroke:#c08a00,color:#4a3600
  classDef store fill:#eef1f5,stroke:#5c6b7a,color:#1f2a35
  class MAPPER,ADAPTERWRITER,DESIGNER,SCOUTER,SCREENB,PACKBUILDER,ENGINEGEN,FIT,RESEARCH,INSTRUCTIONS,RIVAL agent
  class VCONCEPTS,VGATE,VDESIGN,VSCREEN,GATES,VPACK,PRESCORE,ANSWERS,GROUNDING check
  class CNXML,EXTRACT,CONCEPTMAP,TEMPLATE truth
  class DRAFTS,RUNREC,APPROVED,FILES,SQLITE,BOOKINDEX,ADAPTERS store
  classDef plain fill:#ffffff,stroke:#8c8c8c,color:#1f1f1f
  class EXTRACTOR,SCOPE,BRIEF,REQUEST,RUNPAGE,ENGINE,STUDENT plain
  style TB1 fill:#fafafa,stroke:#bdbdbd
  style CH fill:#fafafa,stroke:#bdbdbd
  style PL fill:#fafafa,stroke:#bdbdbd
  style LB fill:#fafafa,stroke:#bdbdbd
  style PLAY fill:#fafafa,stroke:#bdbdbd
  style ST fill:#fafafa,stroke:#bdbdbd
```

### One generated run

A run with a new kind of game, from the Generate page to approval. The concept stage reuses a concept map made earlier for the same section, at no cost. With an existing engine, the engine step is skipped.

```mermaid
sequenceDiagram
  actor Instructor
  participant Web as Web pages
  participant Server as Instructor API
  participant Runner as Runner
  participant Claude as Claude
  participant Checks as Checks
  participant Library as Library and runs
  Instructor->>Web: Start a run on the Generate page
  Web->>Server: POST /api/instructor/runs
  Server->>Runner: run the request in a background thread
  Runner->>Runner: extract the section, or reuse the extract
  loop until it passes, at most 3 attempts
    Runner->>Claude: concept mapper with the passages, calculators, and examples
    Claude-->>Runner: concept map
    Runner->>Checks: validate_concepts
    Checks-->>Runner: problems, sent back with the next attempt
  end
  opt a concept needs an adapter
    loop until it passes, at most 3 attempts
      Runner->>Claude: adapter writer with the concept's textbook checks and passages
      Claude-->>Runner: adapter code, registry entry, problem templates
      Runner->>Checks: the adapter gate
      Checks-->>Runner: problems
    end
    Runner->>Library: save the adapter to packs/adapters, unapproved, and switch its concepts over
  end
  opt a new kind of game
    loop until it passes, at most 3 attempts
      Runner->>Claude: game designer (concept-game-mapper) with the concept map and passages
      Claude-->>Runner: a design, or a handoff to the scout, or no match
      Runner->>Checks: validate_design
      Checks-->>Runner: problems
    end
    opt no pool card fits
      Runner->>Claude: game idea scout with web search, then the game designer again with its cards
    end
    opt the brief has no researched screen design
      Runner->>Claude: screen builder with the gameplay, the brief, and the selected concepts
      Claude-->>Runner: layout, board, pieces, clicks, focus, colors and symbols
      Runner->>Checks: screen_problems
    end
    loop until it passes, at most 3 attempts
      Runner->>Claude: engine generator with the design's brief and the references
      Claude-->>Runner: engine code, pack schema, example pack, screen, instructions
      Runner->>Checks: static checks and the sandbox gates
      Checks-->>Runner: problems
    end
  end
  loop until it passes, at most 3 attempts
    Runner->>Claude: pack builder with the concept map and the engine
    Claude-->>Runner: pack
    Runner->>Checks: validate_pack, or the engine's gates
    Checks-->>Runner: problems
  end
  Runner->>Library: save drafts and record the run's outputs
  loop every 2 seconds while the run works
    Web->>Server: GET /api/instructor/runs/id
  end
  Instructor->>Web: open the panels, preview, Approve all
  Web->>Library: approve the engine, pack, settings, and game in order
```

### One AI-rival turn

A Founders round against the AI rival. Nothing reaches the student before the grounding check passes.

```mermaid
sequenceDiagram
  actor Student
  participant Game as Founders game
  participant Rival as AI rival
  participant Claude as Claude
  participant Genetics as core/genetics
  participant Grounding as Grounding check
  participant DB as SQLite
  Student->>Game: breed two colonies and predict the offspring
  Game->>Rival: the rival's turn, with the explanation it owes
  Rival->>Claude: rules and every passage of the section, cached
  loop tool use until the turn is done
    Claude->>Rival: legal_moves or get_learner_profile
    Claude->>Rival: simulate_cross
    Rival->>Genetics: run the cross
    Genetics-->>Rival: exact genotype and phenotype ratios
    Claude->>Rival: apply_move with one legal move id
    Claude->>Rival: submit_explanation with text, citations, and claims
    Rival->>Grounding: check the explanation
    Grounding-->>Rival: problems, with one retry allowed
  end
  alt the explanation passes
    Rival->>Game: the explanation
  else rejected twice, or the API fails
    Rival->>Game: the templated explanation, and a scripted move if none was made
  end
  Game->>DB: events, the explanation, its citations, the check result
  Game-->>Student: the explanation beside the cited passage
```

## Running the agents in Claude Code

Every pipeline agent is also a Claude Code skill, and **the skill holds the agent's instructions**: the API path loads each system prompt from the skill's folder (`core/pipeline/prompts.py`), so changing an agent's rules means editing one file, for both paths.

| Agent | Skill | Instructions |
|---|---|---|
| Concept mapper | `concept-mapper` | `skills/concept-mapper/prompt.md` |
| Adapter writer | `adapter-writer` | `skills/adapter-writer/prompt.md` |
| Game designer | `concept-game-mapper` (unchanged) | `skills/concept-game-mapper/SKILL.md` and `references/` |
| Game idea scout | `game-idea-scout` (unchanged) | `skills/game-idea-scout/SKILL.md` and `references/` |
| Founders pack builder | `pack-builder` | `skills/pack-builder/founders.md` |
| Generated pack builder | `pack-builder` | `skills/pack-builder/generated.md` |
| Screen builder | `screen-builder` | `skills/screen-builder/prompt.md` |
| Engine generator | `engine-generator` | `skills/engine-generator/prompt.md` |
| Instructions writer | `instructions-writer` | `skills/instructions-writer/prompt.md` |
| Engine fit judge | `engine-fit-judge` | `skills/engine-fit-judge/prompt.md` |
| Game researcher | `game-researcher` | `skills/game-researcher/prompt.md` |

Without an API key, two orchestrator skills run them: **game-pipeline** (a run: concept mapper, adapter writer, then for a new kind of game the game designer, its scout, the screen builder (when the instructor described the game) and the engine generator, or else the pack builder) and **game-research** (fit judge, researcher). Neither writes documents itself. `run-pipeline step` (the runner, rehearsing without saving) finds the next task; `core/pipeline/handoff.py` writes its prompt to a task file in `data/skill-jobs/<job>/`; the orchestrator hands it to that agent's skill in a fresh subagent, which writes the JSON document and reruns the check until its stage passes, with the problems coming back as a feedback file and the same attempt limits. The orchestrator stops for the user after the concept map, after the adapters (a person approves each one in `packs/adapters/bio2e/registry.json`), after the design, and after a new engine, and then for the **screen review**: `run-pipeline screen` plays an example game in the sandbox and serves a page that shows the screen at every move (light and dark, 1100, 900 and 640 px wide, with every action it sends checked against the legal moves). The user approves it or asks for changes, which `run-pipeline revise` sends back to the engine generator in `engine.revision.md` (at most three rounds); the revised engine is checked again like any attempt. The two design skills don't know about job folders, so the orchestrator's prompt to their subagents says where the request is and where the answer goes. `run-pipeline step --stop-after <stage>` stops once a stage passes, and the next `step` resumes after checking every earlier document again. A response a person edits after it passed is checked and kept, never handed back to its agent; if the edit fails its checks, the problems go to the person (`EDITED`, exit 4). A task goes back to its agent at most twice before the user must decide. When every document passes, `run-pipeline save` runs the normal runner, so the run, its drafts and its checks are recorded exactly as on the API, at no API cost.

What the skill flow adds around the agents:

- **Checkpoints.** `/game-pipeline` stops for you after the concept map (choose concepts), after any generated adapters (approve each in `packs/adapters/bio2e/registry.json`), after the design, and after a new engine and its screen.
- **Screen review.** Generated screens are built with the screen kit (`web/engine-host/kit.tsx`), so they look like Founders. Before saving, `run-pipeline screen <job> --serve` shows the screen at every move of an example game; `/game-pipeline` opens it in the browser, shows you screenshots, and sends the changes you ask for back to the engine generator (`run-pipeline revise`).
- **Stop and resume.** `run-pipeline step <job> --stop-after <stage>` stops once a stage passes; the next `step` checks every earlier document again before it moves on.
- **Your edits are kept.** Edit any document after it passed and `step` re-checks it and keeps it; no agent rewrites it. If your edit fails a check, the problems come back to you (`EDITED`), not to the agent.
- **Retries.** Each agent skill keeps fixing its own document until its check passes (3 attempts at most), and `run-pipeline reset` sends a problem back to the agent that owns it, at most twice per task before you decide.
- **Every fact.** Validation warns about each cited paragraph no fact quotes, and the concept mapper and adapter writer reread passages with `skills/concept-mapper/scripts/show_passages.py` and `list_adapters.py` instead of the whole task file.
- **Predictions before samples.** A generated engine grades a prediction against the exact answer before it shows any random offspring.

Two differences:

- **Research sources:** the game researcher's and the game idea scout's checks accept only sources their searches returned. In Claude Code that list is the URLs Claude Code logs from its own WebSearch calls (`research.searched.json`, `scout.searched.json`), not the API's search result blocks, so it is only as honest as that log.
- **The Founders AI rival** can't run this way: it is a live tool loop on every turn of a game. Without a key, the scripted rival plays.

See [docs.md](docs.md#claude-code-instead-of-the-api-handoffpy-serverpipeline_clipy) for the files and commands.

## Keeping this page true

`tests/test_agents_doc.py` fails when code calls Claude (`StructuredLLM.generate`, or the Anthropic client's `messages.create` or `messages.stream`) from a module that this page's table doesn't list. It also fails when an agent in the table is missing from the data-flow diagram, a diagram's `class` line names an undefined style, or a link on this page doesn't resolve. To check that the diagrams render, open this page on GitHub, or paste a block into [mermaid.live](https://mermaid.live).
