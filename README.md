# OpenStax Game Agent

An online game where undergraduate biology students apply concepts from [OpenStax Biology 2e](https://openstax.org/details/books/biology-2e) against an AI opponent that targets the concepts they find hardest.

This is a project by group **ARKX**:
Adharsh Vanchinathan, Alan Johnson, and Xinghe Chen.

## Learning goals

- **Learners:** Undergraduate biology students using OpenStax Biology 2e.
- **Goal:** Help students build conceptual understanding, recognize their misconceptions, and apply concepts to new situations.

The game supports an existing course instead of replacing the instructor. Students play turns that require them to apply Biology 2e concepts, and the AI opponent shifts its play toward the concepts each student finds hardest.

## Learning science principle

We measure critical thinking with the Claim, Evidence, Reasoning (CER) framework [5]. Students make a claim, back it with evidence, and use reasoning to connect the two. CER is specific to science and has published scoring rubrics, so it is the closest fit to Biology 2e as a text. In the game, this works as a loop:

1. **Practice:** Each time students breed, they predict the offspring and explain the prediction in CER form. The opponent's cited Biology 2e passages give them evidence they can check.
2. **Analyze:** A learner model scores each claim, evidence, and reasoning with the CER rubric, and tracks rubric scores and misconceptions for each concept.
3. **Adapt:** The opponent's next challenges target the weakest concepts and CER parts [4].

## Scientific accuracy

The game can only diagnose misconceptions if the AI opponent is correct itself. Building on earlier retrieval-augmented tutors [2], the opponent uses **RAG-CoVe** (Retrieval-Augmented Generation with Chain-of-Verification) [1], which checks each claim against the textbook. The opponent's content is limited to what the textbook can verify.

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

Optional settings: `FOUNDERS_LLM_MODEL` (default `claude-opus-5-5`), `FOUNDERS_LLM_EFFORT` (default `low`, which keeps rounds quick), and `FOUNDERS_LLM=0` to turn the AI rival off. `GET /api/grounding` reports how often Claude's explanations passed the textbook check.

To work on the web client, run the server command above in one terminal and `npm run dev` in `web/` in another. Then open the address Vite prints, usually http://localhost:5173. Vite forwards API calls to the server.

### How to play

1. **Pick two colonies with the same trait** from **Your colonies**. Animals that look the same can have different genotypes.
2. **Choose a hex to settle.** Use the dropdown, or click a highlighted hex on the map. Each habitat needs one particular trait.
3. **Make your prediction:** the genotypes you think the parents have, then the offspring ratio. For eye color, which is X-linked, you predict daughters and sons separately.
4. **Optionally explain your thinking** as a claim, evidence and reasoning, for a bonus.
5. **Breed.** If the offspring has the trait the habitat needs, it settles the hex and starts producing supplies. If not, it joins your harbor as a new breeding colony.
6. **Read the opponent's explanation.** Click a passage ID to read the textbook text it cites. A badge shows who wrote it: **✨ Claude · textbook-checked**, **📜 Scripted**, or **↩ Template** (Claude's version failed the check, so the template is shown instead).

Your other actions are a **test cross**, which reveals a hidden genotype; **recruiting** a wild animal with a known genotype; and **passing**. Every few rounds the opponent offers a trade. Be careful, because the animals it offers may hide recessive alleles. The game lasts 16 rounds. Your score is your supplies plus 2 points for each colony that is producing.

### Tests

```bash
.venv/Scripts/python -m pytest                 # genetics, validation, game rules, LLM opponent (fake client), and API
.venv/Scripts/validate-pack packs/concepts/bio2e-12-2.concepts.json packs/founders/bio2e-12-2.json
```

## Next steps

- Make the approach efficient enough to run on smaller models, for better accessibility.
- Test with more diverse student groups.
- Connect to the class orchestrator by Week 10 so game components can be reused in other teams' activities.

## References

1. RAG-CoVe for learning: https://dl.acm.org/doi/full/10.1145/3816713.3818221
2. A Retrieval-Augmented Generative AI Tutor for Sustainable Pathology Education in Resource-Constrained Higher Education: https://ieeexplore.ieee.org/document/11682109
3. Building a diagnostic model for misconceptions in physics education using eye tracking technology: https://journals.aps.org/prper/abstract/10.1103/ttrq-px6t
4. Capture-Calibrate-Coach: A Graph-Based Framework for Knowledge Monitoring Estimation and Adaptive Feedback: https://dl.acm.org/doi/abs/10.1007/978-3-032-29755-6_2
5. McNeill, K. L., & Krajcik, J. (2012). Supporting Grade 5–8 Students in Constructing Explanations in Science: The Claim, Evidence, and Reasoning Framework for Talk and Writing. Pearson.
