# Worked fallback: choosing an informative experiment

This is a same-agent desk walkthrough using the drafted contracts. It is not an independent forward-test or a playtest.

## Initial objective and no-fit decision

Objective: given two explicit hypotheses, choose a test on which their predictions differ, interpret the result, and predict a fresh case. Audience assumption: first-year undergraduates; activity target: 10–15 minutes; board or digital acceptable. This is an experimental-reasoning objective, not a general claim that playing puzzles teaches the scientific method.

The initial pool had 16 references. Hexcells permits deduction from supplied constraints, but does not supply the needed choice of a new discriminating experiment. Baba Is You changes known rules; that differs from testing competing explanations of an unknown rule. The breeding demo offers samples, but its ordinary target-success condition does not require informative experimental choice. None received both structural-fit and necessity scores of 2 for this precise objective.

The mapper's packet was therefore:

~~~json
{
  "status": "needs_scout",
  "objective": "Choose and interpret a test that distinguishes two explicit hypotheses, then predict a fresh case.",
  "concept_model": "A diagnostic test produces different predicted observations under the competing hypotheses; evidence can eliminate a hypothesis without proving a unique universal rule.",
  "constraints": {"audience": "first-year undergraduate", "minutes": 15, "medium": "board or digital", "core_actions": "choose test, predict, compare"},
  "rejected_candidates": [
    {"id": "hexcells", "reason": "Static constraint deduction does not itself require selecting a discriminating new experiment."},
    {"id": "baba-is-you", "reason": "Editing a known rule is not testing competing hidden explanations."}
  ],
  "missing_thinking_action": "Choose a probe on which the hypotheses disagree.",
  "misleading_analogies": ["Any difficult puzzle automatically teaches experimental design"],
  "scout_instruction": "Find a small hidden-rule testing mechanic with trustworthy mechanic and reception evidence; preserve this objective."
}
~~~

## Search and evidence

The search used hidden-rule/guessing-rule mechanics rather than relying on the subject term biology. Steam search and official store descriptions identified Understand. The directly read [Steam page](https://store.steampowered.com/app/1299400/Understand/?l=english) describes inferring a hidden ruleset from feedback and drawing a satisfying path. It displayed Very Positive, 90% positive from 830 all-time reviews. Those are reception observations, not evidence of educational transfer. An accessible [Steam community review listing](https://steamcommunity.com/app/1299400/positivereviews/?browsefilter=toprated) also raised the risk of later play feeling like guessing. This criticism is a qualitative warning, not a prevalence estimate.

The original's changing rules and difficult later puzzles make the campaign a poor assignment for this lesson. Retain the test-feedback relationship and rebuild a much smaller activity with a fixed hypothesis set. The scout returned candidates_found for an adaptation reference, not a claim that the commercial game already teaches controlled experiments.

## The minimal adaptation

Show two candidate rules on a tiny path board:

- H1: a valid path visits exactly two blue nodes.
- H2: a valid path visits exactly two triangular nodes.

Node color and shape vary independently. A learner can construct a path with two blue nodes but only one triangle. H1 predicts accept and H2 predicts reject. A path with both two blue nodes and two triangles is uninformative for distinguishing these two rules: both predict accept. Represent colors with labels/patterns as well, so the task does not depend on color vision.

The hidden validator implements one rule. Before running the probe, the learner marks each hypothesis's prediction. After feedback, the learner updates the surviving hypotheses and predicts an unseen path. Grade the discrimination and prediction, not merely whether a path happens to pass.

Use three short steps:

1. Distinguish a rule claim from an observed accepted/rejected example. Show one worked probe; do not count it as independent evidence.
2. Choose a probe whose predicted outcomes differ under H1 and H2. Require correct predictions before reveal, then interpret the actual feedback.
3. Add a third hypothesis and identify what remains unresolved after one probe. Choose the next useful test and transfer to a changed board.

For a biology follow-on, use a small separate dataset where hypotheses concern a response to light versus temperature and show controlled settings explicitly. Do not relabel nodes as cells and assume that creates biological causation. Noisy measurements and replication are a later branch, since the introductory rule tester is deterministic.

## Returned to the matcher

Proposed adaptation score: structural fit 2, necessity 2, fidelity 2, simplicity 2, extension 1 = 9/10. Fidelity applies to the limited hypothesis-testing model, not all scientific practice. The extension score is limited because real experiments add noise and control issues not represented here.

Bypass found: random paths can eventually be accepted. Repair: require a valid comparison of H1/H2 predictions and a fresh-case prediction; do not use path acceptance as mastery. A finite hypothesis set permits memorization, so vary the distinguishing properties and require transfer. These repairs are design judgments awaiting learner trials.

Coding sketch: a pure predicate evaluator; a test representation with color/shape counts; a table of predicted outcomes per hypothesis; a comparison function that checks whether a probe partitions the candidate set; a separate evidence record; and level data defining the available hypotheses. Keep the small board UI, feedback, and reset outside the evaluator. A discriminating probe is one where at least two still-live hypotheses predict different outcomes, not merely one that returns accept.

Pool action: added the understand card with sources, reception scope, original-game burden, proposed sequence, bypass repair, and scientific limits. The final pool has 17 references. The change was driven by a missing thinking action, not by popularity or theme.

Remaining validation: the commercial game was not played in this run, and the adaptation has not been implemented. Its usability, timing, engagement, and transfer to a real experiment remain unmeasured.
