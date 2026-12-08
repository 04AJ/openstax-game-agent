# Evaluation

How we will judge whether the games help students learn. The learning goals and the CER principle are in [learning-design.md](learning-design.md).

## What we measure during play

- **Answers by topic:** every answer is logged, with what was asked and, for a wrong answer, the right one. The instructor dashboard reports each topic's mastery, its most common wrong answers (or, for calculated topics, tries to the first right answer), and its learning curve (see the [user guide](developer-docs.md#the-class-dashboard)). These are patterns in play data, not a controlled comparison.
- **CER explanations:** today checked for length only. Scoring them with the McNeill and Krajcik rubric [1] is future work.

**Biggest uncertainty:** whether play data can reliably tell well-understood concepts from poorly understood ones. LLMs also struggle with counterfactual reasoning without fine-tuning, and diagnosing why a student is wrong often relies on richer signals such as eye tracking [2].

## Future work: a crossover study

To test whether a game teaches better than ordinary practice, we plan a small crossover study across two sections, such as §12.2 and §10.2.

**Design.** Half the class plays the game for one section and does a time-matched worksheet of the same textbook questions for the other; the other half does the reverse. Everyone gets the game once, and each student is compared against themselves.

| | §12.2 | §10.2 |
|---|---|---|
| **Group A** | Game | Worksheet (control) |
| **Group B** | Worksheet (control) | Game |

For each section, half the class played the game and half did the worksheet, so the worksheet group is the control. Swapping the conditions means every student gets the game once, differences between students cancel out (each student's game result is compared with their own worksheet result), and so do differences in difficulty between the two sections.

**Tests.** A short test before the activity, right after, and again a week later. It mixes recall items built from the section's textbook facts (scored automatically) with one transfer problem on an unfamiliar example, which the game designer already writes for every game.

**CER.** The test ends with the same written claim-evidence-reasoning prompt in both conditions. Two raters score it blind on a simple 0–2 rubric each for claim, evidence, and reasoning, and we report how well the raters agree.

**Comparison.** Game vs. worksheet on:

- gain from pre-test to post-test;
- retention a week later;
- transfer;
- CER quality.

**Alongside.** Time on task and voluntary replays from the event log, as a measure of engagement.

One class is a small sample, so this is a pilot. Collecting data from real students for publication needs approval from Rice's IRB first.

## References

1. McNeill, K. L., & Krajcik, J. (2012). Supporting Grade 5–8 Students in Constructing Explanations in Science: The Claim, Evidence, and Reasoning Framework for Talk and Writing. Pearson.
2. Building a diagnostic model for misconceptions in physics education using eye tracking technology: https://journals.aps.org/prper/abstract/10.1103/ttrq-px6t
