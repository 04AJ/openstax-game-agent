# OpenStax Game Agent

An online game where undergraduate biology students apply concepts from [OpenStax Biology 2e](https://openstax.org/details/books/biology-2e) against an AI opponent that targets the concepts they find hardest.

This is a project by group **ARKX**:
Adharsh Vanchinathan, Alan Johnson, Alex Lyon, and Xinghe Chen.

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

## The pipeline

This repo is the pipeline that turns an OpenStax section into a game. It runs as a chain of Claude skills, and every step writes a file that a teacher can review or edit before the next step runs.

```
section → extract → concept map → adapters → game design → game
```

| Step | Done by | Writes |
|---|---|---|
| Extract the section's text, keeping each passage's ID | `skills/openstax-section-extractor/scripts/extract.py` | `content/extracted/bio2e-<sec>.json` |
| Map what the section teaches | the `concept-mapper` skill | `packs/concepts/bio2e-<sec>.concepts.json` |
| Write a calculator for each calculation concept | the `adapter-writer` skill | `packs/adapters/bio2e/` |
| Choose a game mechanic that needs the concept | the `concept-game-mapper` skill (with `game-idea-scout` when nothing fits) | `packs/designs/<id>.design.json` |
| Build the game, as a web game or a desktop (Electron) app, whichever you choose | the `game-builder` skill | `games/<id>/` |

The `game-pack-pipeline` skill runs all of these in order, pausing for review after the concept map, the adapters and the design.

### How answers stay correct

The LLM never writes an answer key.
- **Calculations come from adapters:** small Python functions that a skill writes. An adapter is accepted only if it reproduces every result the book itself states for that concept, and a person must approve it before students see it.
- **Everything else comes from facts:** claims paired with an exact quote, which must appear word for word in the cited passage.
- **Games don't compute anything:** they get answers, chance outcomes and book text through a game SDK.

`core/` holds the hand-written checks that enforce this. One command validates any pipeline file:

```bash
.venv/Scripts/validate-pack packs/concepts/bio2e-12-2.concepts.json   # also: an adapter registry, a design, or a game.json
```

### Setup

Python 3.11 or newer. From the repository root:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"   # macOS/Linux: .venv/bin/python
.venv/Scripts/python -m pytest
```

To run the pipeline, open the repo in Claude Code and ask it to use the `game-pack-pipeline` skill on a section, for example "turn Biology 2e section 12.2 into a game".

### Status

- **Built:** the extractor, the four new skills, Xinghe's two design skills, and the checks in `core/`. §12.2 has a hand-built concept map that serves as the golden example.
- **Not built yet:** the game SDK and the server behind it. Until they exist, generated games pass validation but can't be played.
- **Not tried yet:** a full run of the pipeline on a new section.

The earlier hand-built prototype, **Founders** (a hex-settling breeding game on §12.2), is kept on the [`archive-founders`](https://github.com/04AJ/openstax-game-agent/tree/archive-founders) branch.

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
