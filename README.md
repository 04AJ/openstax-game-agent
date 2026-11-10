# OpenStax Game Agent

An online game where undergraduate biology students apply concepts from [OpenStax Biology 2e](https://openstax.org/details/books/biology-2e) against an AI opponent that targets the concepts they find hardest.

This is a project by group **ARKX**:
Adharsh Vanchinathan, Alan Johnson, and Xinghe Chen.

## Documentation

- [User guide](docs/user-guide.md): playing the games, and the instructor pages for building, previewing, and approving them.
- [Developer documentation](docs/docs.md): how the framework is built, every API endpoint, and the tests.
- [Adding an engine](docs/add-an-engine.md): writing a new kind of game by hand.
- [Agents and data flow](docs/agents.md): every place Claude is called, what checks it, and a diagram of how a textbook section becomes a game.

## The framework

Any section of Biology 2e can become a game. Instructors pick a section, chapter, or unit; the server ranks the existing kinds of game (engines) for it, or researches and writes a new one; Claude maps the section to textbook facts and builds the game's content; and automatic checks confirm everything against the textbook before an instructor previews and approves it. Founders (§12.2) is the first game; Cycle Sprint (§10.2) is a reference engine built on facts alone.

## How a game is made

A game is made in one of two ways. Both use the same agents and the same checks, and end the same way: drafts in the library that a person previews and approves on the instructor pages. Each agent's instructions live in its skill folder (`skills/<agent>/prompt.md`), and both ways read them from there.

### On the server, with an API key

An instructor fills in the **Generate** page. The server's runner (`core/pipeline/runner.py`) calls Claude through the API for each document and checks it, sending any problems back for up to two retries.

```mermaid
flowchart TB
  I(["Instructor: Generate page"]) --> RANK{{"Rank engines: free pre-score"}}
  RANK -. "Claude judges the fit" .-> FIT["Engine fit judge"]
  RANK -. "nothing fits" .-> RES["Game researcher, with web search"] -. "a brief the instructor approves" .-> REQ
  RANK --> REQ[/"Run request: section, concepts, engine, title"/]
  REQ --> EX["Extract the section"] --> CM["Concept mapper"] --> V1{{"validate_concepts"}}
  V1 -- "problems, up to 2 retries" --> CM
  V1 -. "a calculation no calculator offers" .-> AW["Adapter writer"] --> VA{{"Adapter gate: every textbook check"}}
  VA -- "problems" --> AW
  VA -. "passes: unapproved until a person approves it" .-> ADP[("packs/adapters")]
  V1 -- "a new kind of game" --> GD["Game designer: Xinghe's concept-game-mapper"] --> VD{{"validate_design"}}
  VD -- "problems" --> GD
  GD -. "no pool card fits" .-> SC["Game idea scout, with web search"] -. "cards" .-> GD
  VD -- "the design's levels become the brief" --> EG["Engine generator"] --> V2{{"Sandbox gates and screen build"}}
  V2 -- "problems" --> EG
  V1 -- "an existing engine" --> PB["Pack builder"] --> V3{{"validate_pack or the engine's gates"}}
  V3 -- "problems" --> PB
  V2 -- "passes" --> SAVE[("Library drafts and a run")]
  V3 -- "passes" --> SAVE
  SAVE --> OK(["Instructor: preview, then Approve all"]) --> S(["Students play"])

  classDef agent fill:#ece3ff,stroke:#6b4fbb,color:#24164d
  classDef check fill:#dcf3e5,stroke:#2f8a57,color:#123d25
  class FIT,RES,CM,AW,GD,SC,EG,PB agent
  class RANK,V1,VA,VD,V2,V3 check
```

Purple boxes are Claude API calls; green hexagons are deterministic checks. When a concept's answers are a calculation no calculator offers (a dihybrid cross, say), the concept mapper marks it `needs_adapter` with the results the book states; the adapter writer's Python adapter is kept only if it reproduces every one of them, and students never get it until a person approves it in `packs/adapters/bio2e/registry.json`. A new kind of game is designed before it is written: Xinghe's concept-game-mapper picks a mechanic from its pool of simple, well-reviewed games whose recurring decision needs the concept (its game-idea-scout searches for more when none fits), audits the shortcuts, and plans levels that each unlock only on mastery evidence; the engine generator builds to that design.

### In Claude Code, with skills (no API key)

The same stages, in the same order, run as a flow of skills. Two orchestrator skills only coordinate: `/game-research` drives the choice of a kind of game, and `/game-pipeline` drives the run. Each document is written by its agent skill in a fresh subagent, and `run-pipeline` (`server/pipeline_cli.py`) runs the server's own checks on it, then saves the run where the instructor pages see it. The only additions are the checkpoints where `/game-pipeline` stops for you.

```mermaid
flowchart TB
  I(["You, in Claude Code"])
  subgraph GR["/game-research (orchestrator)"]
    RANK{{"run-pipeline rank: free pre-score"}}
    FIT["engine-fit-judge skill"]
    RES["game-researcher skill, with WebSearch"]
  end
  subgraph GP["/game-pipeline (orchestrator)"]
    REQ[/"run-pipeline new: section, concepts, engine, title"/]
    EX["Extract the section"]
    CM["concept-mapper skill"]
    V1{{"validate_concepts"}}
    C1(["Checkpoint: you choose concepts"])
    AW["adapter-writer skill"]
    VA{{"Adapter gate"}}
    CA(["Checkpoint: adapters to approve"])
    GD["concept-game-mapper skill (Xinghe's)"]
    SC["game-idea-scout skill (Xinghe's)"]
    VD{{"validate_design"}}
    CD(["Checkpoint: you review the design"])
    EG["engine-generator skill"]
    V2{{"Sandbox gates and screen build"}}
    C2(["Checkpoint: you review the engine and its screen"])
    PB["pack-builder skill"]
    V3{{"validate_pack or the engine's gates"}}
    SAVE[("run-pipeline save: library drafts and a run")]
  end
  I --> RANK
  RANK -. "judge the fit" .-> FIT
  RANK -. "nothing fits" .-> RES -. "a brief you pick" .-> REQ
  RANK --> REQ
  REQ --> EX --> CM --> V1
  V1 -- "problems, up to 2 retries" --> CM
  V1 -- "passes" --> C1
  C1 -. "needs_adapter" .-> AW --> VA
  VA -- "problems" --> AW
  VA -- "passes" --> CA
  C1 -- "a new kind of game" --> GD --> VD
  VD -- "problems" --> GD
  GD -. "no pool card fits" .-> SC -. "cards" .-> GD
  VD -- "passes" --> CD --> EG --> V2
  V2 -- "problems" --> EG
  V2 -- "passes" --> C2 --> SAVE
  C1 -- "an existing engine" --> PB --> V3
  V3 -- "problems" --> PB
  V3 -- "passes" --> SAVE
  SAVE --> OK(["Instructor: preview, then Approve all"]) --> S(["Students play"])

  classDef agent fill:#ece3ff,stroke:#6b4fbb,color:#24164d
  classDef check fill:#dcf3e5,stroke:#2f8a57,color:#123d25
  classDef stop fill:#fff3cc,stroke:#c08a00,color:#4a3600
  class FIT,RES,CM,AW,GD,SC,EG,PB agent
  class RANK,V1,VA,VD,V2,V3 check
  class C1,CA,CD,C2 stop
```

It is the server diagram with three differences: each purple box is an **agent skill** run in its own subagent instead of an API call; the outlines show which **orchestrator skill** drives each part; and the yellow **checkpoints** are where `/game-pipeline` stops for you. The green checks are the same code as on the server, run by `run-pipeline step`. Each agent skill keeps fixing its own document until its check passes (3 attempts at most), and `run-pipeline reset` sends a problem back to the agent that owns it, at most twice per task before you decide. See [Running the agents in Claude Code](docs/agents.md#running-the-agents-in-claude-code).

What the skill flow adds around the agents:

- **Checkpoints.** `/game-pipeline` stops for you after the concept map (choose concepts), after any generated adapters (approve each in `packs/adapters/bio2e/registry.json`), after the design, and after a new engine and its screen.
- **Screen review.** Generated screens are built with the screen kit (`web/engine-host/kit.tsx`), so they look like Founders. Before saving, `run-pipeline screen <job> --serve` shows the screen at every move of an example game; `/game-pipeline` opens it in the browser, shows you screenshots, and sends the changes you ask for back to the engine generator (`run-pipeline revise`).
- **Stop and resume.** `run-pipeline step <job> --stop-after <stage>` stops once a stage passes; the next `step` checks every earlier document again before it moves on.
- **Your edits are kept.** Edit any document after it passed and `step` re-checks it and keeps it; no agent rewrites it. If your edit fails a check, the problems come back to you (`EDITED`), not to the agent.
- **Every fact.** Validation warns about each cited paragraph no fact quotes, and the concept mapper and adapter writer reread passages with `skills/concept-mapper/scripts/show_passages.py` and `list_adapters.py` instead of the whole task file.
- **Predictions before samples.** A generated engine grades a prediction against the exact answer before it shows any random offspring.

## Learning goals

- **Learners:** Undergraduate biology students using OpenStax Biology 2e.
- **Goal:** Help students build conceptual understanding, see where their reasoning goes wrong, and apply concepts to new situations.

The game supports an existing course instead of replacing the instructor. Students play turns that require them to apply Biology 2e concepts, and the AI opponent shifts its play toward the concepts each student finds hardest.

## Learning science principle

We measure critical thinking with the Claim, Evidence, Reasoning (CER) framework [5]. Students make a claim, back it with evidence, and use reasoning to connect the two. CER is specific to science and has published scoring rubrics, so it is the closest fit to Biology 2e as a text. In the game, this works as a loop:

1. **Practice:** Each time students answer (in Founders, each time they breed), they can explain their answer in CER form. The opponent's cited Biology 2e passages give them evidence they can check.
2. **Analyze:** A learner model scores each claim, evidence, and reasoning with the CER rubric, and tracks rubric scores and wrong predictions for each concept.
3. **Adapt:** The opponent's next challenges target the weakest concepts and CER parts [4].

Built so far: CER is optional, required, or off per game, and checked for length; every prediction, with which part was wrong (the parents' genotypes or the Punnett square), is logged in SQLite as the start of the learner model. We don't label wrong answers with misconceptions: wrong ideas vary by school, the textbook rarely states them, and an invented one could mislead a student. Rubric scoring is the next step.

## Scientific accuracy

The game can only show students where they went wrong if the AI opponent is correct itself. Building on retrieval-augmented tutors [2] and chain-of-verification [1], we keep the LLM out of the answers entirely:

- Every answer is a textbook fact, stored with a word-for-word quote that is checked against its passage, or the result of a deterministic calculator (such as a Punnett square) that is checked against what the textbook states.
- The opponent's prompt holds the whole section, each passage tagged with its ID, so there is nothing to retrieve.
- Before a student sees an explanation, a deterministic check confirms every citation, every claimed fact or result, and every number against the textbook. If it fails twice, the student sees a template that quotes the textbook instead.

## Integration

The game connects to the class's Biology 2e unit through the class orchestrator, so other teams' tools can reuse the learner data it produces.

## Evaluation

- **Measures:**
  - Wrong predictions recorded during play, by concept.
  - CER explanations scored with the McNeill and Krajcik rubric [5], compared against students who study the unmodified chapter.
- **Biggest uncertainty:** Whether the learner model can reliably tell well-understood concepts from poorly understood ones. LLMs also struggle with counterfactual reasoning without fine-tuning, and diagnosing why a student is wrong often relies on richer signals such as eye tracking [3].

## Founders prototype

Founders is our first game. It is built on Biology 2e §12.2 (Characteristics and Traits). You and an AI opponent settle an island hex by hex. To settle a new hex, you breed two of your colonies, and you have to predict the offspring first. The opponent explains every cross and cites the textbook passage behind it. You can play against Claude (the AI rival) or a scripted rival, and switch between them at any time with the **Rival** toggle in the top bar. If Claude is unavailable or its explanation fails the textbook check, the scripted rival steps in automatically.

### Requirements

- Python 3.11 or newer
- Node.js 18 or newer, with npm

### Setup

Run these once from the repository root. They create a virtual environment, install the Python packages, and build the web client.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # macOS/Linux: .venv/bin/python
cd web
npm install
npm run build
cd ..
```

### Run the game

```bash
.venv/Scripts/python -m uvicorn server.main:app   # macOS/Linux: .venv/bin/python
```

Then open http://127.0.0.1:8000. The server checks the game content before it starts, and it records every move in `data/game-agent.sqlite` (an existing `data/founders.sqlite` keeps being used; settings are in the [developer documentation](docs/docs.md#environment-variables)).

To play against Claude, give the server Anthropic credentials before you start it: set `ANTHROPIC_API_KEY`, or run `ant auth login`. Without credentials, the game still works, but the **✨ AI (Claude)** toggle stays greyed out. Hover over it to see why.

```bash
export ANTHROPIC_API_KEY=sk-ant-...             # PowerShell: $env:ANTHROPIC_API_KEY = "sk-ant-..."
.venv/Scripts/python -m uvicorn server.main:app
```

### Or run it in Docker

With Docker installed, one command builds and starts everything (Python, the built web client, and the Node.js that engine generation needs). No virtual environment or npm install is needed:

```bash
docker compose up --build
```

Then open http://127.0.0.1:8000. Set `ANTHROPIC_API_KEY` in your shell (or in a `.env` file next to `docker-compose.yml`) first to enable Claude. The library, pipeline runs, and the event log are kept in the `founders-data` volume, so they survive restarts (a game in progress does not: games in play live in the server's memory); `docker compose down -v` deletes them. On Windows, run the command in a WSL terminal with Docker Desktop's WSL integration on.

The same credentials let instructors build new games at http://127.0.0.1:8000/instructor (see the [user guide](docs/user-guide.md#for-instructors)). Settings and development commands are in the [developer documentation](docs/docs.md#setup-and-commands).

### Generating games without an API key

Open the repository in Claude Code and run `/game-pipeline` (or `/game-research` first, to find the best kind of game). Claude Code writes each document the pipeline needs, the same checks run on it, and the finished run appears on the instructor **Runs** page to preview and approve. For example:

```
/game-pipeline Make a new kind of game for section 12.2 called "Allele Trail". Gameplay: ...
/game-pipeline Make a Founders game for section 12.2 called "Island Founders"
```

The orchestrator stops at each checkpoint (concepts, adapters, design, engine, screen) for your choice. `.venv/Scripts/run-pipeline` underneath has the same steps by hand: `new`, `step`, `concepts`, `adapters`, `design`, `screen`, `revise`, `reset`, `save`. A run that needs a generated adapter can be saved, but its game can't be approved until a person sets `"approved": true` for the adapter. See [Running the agents in Claude Code](docs/agents.md#running-the-agents-in-claude-code).

### How to play

A three-card **❓ How to play** walkthrough (the goal and the controls) opens the first time; reopen it from the top bar. While you play, a 💡 tip explains each move the first time you make it.

1. **Pick two colonies with the same trait** from **Your colonies**. The breeding lab opens. Animals that look the same can have different genotypes.
2. **Guess each parent's genotype.**
3. **Fill in the Punnett square:** tap each box and choose what that offspring looks like. The game counts your boxes into your predicted ratio; adjust it with − / + if you think differently. For eye color, which is X-linked, you predict daughters and sons separately.
4. **Choose where to settle:** click a glowing hex on the map, or pick one in the list. Each habitat accepts only one look.
5. **Optionally explain your thinking** as a claim, evidence and reasoning, for a bonus.
6. **Press 🧬 Breed and settle.** If the offspring has the look the habitat needs, it settles the hex and starts producing supplies. If not, it joins your harbor as a new breeding colony.
7. **Read the opponent's explanation.** Click a passage ID to read the textbook text it cites. A badge shows who wrote it: **✨ Claude · textbook-checked**, **📜 Scripted**, or **↩ Template** (Claude's version failed the check, so the template is shown instead).

Habitats come in three tiers. Settling more hexes unlocks the next tier's habitats and recruits; the top bar shows how many more you need.

Your other actions are a **test cross**, which reveals a hidden genotype; **recruiting** a certified breeder with a known genotype; and **passing**. Every few rounds the opponent offers a trade. Be careful, because the animals it offers may hide recessive alleles. The game lasts 16 rounds. Your score is your supplies plus 2 points for each colony that is producing.

### Tests

```bash
.venv/Scripts/python -m pytest                 # every suite; Claude is replaced by fake clients
.venv/Scripts/validate-pack packs/concepts/bio2e-12-2.concepts.json packs/founders/bio2e-12-2.json
```

## Next steps

- Score CER with the rubric, and let the learner model steer the opponent.
- Make the approach efficient enough to run on smaller models, for better accessibility.
- Test with more diverse student groups.
- Connect to the class orchestrator by Week 10 so game components can be reused in other teams' activities.

## References

1. RAG-CoVe for learning: https://dl.acm.org/doi/full/10.1145/3816713.3818221
2. A Retrieval-Augmented Generative AI Tutor for Sustainable Pathology Education in Resource-Constrained Higher Education: https://ieeexplore.ieee.org/document/11682109
3. Building a diagnostic model for misconceptions in physics education using eye tracking technology: https://journals.aps.org/prper/abstract/10.1103/ttrq-px6t
4. Capture-Calibrate-Coach: A Graph-Based Framework for Knowledge Monitoring Estimation and Adaptive Feedback: https://dl.acm.org/doi/abs/10.1007/978-3-032-29755-6_2
5. McNeill, K. L., & Krajcik, J. (2012). Supporting Grade 5–8 Students in Constructing Explanations in Science: The Claim, Evidence, and Reasoning Framework for Talk and Writing. Pearson.
