---
name: concept-game-mapper
description: Match a chapter concept to an existing pool of simple game mechanics, design a progression that requires applying the concept, and produce an implementable coding plan. Use for concept-driven educational game design; hand off to game-idea-scout when the pool has no defensible match.
---

# Concept Game Mapper

Design around what the learner must understand. The recurring player decision must enact the concept's relationship, process, or constraint. A science theme, correct terminology, or a quiz attached to unrelated play does not establish a match.

## Establish the learning target

Read the supplied chapter and inspect any existing demo before choosing a game. Extract one observable learning objective, prerequisites, common misconceptions, the causal or logical model, and its limits. Separate the chapter's material from later enrichment. Record audience, medium, and time budget; if unspecified, use adjustable design targets of a two-minute introduction, 3–5 minutes per level, and a 15–20 minute activity. These are proposed budgets, not measured completion times.

Write a transfer task first: what should the learner predict, construct, compare, or diagnose on an unfamiliar example after playing? Use that task to screen mechanics.

## Match the pool

Read [the pool guide](references/pool-guide.md). Shortlist entries from the [catalog](references/catalog.md) or its [JSON index](references/game-pool.json) by concept, relationship, and required thinking action. Open only the shortlisted detail pages. Read each game's original focus, representative example, design notes, and source evidence before adapting it. Compare up to three plausible mechanics when available.

Treat a screenshot as evidence of the visible interaction. Use the documented rules to determine how the game responds. Keep the original subject and the proposed teaching application explicit when presenting a match.

For each candidate, explicitly map concept entity → game object, scientific relationship → rule, learner reasoning → player decision, and learning evidence → progression condition. Ask: if subject labels and explanations disappeared, would this still be the same generic puzzle? If yes, determine whether the actual constraints still embody the concept; relabeling alone is insufficient.

Use these 0–2 dimensions: structural fit, necessity of conceptual reasoning, scientific fidelity, simplicity, and coherent extension. Here 0 = absent/conflicting, 1 = partial and repairable, 2 = explicit and defensible. Select only when structural fit and reasoning necessity both equal 2, no dimension is 0, and the total is at least 8/10. These are transparent design heuristics, not validated measurements. Scientific falsification or an unresolved shortcut vetoes any total. Do not average away a fatal mismatch or let popularity rescue it.

Audit shortcuts: luck, repeated guessing, copying the preview, memorized layouts, dexterity, resource grinding, and another winning strategy that avoids the target reasoning. An automated simulation outcome alone is not evidence of mastery. A strategy can use a concept implicitly without naming it; accept construction, prediction, diagrams, or a short explanation as appropriate. Do not claim software can prove a student's internal understanding.

## Build a short progression

Retain one interaction across levels. Introduce one principal conceptual dependency at a time, with a small contextual explanation, a consequential decision, causal feedback, and a new application. Reuse earlier ideas in later levels. If a related topic needs a different reasoning operation, branch to a separate activity instead of adding another management system.

For each level specify the new concept, prerequisites, exact task, one plausible misconception, mastery evidence, retry feedback, and a transfer variant. Mark any randomness as illustrative sampling. Require evidence of the correct model on a fresh case; do not require favorable random outcomes or penalize scientifically justified uncertainty. Guided demonstrations do not count as independent evidence. Keep explanations and checks within the same game decision rather than unrelated quiz locks. Use accessible nonverbal responses where suitable.

The player may continue practising after an error. Unlock the next teaching stage only after the required evidence; preserve teacher-directed navigation and label it separately from learner mastery. Prefer a small fresh variant over time limits or a ban on retries.

## Make the coding plan concrete

Use [the design contract](references/design-contract.md) to deliver the model, state, actions, feedback, level data, mastery logic, file/module structure, build order, and meaningful validation. Fit an existing repository's architecture. Identify functions to reuse versus changes to propose. Plan deterministic evidence evaluation separately from any stochastic world simulation; the interface and grader must use the same domain rules. Do not build or modify a game unless the user's request includes implementation.

## Hand off when the match fails

Return status needs_scout with the objective, concept model, constraints, shortlisted cards and their specific failure reasons, missing thinking action, and known misleading analogies. Feed that packet to game-idea-scout if available. Otherwise ask the host AI to load that skill's instructions or execute the supplied packet as a research request; do not invent an unavailable tool or agent. No delegation is required.

Re-evaluate returned candidates with the same gates before using them. If none passes, return no_match and the missing mechanic. Preserve that result; an original concept simulation may be proposed explicitly as a new design, never described as a discovered game.

## Iterate and report

Each run should revisit the relevant pool entries, exercise this matcher, and exercise or review the scout route. Actually browse only when needed for the gap or changing evidence. Save a concise revision record: tested objective, candidate, observed bypass or mismatch, change, and what remains untested. Keep earlier failure reasons when promoting a revised adaptation. Report the chosen concept/mechanic, alternatives, level progression, coding plan, sources, and limitations. Separate desk analysis from playtesting and learning-outcome evidence.
