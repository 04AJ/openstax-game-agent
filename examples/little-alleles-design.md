# Worked match: Little Alleles

This is a desk-based design exercise against the current project source, not an implemented patch or a student study. It demonstrates the mapper's selection, progression, coding-plan, and iteration requirements.

## What the demo already does well

The current README and src/game/engine.ts define five presets: First crosses, Better together, Into the wild, New variations, and A changing world. They preserve a recognizable breeding interaction while adding inheritance combinations, selection, mutation, and multiple conditions. Exact previews, inherited-versus-surviving offspring, and allele tracking make otherwise hidden relationships visible. The source explicitly labels fictional traits and the model's omissions.

That is a useful pattern for expansion. However, the concepts are not all part of the initial chapter section. The current demo cites OpenStax 12.2 for dominance and segregation, then extends to 12.3, chapter 19, and 45.3. Keep that distinction in every generated design. [OpenStax 12.2](https://openstax.org/books/biology-2e/pages/12-2-characteristics-and-traits).

## The gap this exercise found

In src/game/engine.ts, winningMouse is the first offspring that both survives and matchesTarget. The returned phase becomes won from that condition. No reasoning response participates in that predicate. In src/App.tsx, reflections are saved text; the next-level action depends on the won phase. The level chooser also supports direct preset selection. The interface therefore supplies learning support without enforcing evidence of mastery.

The existing artifacts/balance-results.json already labels its results as policy diagnostics. For example, random pairing wins 109/200 combination runs and 50/200 wild runs; the probability-based policy wins 197/200 and 128/200 respectively. These are recorded diagnostics, not newly executed results, human behavior, or a mastery estimate. The guided basics outcome is prescribed and does not compare knowledge-based strategies. They support keeping success and evidence separate; they do not establish a numerical guessing rate for students.

There is also a navigation detail for a future implementation: the current end-of-run next-level expression routes basics to combinations and other eligible presets to wild. It is not a five-stage prerequisite graph. A design should name explicit next-stage IDs instead of assuming that graph already exists.

## Learning target and selection

Core objective: given a simple diploid one-locus model with complete dominance, construct each parent's possible gametes, predict the offspring genotype distribution, and distinguish that expectation from a small observed sample. Prerequisites are allele notation, probability as a fraction, and the genotype/phenotype distinction. No mutation, linkage, migration, survival selection, crowding, or aging is needed for this core task.

Transfer task: predict a fresh cross with a changed parent combination and phenotype legend before an exact preview is revealed. Explain through allele placement or a short sentence why a particular genotype can or cannot occur. A correct construction is acceptable evidence without requiring an essay.

The five rubric columns are structural fit / conceptual necessity / fidelity / simplicity / extension, each 0–2. Scores are design judgments.

| Candidate | Scores | Result |
| --- | --- | --- |
| Current Little Alleles success condition | 2 / 1 / 2 / 1 / 2 = 8 | Do not treat a win as mastery; necessity gate fails |
| Full Genotype board-game economy | 2 / 1 / 2 / 1 / 2 = 8 | Strong inheritance reference, but dice outcomes and resource decisions allow bypass |
| Peptide-style sequence assembly for this objective | 0 / 1 / 1 / 2 / 1 = 5 | A template sequence does not naturally represent two parents' segregation |
| Small cross-construction activity using the existing engine | 2 / 2 / 2 / 2 / 2 = 10 | Select as a proposed design; validate with learners |

The selected adaptation retains a natural relationship: parent genotype → gamete possibilities → pairwise offspring combinations. It does not add a quiz to an unrelated game. Genetic cards/creatures are objects, segregation is the rule, constructing/predicting the cross is the action, and performance on fresh crosses is the evidence.

## Proposed small progression

Use three core stages, targeting roughly 12–15 minutes in total including briefing. This is a design estimate. Each row introduces one principal relationship; optional branches are separate short activities rather than mandatory additions to a 15-minute lesson.

| Stage | New relationship and task | Misconception revealed | Evidence and new-case check |
| --- | --- | --- | --- |
| 1. Read a trait | Map AA, Aa and aa to the supplied phenotype rule; group two visually identical but genetically different parents | Same phenotype means same genotype; dominant means more common | Correct mapping and a near-miss explanation, then a changed trait legend |
| 2. Build a cross | Construct gametes and offspring probabilities for one locus | An Aa parent transmits both alleles together; a recessive phenotype cannot come from two dominant-looking parents | Correct parental contributions and distribution on two independent fresh cases; label one small sample as possible rather than guaranteed |
| 3. Combine independent loci | Extend the same cross board to a second independent locus | Add marginal probabilities instead of multiplying; assume every real locus is independent | Correct product and combination on a fresh two-locus case; state the independence assumption |

Stage 1 is a prerequisite bridge, stage 2 is the main task, and stage 3 is a separately labeled extension into 12.3. If prior knowledge is established, omit the bridge and use the time for transfer. Do not introduce density regulation in the independent-assortment stage merely because the current preset contains it.

Retain the demo's later topics as optional branches:

- Selection: compare the same inherited distribution before and after a stated survival pressure. Check the distinction between inheritance and differential survival. A single sampled season cannot establish causation.
- Mutation: trace an inherited allele and a newborn change. The learner predicts provenance, not whether a lucky rescue occurs. Mutation is not directed toward the target.
- Population regulation: isolate N, K, and the crowding relation with fixed other conditions before combining them with inheritance. Treat this as a population-model objective.
- Combined pressures: after the individual branches, compare tradeoffs under two conditions using explicit evidence. Do not simultaneously introduce new biology, five loci, crowding, and aging to a novice.

The existing five-level story is useful inspiration for adding related topics. The revised learning graph follows conceptual prerequisites rather than the number of simulation features enabled.

## Concrete evidence gate

Separate simulation success from instructional progression:

~~~text
gameSuccess = target offspring survived       // existing engine condition
caseCorrect = gametes and exact distribution obey the inheritance model
stageMastered = required fresh independent cases are correct
unlockNextTeachingStage = prerequisites mastered AND stageMastered
~~~

Do not require gameSuccess for stageMastered. A learner who predicts a 25% chance correctly should not lose credit because four offspring happen to include no aa mouse. For independent trials, the chance of at least one aa in four Aa × Aa offspring is 1 − (3/4)^4 = 175/256, not certainty.

Examples for stage 2:

- Valid: Aa × aa → first parent A/a at 1/2 each, second parent a only; offspring Aa = 1/2, aa = 1/2, AA = 0. Give credit before any random litter is drawn.
- Invalid: Aa × aa → AA = 1/4. Feedback identifies the unavailable A contribution from the aa parent; a fresh case checks whether the correction transfers.
- Valid fresh variant: Aa × Aa → AA = 1/4, Aa = 1/2, aa = 1/4. Four offspring need not occur in those exact counts.
- Invalid evidence: copy a displayed probability preview or follow the guaranteed tutorial and then receive independent mastery credit. Mark those responses as scaffolded and offer a new case without the answer preview.

Keep the exact preview available for ordinary practice. In a clearly marked prediction case, reveal it only after the learner commits. A hint/reveal provides feedback but that case no longer counts as independent. After feedback, generate a different case; do not award mastery for repeating the revealed answer. Two cases are a practical starting design, not a proven mastery threshold. Evaluate their sensitivity in a student trial.

The rule is concept evidence before teaching-stage unlock. Learners can keep practising after an error. Teacher navigation may open any stage for review, clearly labeled as navigation and without writing a mastered record. This preserves classroom flexibility while avoiding false evidence.

## Coding plan for this repository

Reuse crossDistribution, targetProbability, genotypeMatches, matchesTarget and the existing data in src/game/engine.ts; offspringPreview and previewSummary in src/game/preview.ts; and selectionExample in src/game/selection.ts. Preserve the separation between exact distribution calculation and breed/resolveRound sampling. Reuse the existing accessible panels and journal patterns. The new module names below are proposed.

~~~text
src/
  game/engine.ts                 Existing inheritance/sampling model
  game/preview.ts                Existing exact preview model
  learning/
    types.ts                     EvidenceCase, Submission, MasteryState
    cases.ts                     Small scenario families and fresh variants
    evaluate.ts                  Pure gamete/distribution/trace evaluation
    progression.ts               Explicit prerequisite graph and next IDs
  content/learning-levels.ts      Objectives, context, misconceptions, budgets
  learning-evidence-panel.tsx     Construct → commit → reveal → revise UI
  App.tsx                        Keep world phase and evidence phase separate
tests/
  learning.test.ts               Model/gate cases with bypass significance
~~~

Suggested records:

~~~text
EvidenceCase: id, conceptId, variantKey, modelVersion, parentGenotypes,
  phenotypeLegend, requiredResponse, expectedFromDomainModel
Submission: caseId, variantKey, response, scaffoldStatus,
  evaluatedModelVersion, correctness, diagnosticCode
MasteryState: schemaVersion, independentCaseKeysByConcept, masteredConceptIds
LearningPhase: observe | predict | committed | revealed | revise | transfer
~~~

Expected answers should be derived from the same domain model as the preview, not copied into separate UI formulas. Store exact fractions or a deliberately specified numeric tolerance. Reject negative probabilities and distributions that do not sum to one. Count case keys once, and do not count a hint/reveal as an independent case. Validate saved evidence against the relevant model version; do not migrate old simulation wins into mastered concepts.

Build in these increments:

1. Implement the pure stage-2 evidence evaluator and three contrasting cross cases. Acceptance: valid parental allele contributions and exact distributions pass; an impossible contribution fails with a useful diagnostic.
2. Add the prediction panel to one practice loop. Acceptance: the preview remains available after commitment, hinted cases stay scaffolded, and an unlucky sample does not change the evaluation.
3. Add the prerequisite graph and versioned save migration. Acceptance: duplicate submissions and reloads cannot accidentally add evidence; existing saves remain playable; teacher navigation does not award mastery.
4. Add the phenotype bridge and the two-locus extension as data. Acceptance: the latter uses the independence assumption and requires a product, not a sum.
5. Run a short student pilot. Observe briefing time, unsupported guesses, explanation/diagram accuracy, friction, and performance on a new paper case. Revise the smallest failing part before adding branches.

Meaningful computational checks: known monohybrid distributions; a zero-probability offspring from an unavailable allele; guided versus independent evidence; repeat/reload behavior; probability credit under a deliberately unfavorable fixed sample; and an independent-locus joint probability. The project already tests much of the biological engine. Avoid re-testing its full release packaging for a planning-only change.

These checks reduce bypass opportunities. They do not make a local educational app tamper-proof or prove mental understanding. The current task produced this plan only; source, save schema, tests, and release binaries were not changed.
