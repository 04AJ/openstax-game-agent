# OpenStax Game Agent

An online game framework where undergraduate biology students apply concepts from [OpenStax Biology 2e](https://openstax.org/details/books/biology-2e) against an AI opponent. Instructors turn any textbook section into a game, review it, and approve it; every answer comes from the textbook or a deterministic calculator, never from the AI. Founders (§12.2) is the first game.

This is a project by group **ARKX**:
Alexander Lyon, Ramadharsh Vanchinathan, Alan Johnson, and Xinghe Chen.

## Documentation

- [User guide](docs/user-guide.md): playing the games (including each turn of Founders), and the instructor pages for building, approving, and following the class.
- [Agents and data flow](docs/agents.md): every place Claude is called, what checks it, and running the agents in Claude Code.
- [Developer documentation](docs/docs.md): how the framework is built, every API endpoint, settings, and the tests.
- [Adding an engine](docs/add-an-engine.md): writing a new kind of game by hand.
- [Learning design](docs/learning-design.md): learning goals, the claim-evidence-reasoning principle, scientific accuracy, and references.
- [Evaluation](docs/evaluation.md): what we measure, and the planned crossover study.
- [Next steps](docs/next-steps.md)

## How a game is made

A game is made in one of two ways. Both use the same agents and the same checks, and end the same way: drafts in the library that a person previews and approves on the instructor pages. Each agent's instructions live in its skill folder (`skills/<agent>/prompt.md`), and both ways read them from there.

### On the server, with an API key

An instructor fills in the **Generate** page. The server calls Claude through the API for each document and checks it, sending any problems back for up to two retries.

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
  V1 -- "a new kind of game" --> GD["Game designer: concept-game-mapper"] --> VD{{"validate_design"}}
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

Purple boxes are Claude API calls; green hexagons are deterministic checks. [Agents and data flow](docs/agents.md) describes each one.

### In Claude Code, with skills (no API key)

The same stages run as a flow of skills. `/game-research` drives the choice of a kind of game, and `/game-pipeline` drives the run. Each document is written by its agent skill in a fresh subagent, and `run-pipeline` runs the server's own checks on it, then saves the run where the instructor pages see it.

```mermaid
flowchart TB
  YOU(["You, in Claude Code"])
  subgraph GR["/game-research: which game?"]
    direction LR
    FIT["engine-fit-judge"] -. "nothing fits" .-> RES["game-researcher"]
  end
  subgraph GP["/game-pipeline: build it"]
    CM["concept-mapper"]
    AW["adapter-writer"]
    GD["concept-game-mapper<br/>+ game-idea-scout"]
    EG["engine-generator"]
    PB["pack-builder"]
  end
  YOU --> GR --> CM
  CM -. "a calculation no calculator offers" .-> AW
  CM -- "a new kind of game" --> GD --> EG
  CM -- "an existing engine" --> PB
  EG --> SAVE[("Library drafts")]
  PB --> SAVE
  SAVE --> OK(["Instructor approves"]) --> S(["Students play"])

  classDef agent fill:#ece3ff,stroke:#6b4fbb,color:#24164d
  class FIT,RES,CM,AW,GD,EG,PB agent
```

Each purple box is an agent skill, run in its own subagent; the two outlines are the orchestrator skills that drive them. `/game-pipeline` stops for you after the concept map, any adapters, the design, and a new engine's screen. See [Running the agents in Claude Code](docs/agents.md#running-the-agents-in-claude-code).

## Running the game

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

Then open http://127.0.0.1:8000 to play, or http://127.0.0.1:8000/instructor for the instructor pages. Every move is recorded in `data/game-agent.sqlite`.

To enable Claude (the AI rival and generating games on the server), set `ANTHROPIC_API_KEY` or run `ant auth login` before starting the server. Without it, everything else works with the scripted rival.

```bash
export ANTHROPIC_API_KEY=sk-ant-...             # PowerShell: $env:ANTHROPIC_API_KEY = "sk-ant-..."
.venv/Scripts/python -m uvicorn server.main:app
```

### See the dashboard with a simulated class

The instructor dashboard needs students' play. To show it before anyone has played, fill a separate demo database with a simulated class, then start the server on it. It uses the same games but never touches your real data.

```bash
.venv/Scripts/demo-class --reset          # about 60 simulated games into data/demo.sqlite (a few minutes)
.venv/Scripts/python -m server.demo       # the server on the demo database
```

Then open http://127.0.0.1:8001/instructor/dashboard. The normal server (port 8000) and the demo server (port 8001) can run at the same time. Stop the demo server before running `demo-class --reset` again. See [the class dashboard](docs/user-guide.md#the-class-dashboard) for what the page shows.

### Or run it in Docker

```bash
docker compose up --build
```

Then open http://127.0.0.1:8000. Set `ANTHROPIC_API_KEY` in your shell (or in a `.env` file next to `docker-compose.yml`) first to enable Claude. The library, pipeline runs, and the event log are kept in the `founders-data` volume; `docker compose down -v` deletes them. On Windows, run the command in a WSL terminal with Docker Desktop's WSL integration on.

### Generating games without an API key

Open the repository in Claude Code and run `/game-pipeline` (or `/game-research` first, to find the best kind of game). For example:

```
/game-pipeline Make a new kind of game for section 12.2 called "Allele Trail". Gameplay: ...
/game-pipeline Make a Founders game for section 12.2 called "Island Founders"
```

The finished run appears on the instructor **Runs** page to preview and approve.

Settings, development commands, and the tests are in the [developer documentation](docs/docs.md#setup-and-commands).
