---
name: game-builder
description: Build a small browser game (games/<id>/) from a validated game design (packs/designs/<id>.design.json), getting every answer, chance outcome, book quote and log entry through the game SDK, then check it with validate-pack. Use after concept-game-mapper has produced a design.
---

# Game Builder

You turn a design into a playable page. The design decides **what** the game teaches and how mastery is shown. You decide **how it looks and feels**, within one rule: the game does no science itself. Answers come from `sdk.check` and `sdk.run`, facts from `sdk.fact`, chance only from `sdk.run` samples, and book text from `sdk.passage`.

- **Contract:** [references/sdk.md](references/sdk.md)
- **Example:** [examples/snapdragon-litters.design.json](examples/snapdragon-litters.design.json) and the game built from it, [examples/snapdragon-litters/](examples/snapdragon-litters/)
- **Format:** [core/schema/game.schema.json](../../core/schema/game.schema.json)

> **Status:** the SDK file and its server aren't built yet. A game you write passes `validate-pack` but can't be played until they exist, so skip the playtest step for now and say so in your report.

## Rules
1. **Only the SDK.** No `Math.random`, `crypto.getRandomValues`, `fetch`, `XMLHttpRequest`, `WebSocket`, `eval`, `new Function`, `import()` or external scripts. `validate-pack` rejects them.
2. **No answers in the code.** Don't write expected ratios, probabilities or correct options into the game. Grade with `sdk.check`. For a fact question, the correct option is the fact's own `claim`.
3. **Grade the prediction before sampling.** Log the `prediction` event, then show the sampled outcome. A lucky sample never turns a wrong answer into a pass.
4. **Read the design, don't copy it.** Get level text, tasks, examples and feedback from `sdk.design()`, so a teacher's edits to the design reach the game without rebuilding it.
5. **Cite.** Feedback that states a result shows the passage it comes from.
6. **Stay in scope.** Game text must not mention the concept map's `scope.exclude` topics.

## Steps

1. **Read** the design, the concept map it names, `references/sdk.md`, and the example game.
2. **Validate the design first:** `validate-pack packs/designs/<id>.design.json`. If it fails, stop: the design needs fixing, not the game.
3. **Plan one interaction** that every level reuses, as the design's mechanic describes. For each level:
   - show the task;
   - take the student's committed answer (a ratio, a choice, an arrangement);
   - grade it with `sdk.check`, or by comparing with the fact's claim;
   - on a wrong answer, call `sdk.diagnose`;
   - log a `prediction`;
   - then show a sample or the evidence, with feedback and its citation;
   - on a pass, log `level_complete` and unlock the next level;
   - on a fail, show the design's `retry_feedback` and switch to a fresh example.
4. **Write `games/<id>/`:**
   - `game.json`: `id` equal to the folder name; `design`; `entry`; `files`; `uses` listing the concepts, adapters, facts and passages, all taken from the design; the license attribution copied from the concept map; `"generated": true`;
   - `index.html`: loads `/sdk/game-sdk.js`, then your script;
   - `game.js` and `style.css`. Plain files, no build step.
5. **Make it accessible:** labelled inputs, keyboard-only play, `aria-live` feedback, feedback that isn't conveyed by colour alone, and no motion the student can't turn off.
6. **Check:** `validate-pack games/<id>/game.json`. Fix every error and rerun. If it still fails after one retry, report the errors and stop.
7. **Playtest**, once the SDK exists, for about 5 minutes: the game loads, every level can be passed with the right answer, a wrong answer shows retry feedback and a fresh example, a prediction is logged before any sample, and the attribution shows.

## Report
List the files written, the warnings `validate-pack` gave (an unapproved adapter means students can't play yet), and whether you playtested.
