# Learning design

Who the games are for, the learning-science principle behind them, and how we keep the science right. For how this is evaluated, see [evaluation.md](evaluation.md).

## Learning goals

- **Learners:** undergraduate biology students using [OpenStax Biology 2e](https://openstax.org/details/books/biology-2e).
- **Goal:** help students build conceptual understanding, see where their reasoning goes wrong, and apply concepts to new situations.

The games support an existing course instead of replacing the instructor. An instructor turns a textbook section into a game, reviews it, and approves it; students then play it for practice. Every turn asks students to apply a Biology 2e concept against a scripted rival. An instructor can point a game at chosen concepts (a settings preset's concept focus); a rival that adapts to each student's weakest concepts is future work.

## Learning science principle: claim, evidence, reasoning

We measure critical thinking with the Claim, Evidence, Reasoning (CER) framework [5]. Students make a claim, back it with evidence, and use reasoning to connect the two. CER is specific to science and has published scoring rubrics, so it is the closest fit to Biology 2e as a text. In the game it works as a loop:

1. **Practice:** when students answer (every answer, or only the harder questions, as each game decides), they can explain their answer in CER form. The rival's cited Biology 2e passages give them evidence they can check.
2. **Analyze:** a learner model scores each claim, evidence, and reasoning with the CER rubric, and tracks rubric scores and wrong answers for each concept.
3. **Adapt:** the rival's next challenges target the weakest concepts and CER parts [4].

**Built so far:** practice. CER is optional, required, or off per game, and checked for length. Every answer is logged in SQLite, with what was asked and, for a wrong answer, the right one, and the instructor dashboard reads this log (see the [user guide](developer-docs.md#the-class-dashboard)). Rubric scoring (analyze) is the next step, and a rival that adapts to it comes after; today the rival is scripted and plays the same for every student.

We don't label wrong answers with misconceptions: wrong ideas vary by school, the textbook rarely states them, and an invented one could mislead a student.

## Scientific accuracy

A game can only show students where they went wrong if it is correct itself. Building on retrieval-augmented tutors [2] and chain-of-verification [1], we keep the LLM out of the answers entirely:

- Every answer is a textbook fact, stored with a word-for-word quote that is checked against its passage, or the result of a deterministic calculator (such as a Punnett square) that is checked against what the textbook states.
- Claude helps build a game (its concept map, rules, screen, and content), and a deterministic check tests everything it writes against the section's passages before anything is saved. No LLM runs while students play.
- The rival's explanations are templates that quote the textbook word for word and cite the passage by its ID. Before a student sees one, a deterministic check confirms every citation, every claimed fact or result, and every number against the textbook, and an engine is only saved if every explanation in its simulated games passes.

[Agents and data flow](agents.md) lists every place Claude is called and what checks it.

## Integration

The games connect to the class's Biology 2e unit through the class orchestrator, so other teams' tools can reuse the learner data they produce.

## References

1. RAG-CoVe for learning: https://dl.acm.org/doi/full/10.1145/3816713.3818221
2. A Retrieval-Augmented Generative AI Tutor for Sustainable Pathology Education in Resource-Constrained Higher Education: https://ieeexplore.ieee.org/document/11682109
3. Building a diagnostic model for misconceptions in physics education using eye tracking technology: https://journals.aps.org/prper/abstract/10.1103/ttrq-px6t
4. Capture-Calibrate-Coach: A Graph-Based Framework for Knowledge Monitoring Estimation and Adaptive Feedback: https://dl.acm.org/doi/abs/10.1007/978-3-032-29755-6_2
5. McNeill, K. L., & Krajcik, J. (2012). Supporting Grade 5–8 Students in Constructing Explanations in Science: The Claim, Evidence, and Reasoning Framework for Talk and Writing. Pearson.
