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

## Learning goals

- **Learners:** Undergraduate biology students using OpenStax Biology 2e.
- **Goal:** Help students build conceptual understanding, recognize their misconceptions, and apply concepts to new situations.

The game supports an existing course instead of replacing the instructor. Students play turns that require them to apply Biology 2e concepts, and the AI opponent shifts its play toward the concepts each student finds hardest.

## Learning science principle

We measure critical thinking with the Claim, Evidence, Reasoning (CER) framework [5]. Students make a claim, back it with evidence, and use reasoning to connect the two. CER is specific to science and has published scoring rubrics, so it is the closest fit to Biology 2e as a text. In the game, this works as a loop:

1. **Practice:** Each time students answer (in Founders, each time they breed), they can explain their answer in CER form. The opponent's cited Biology 2e passages give them evidence they can check.
2. **Analyze:** A learner model scores each claim, evidence, and reasoning with the CER rubric, and tracks rubric scores and misconceptions for each concept.
3. **Adapt:** The opponent's next challenges target the weakest concepts and CER parts [4].

Built so far: CER is optional, required, or off per game, and checked for length; every prediction and misconception is logged in SQLite as the start of the learner model. Rubric scoring is the next step.

## Scientific accuracy

The game can only diagnose misconceptions if the AI opponent is correct itself. Building on retrieval-augmented tutors [2] and chain-of-verification [1], we keep the LLM out of the answers entirely:

- Every answer is a textbook fact, stored with a word-for-word quote that is checked against its passage, or the result of a deterministic calculator (such as a Punnett square) that is checked against what the textbook states.
- The opponent's prompt holds the whole section, each passage tagged with its ID, so there is nothing to retrieve.
- Before a student sees an explanation, a deterministic check confirms every citation, every claimed fact or result, and every number against the textbook. If it fails twice, the student sees a template that quotes the textbook instead.

## Integration

The game connects to the class's Biology 2e unit through the class orchestrator, so other teams' tools can reuse the learner data it produces.

## Evaluation

- **Measures:**
  - Misconceptions recorded during play.
  - CER explanations scored with the McNeill and Krajcik rubric [5], compared against students who study the unmodified chapter.
- **Biggest uncertainty:** Whether the learner model can reliably tell well-understood concepts from poorly understood ones. LLMs also struggle with counterfactual reasoning without fine-tuning, and misconception diagnosis often relies on richer signals such as eye tracking [3].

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

Then open http://127.0.0.1:8000. The server checks the game content before it starts, and it records every move in `data/founders.sqlite`.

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

Then open http://127.0.0.1:8000. On Windows, run the Docker commands in a WSL terminal with Docker Desktop's WSL integration on.

#### Adding your Anthropic API key

Without a key, the container runs the game with the scripted rival only, and the pipeline is off. To turn on the AI rival and game generation:

1. Get a key from the [Claude Console](https://console.anthropic.com/settings/keys) (API keys).
2. In the repository root, copy the template:

   ```bash
   cp .env.example .env
   ```

3. Open `.env` and paste the key after `ANTHROPIC_API_KEY=`, with no quotes or spaces.
4. Restart the container so it reads the key:

   ```bash
   docker compose up -d --force-recreate
   ```

5. Check: at http://127.0.0.1:8000 the **✨ AI (Claude)** toggle is no longer greyed out.

`.env` is gitignored and left out of the image, so the key stays on your machine; never put it in `.env.example`, which is committed. Instead of a file, you can `export ANTHROPIC_API_KEY=...` in the shell that runs `docker compose`; that wins over `.env`. The container can't use an `ant auth login` profile.

#### Your data

The library, pipeline runs, and the event log are kept in the `founders-data` volume, so they survive restarts (a game in progress does not: games in play live in the server's memory); `docker compose down -v` deletes them.

The same credentials let instructors build new games at http://127.0.0.1:8000/instructor (see the [user guide](docs/user-guide.md#for-instructors)). Settings and development commands are in the [developer documentation](docs/docs.md#setup-and-commands).

### How to play

A four-card **❓ How to play** walkthrough opens the first time; reopen it from the top bar.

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
