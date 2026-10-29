---
name: game-builder
description: Build a small game (games/<id>/) from a validated game design (packs/designs/<id>.design.json), as a browser game or an Electron desktop app depending on the design's platform, getting every answer, chance outcome, book quote and log entry through the game SDK, then check it with validate-pack. Use after concept-game-mapper has produced a design.
---

# Game Builder

You turn a design into a playable game. The design decides **what** the game teaches, how mastery is shown, and which platform it targets. You decide **how it looks and feels**, within one rule: the game does no science itself.
- **Answers:** from `sdk.check` and `sdk.run`;
- **facts:** from `sdk.fact`;
- **chance:** from `sdk.run` samples (science outcomes) and `sdk.random` (game mechanics);
- **book text:** from `sdk.passage`.

- **Contract:** [references/sdk.md](references/sdk.md)
- **Example:** [examples/snapdragon-litters.design.json](examples/snapdragon-litters.design.json) and the game built from it, [examples/snapdragon-litters/](examples/snapdragon-litters/)
- **Format:** [core/schema/game.schema.json](../../core/schema/game.schema.json)

> **Status:** the SDK file and its server aren't built yet. A game you write passes `validate-pack` but can't be played until they exist, so skip the playtest step for now and say so in your report.

## Rules
1. **Chance only through the SDK.** Use `sdk.run(…, {samples})` for science outcomes (any number of samples) and `sdk.random.*` for game mechanics such as shuffles and events. Any other random call in your own code, including `Math.random` and a library's random helpers, is rejected by `validate-pack`.
2. **No answers in the code.** Don't write expected ratios, probabilities or correct options into the game. Grade with `sdk.check`. For a fact question, the correct option is the fact's own `claim`.
3. **Grade the prediction before sampling.** The prediction is the student's answer. Log the `prediction` event, then show the sampled outcome. A lucky sample never turns a wrong answer into a pass.
4. **Use libraries; don't reinvent them.** Game engines (such as Phaser), charting (such as Chart.js) and UI libraries are welcome. Copy them into `vendor/` and list them in `files`; don't load scripts from the internet. Use them for drawing and interaction, not for chance or networking.
5. **No direct networking or dynamic code** in your own files: no `fetch`, `XMLHttpRequest`, `WebSocket`, `eval`, `new Function` or `import()`.
6. **Read the design, don't copy it.** Get level text, tasks, examples and feedback from `sdk.design()`, so a teacher's edits to the design reach the game without rebuilding it.
7. **Cite.** Feedback that states a result shows the passage it comes from.
8. **Stay in scope.** Game text must not mention the concept map's `scope.exclude` topics.

## Steps

1. **Read** the design, the concept map it names, `references/sdk.md`, and the example game.
2. **Validate the design first:** `validate-pack packs/designs/<id>.design.json`. If it fails, **hand it back** (see "When something is wrong upstream"); don't build on a broken design.
3. **Plan one interaction** that every level reuses, as the design's mechanic describes. For each level:
   - show the task;
   - take the student's committed answer (a ratio, a choice, an arrangement);
   - grade it with `sdk.check`, or by comparing with the fact's claim;
   - log a `prediction`;
   - then show a sample or the evidence, with feedback and its citation;
   - where the level's `randomness` calls for chance, draw it as that note says (samples or `sdk.random`);
   - on a pass, log `level_complete` and unlock the next level;
   - on a fail, show the design's `retry_feedback` and switch to a fresh example.
4. **Write `games/<id>/`:**
   - `game.json`: `id` equal to the folder name; `platform` equal to the design's; `design`; `entry`; `files`; `uses` listing the concepts, adapters, facts and passages, all taken from the design; the license attribution copied from the concept map; `"generated": true`;
   - `index.html`: loads `/sdk/game-sdk.js`, then any `vendor/` libraries, then your script;
   - `game.js` and `style.css`, plus any `vendor/` files. Plain files, no build step;
   - **if `platform` is `desktop`:** also copy `core/desktop/main.cjs`, `preload.cjs` and `package.json` **unchanged** into `games/<id>/desktop/`, and list them in `files`. They wrap the same game files in an Electron window. Never edit them in the game; `validate-pack` compares them byte for byte.
5. **Make it accessible:** labelled inputs, keyboard-only play, `aria-live` feedback, feedback that isn't conveyed by colour alone, and no motion the student can't turn off.
6. **Check:** `validate-pack games/<id>/game.json`. Fix every error in the game's own files and rerun, up to two times. Errors about other files go back upstream (below).
7. **Playtest**, once the SDK exists, for about 5 minutes: the game loads, every level can be passed with the right answer, a wrong answer shows retry feedback and a fresh example, a prediction is logged before any sample, and the attribution shows. For `desktop`, also run `npm install && npm start` in `games/<id>/desktop/`.

## When something is wrong upstream
`validate-pack` names the file each error belongs to: an error reported as `<file>#<where>` belongs to that file, and anything else belongs to the file you validated. Fix only your own files (`games/<id>/…`). For everything else, stop and hand the error back to `game-pack-pipeline` (or, outside the pipeline, to the person), saying which file and which error:

| The error is in… | It goes back to |
|---|---|
| `packs/designs/<id>.design.json` (a level, a score, an unknown fact or adapter) | `concept-game-mapper` |
| `packs/concepts/….concepts.json` (a fact, a passage, scope) | `concept-mapper` |
| an unregistered or failing adapter | `adapter-writer` |
| a design that needs a fact or adapter the concept map doesn't have | `concept-mapper`, then `adapter-writer` if a calculation is needed |

## Report
List the files written, the platform, the warnings `validate-pack` gave (an unapproved adapter means students can't play yet), anything handed back upstream, and whether you playtested.
