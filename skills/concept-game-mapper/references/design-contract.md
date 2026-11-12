# Concept-to-game design contract

Deliver a reviewable design, scaled to the request. Use the following fields, in prose, tables, or structured data. Do not fill unknowns with invented evidence.

## Concept and selection

1. Objective and transfer task; chapter/source; prerequisites; audience and time assumptions.
2. Concept model, relationships that must remain true, and excluded complications.
3. Candidate comparison: card ID; five 0–2 fit dimensions; bypass risk; select/reject rationale. Scores are judgments, not psychometrics.
4. Explicit entity/rule/action/evidence mapping and one counterexample that rejects a superficial thematic match.

## Level contract

For each stage provide ID, prerequisite IDs, one principal new concept, initial state and permitted actions, challenge, feedback tied to the model, mastery predicate, a fresh variant, retry behavior, estimated time, and its reasoning tier (`reasoning`: none, end, or each; early levels none or end, harder levels each). Make chapter extensions explicit. A bigger board or more resources alone is not a new learning objective.

The central loop is predict or construct → commit → observe rule-based consequences → diagnose/revise → apply to a fresh case. A prediction can be expressed by a diagram or arrangement, not necessarily prose. Worked examples and reveals are scaffolds. Do not count copying a visible answer as independent evidence.

Use mastery evidence that belongs to the mechanic: correctly complete gametes and predict a new cross; trace a ray before firing; construct a circuit that passes unseen input combinations. If a simulation has chance, judge the model/prediction separately from the sampled outcome. A correct probabilistic claim can accompany an unlucky run.

## Coding plan

Specify these separations; adapt names and language to the host project:

| Module | Responsibility |
| --- | --- |
| domain/model | Pure scientific or logical rules; invariants; exact expected values |
| domain/sampling | Optional seeded stochastic realization, independent of mastery |
| content/levels | Data-driven objectives, prerequisites, scenarios, misconception variants |
| game/state | Interaction phases, selected actions, revisions, reset and undo |
| learning/evidence | Structured responses, scaffold status, deterministic evaluation, diagnostic feedback |
| learning/progression | Prerequisite mastery, next stage, teacher navigation distinct from mastery |
| ui | Accessible representations and action controls derived from the same model |
| persistence | Versioned save; evidence provenance; local journal/export |

Define the actual state fields and action types, plus the phase transition diagram in text. Include at least one concrete mastery predicate and two valid/invalid examples. Never use nonempty reflection text as a proxy for correct reasoning. If prose needs teacher or AI review, specify a rubric, pending-review state, and how learners proceed without automatic misgrading.

Provide a small file tree and implementation milestones with acceptance criteria. Start with one scientifically correct playable level and its evidence gate. Add the next conceptual dependency only after that loop works. Identify reusable existing functions and proposed new ones; do not imply a plan has already been implemented.

Validation should target the model and bypass risk: known domain examples; an invalid action that looks visually plausible; state/save behavior that could skip evidence; repeated guessing/copying; a changed representation. Use exact enumeration for small spaces and seeded batches for stochastic comparisons. Set any acceptable shortcut rate before playtesting and justify it. Report computational checks separately from learner trials. Avoid claiming a finite task eliminates all guessing or proves internal understanding.

## Handoff packet

For no pool fit, emit:

~~~json
{
  "status": "needs_scout",
  "objective": "A precise observable objective",
  "concept_model": "Relationships and scientific limits",
  "constraints": {"audience": "specified or assumed", "minutes": 15, "medium": "board or digital"},
  "rejected_candidates": [{"id": "pool-id", "reason": "Specific missing relationship"}],
  "missing_thinking_action": "The operation the pool does not support",
  "misleading_analogies": [],
  "scout_instruction": "Find source-backed simple games for this operation and return cards with evidence; preserve the objective."
}
~~~

The values above describe the contract. Replace them with the actual task; the sample time is not a fixed requirement.
