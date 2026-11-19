---
name: game-pipeline
description: Turn an OpenStax Biology 2e section into a game in this repo's library without the Anthropic API, by orchestrating the agent skills (concept-mapper, adapter-writer, concept-game-mapper with game-idea-scout, screen-builder, pack-builder, engine-generator, instructions-writer), each in its own subagent, with the pipeline's deterministic checks between them and review checkpoints for the user. The run appears on the instructor Runs page as drafts to preview and approve. Use when asked to make, generate or build a game for a section in Claude Code, or to resume such a run.
---

# Game Pipeline (in Claude Code)

This skill only orchestrates. Each document is written by its own **agent skill**, in a subagent, and each one is checked by the same code the API path uses (`run-pipeline step`, which runs the server's `Runner` without saving). Every agent skill owns its instructions: they are the text the API path sends as that agent's system prompt (`core/pipeline/prompts.py`), so the two paths never drift apart. When every document passes, `save` runs the real runner, which records the run and saves drafts to the library the server reads.

Run the command as `.venv/Scripts/run-pipeline` on Windows (`.venv/bin/run-pipeline` on macOS/Linux). Its usage is in [server/pipeline_cli.py](../../server/pipeline_cli.py).

**Arguments** (ask for any that are missing):
- **section**, such as `10.2`. Required.
- **kind of game**, one of:
  - an **existing engine** id. List them with `run-pipeline rank <section>`: `founders` (genetics sections with at least two calculator concepts), and every engine in the library;
  - a **new kind of game**: a name and its gameplay in plain terms (what the student does each turn, what the rival does, how points are scored);
  - a **researched brief** from the **game-research** skill: its research job and proposal number.
- **title**: what students see. The game id defaults to the title in kebab-case.
- Optional: **settings** preset id, a fictional **species** (name, description) and **setting** for games with an organism, **notes** for the builder.

## Steps

| # | Stage | Done by | Writes (in `data/skill-jobs/<job>/`) | Checked by |
|---|---|---|---|---|
| 1 | request | `run-pipeline new` | `request.json` | the generation-request schema |
| 2 | extract | `run-pipeline step` (no agent) | `rehearsal/extract.json` | the extractor |
| 3 | concepts | the **concept-mapper** skill | `concepts.response.json` | `validate_concepts` |
| 3a | adapters (only for concepts marked `needs_adapter`) | the **adapter-writer** skill, one task per adapter | `adapter-<name>.response.json`; the pipeline saves the adapter to `packs/adapters/bio2e/`, unapproved | the adapter gate (every textbook check, twice; no copied answers) |
| 3b | design (a new kind of game only) | the **concept-game-mapper** skill, with **game-idea-scout** as its fallback | `design.response.json` (then `scout.response.json` and `design-scouted.response.json` if the pool has no fit) | `validate_design` (selection rule, every level's concept and answer in the concept map, scope), a pool or scout card, only the selected concepts, sources from the scout's own searches |
| 3c | screen-design (a new kind of game the instructor described: the brief has no researched `screen`) | the **screen-builder** skill | `screen-design.response.json` | the schema, no answers or quotes, no out-of-scope terms, no hex colors or files |
| 4 | engine (a new kind of game only) | the **engine-generator** skill, building to the design's levels and the screen design, with the screen kit | `engine.response.json`, `engine.py`, `Game.tsx` | static checks, the sandbox gates, the screen build; then the user, in the screen review |
| 5 | pack (an existing engine only; a new engine's example pack is the pack) | the **pack-builder** skill | `pack.response.json` | `validate_pack`, or the engine's own gates |
| 6 | save | `run-pipeline save` | a run, and draft engine, pack and game in the library | every check again |

1. **Start the job.**
   ```
   run-pipeline new --section 10.2 --engine cycle-sprint --title "Cell Cycle Sprint"
   run-pipeline new --section 10.2 --new-engine "Cycle Line" --gameplay "Each round ..." --title "Cycle Line"
   run-pipeline new --section 10.2 --research research-chapter-10 --proposal 1 --title "..."
   ```
   Add `--species-name`, `--species-description`, `--setting`, `--settings`, `--notes` as given.
2. **Find the next task:** `run-pipeline step <job>`. It prints `WAITING <task>` with the task file, or `READY`.
3. **Hand the task to its agent skill** (`concepts` → **concept-mapper**, `adapter-<name>` → **adapter-writer**, `design` and `design-scouted` → **concept-game-mapper**, `scout` → **game-idea-scout**, `screen-design` → **screen-builder**, `engine` → **engine-generator**, `pack` → **pack-builder**) in a subagent: the Agent tool, type `general-purpose`, with this prompt:
   > Follow the `<skill>` skill: read `skills/<skill>/SKILL.md` in full and do what it says. Job: `<job>`, in `<job folder>`. Your task file is `<task>.task.md`; write `<task>.response.json`. Check it with `.venv/Scripts/run-pipeline step <job>` and keep fixing it until the `<task>` stage passes or no attempts are left. Write nothing for any other task. Reply with the skill's Report.

   The two design skills don't know about job folders, and they stay unchanged, so their subagents get this prompt instead:
   > Follow the `<skill>` skill: read `skills/<skill>/SKILL.md` and its `references/` in full, and apply them. Don't edit the skill. Job: `<job>`, in `<job folder>`. `<task>.task.md` is your request: for the mapper, "the supplied chapter" is the concept map and passages in it. Write your answer as the JSON the request describes to `<task>.response.json` (schema: `<task>.schema.json`); for the scout, record every URL your searches returned in `scout.searched.json` and cite only those. Don't write any game code. Check it with `.venv/Scripts/run-pipeline step <job>` and keep fixing it until the `<task>` stage passes or no attempts are left. Reply with your report: the chosen mechanic and why, the alternatives, the levels, and anything untested.

   Wait for it, then run `step` yourself to confirm the stage passed and see the next task.
4. **Checkpoint: the concept map.** When `concepts` passes, run `run-pipeline concepts <job>`, show the user the concepts (facts, calculators, which are playable) with the subagent's report, and ask which to include; by default every playable one is. Record a choice with `run-pipeline edit <job> --concepts id1,id2`. Founders needs at least two concepts with a calculator.
5. **Checkpoint: adapters.** When the adapters stage passes (`step` lists each adapter as accepted, reused, rejected or skipped), run `run-pipeline adapters <job>` and show the user each adapter, its file, and the adapter-writer's report. A rejected or skipped adapter isn't a failure: its concepts stay facts-only. The run may go on with unapproved adapters: the game can be previewed, but neither its pack nor the game can be approved until a person approves each adapter, by reading its code against the cited passages and setting `"approved": true` and `"approved_by"` in `packs/adapters/bio2e/registry.json`. That is the user's job, never yours.
6. **Checkpoint: the design** (a new kind of game). When `design` passes, run `run-pipeline design <job>` and show the user the mechanic, why it fits, the scores, the shortcuts it closes, the levels with their mastery evidence, and the time, with the mapper's report (and the scout's cards, if it ran). Wait: the engine generator builds to this design.
7. **Checkpoint: a new engine.** When `engine` passes, show the user the engine-generator's report (the gameplay as built, the moves, the example game) and wait.
8. **Checkpoint: the screen** (a new kind of game). No check can tell whether a screen looks good, so the user sees it before anything is saved. See **The screen review** below. Go on only when the user approves the screen.
9. **Repeat 2–3** until `step` prints `READY`.
10. **Save:** `run-pipeline save <job>`. On `FAILED`, report the stage and its problems.

## The screen review
The screen should look and play like Founders: it is built with the screen kit (`web/engine-host/kit.tsx`), and the reference engines' screens show the look (Cycle Sprint's path race, Punnett Duel's card table).

1. **Make the review page** and serve it, in the background (Bash `run_in_background`): `run-pipeline screen <job> --serve`. It plays an example game in the sandbox and prints one snapshot per move (`0. Start`, `1. After move 1: <move>`, ..., the game over) and the address, `http://127.0.0.1:8765/`. `NO SCREEN` means Node.js is missing: tell the user the game will play in the generic view, and skip the review.
2. **Open it in the built-in browser** with `?step=<n>&width=1100&sandbox=off` (the built-in browser blocks sandboxed frames; the user's own browser doesn't need it). The frame is 780 tall and fills the page's width by default; `&width=1100` is the play page's frame, 1100 × 780, so review there. Set the viewport to about 1500 × 920, and wait about two seconds after each change before a screenshot: panels fade in.
3. **Look at it as a student would**, in light mode and in dark mode (the browser's color scheme), at the start, after a move with a result (right and wrong, if the game has both), and at the game over, then at `&width=900` and `&width=640` once each. Use it too: click something on the board, choose an answer, and press the main button. Each action the screen sends shows a notice in the header (`Action checked`, or `NOT a legal move`); open **Snapshot details** to read the log. It must say **legal** for each action; `NOT a legal move` is a bug in the screen.
4. **Check it against the Screen design rules** in [engine-generator/prompt.md](../engine-generator/prompt.md). The common faults:
   - it is a form, not a game: no board, or a board with nothing to click;
   - it doesn't fit the frame (a scrollbar, cut-off parts) or wastes it (a tiny board in a big frame, empty stage around a few small pieces);
   - the board isn't the biggest thing on the screen: its text smaller than the side panel's, or a HUD that repeats the game's name and section (the play page shows them);
   - text runs out of its shape, overlaps, or can't be read in dark mode;
   - colors without labels or a legend, hex colors instead of the kit's, more than one color per category;
   - the HUD, the coach line, or the last move's result is missing; the game over shows nothing;
   - it shows an answer before the student is graded.
5. **Show the user** the screenshots (they can also watch the browser pane), with your notes, and ask whether to approve the screen or what to change. Wait for their answer.
6. **To change it**, write the user's changes, with your concrete notes, as one list: `run-pipeline revise <job> engine --notes "<changes>"` (or `--notes-file`). Then hand the `engine` task to the **engine-generator** with this prompt:
   > Follow the `engine-generator` skill: read `skills/engine-generator/SKILL.md` in full and do what it says. Job: `<job>`, in `<job folder>`. A reviewer asked for changes to the engine that passed: they are in `engine.revision.md`. Make them, keep everything else as it is, and check with `.venv/Scripts/run-pipeline step <job>` until the engine stage passes again. Write nothing for any other task. Reply with the skill's Report.

   When it passes, review it again from 1 (stop the old server first). Send only what the user asked for, or what breaks a rule above; never ask for changes to the rules or answers here. `revise` allows three rounds per task: after that, stop and report.
7. **Stop the server** when the review is done.

## When a check fails: send it back to the owner
A task belongs to the agent skill that wrote it. When a stage fails because of an earlier document, find the owner and send the problem there:

| The problem is in... | Owner | Typical cause |
|---|---|---|
| the extract | `run-pipeline step` (rerun it) | the section can't be fetched |
| the concept map (`concepts`) | **concept-mapper** | a quote not word for word, an unknown passage, a scope term, too few calculator concepts for Founders, a textbook check the adapter-writer says misreads the book, a fact or calculation a design needs that the map doesn't record |
| an adapter (`adapter-<name>`) | **adapter-writer** | it disagrees with the book, an unsafe import, not deterministic |
| the design (`design`, `design-scouted`) | **concept-game-mapper** (the **game-idea-scout** for `scout`) | a level's fact or calculator isn't its concept's, a score below the selection rule |
| the engine (`engine`) | **engine-generator** | a gate fails |
| the pack (`pack`) | **pack-builder** | provenance, solvability |

Tell the user and, if they agree, start the owner's task over: `run-pipeline reset <job> <task>` (this also resets every task after it, since they were built on it), then hand it to its skill again with the problem to fix. A design that needs something the concept map lacks goes to the **concept-mapper**, then to the **adapter-writer** if it is a calculation. Never send a textbook check to the adapter-writer: it may not change one. `run-pipeline reset <job> adapters` redoes every adapter task; an adapter a person has approved is reused as it is unless they withdraw its approval first.

**At most two round trips per task.** `reset` counts them and refuses a third: stop and report to the user, and pass `--force` only if they ask for another try. Never edit a response yourself, and never reset a task the user hasn't agreed to redo: resetting also resets its attempts.

## Stopping and resuming
- **Stop after a stage:** `run-pipeline step <job> --stop-after <stage>` (`extract`, `concepts`, `adapters`, `design`, `screen-design`, `engine`, `pack`) prints `STOPPED after <stage>` once that stage passes. Use it when the user asks to stop there.
- **Resume** with `run-pipeline step <job>`. It checks every earlier document again from the start before it moves on, so an earlier output that no longer passes shows up first: send it to its owner as above (or, if a person edited it, to the user). Don't skip ahead.

## A person's edits
A person may edit any response after it passed (a fact's quote, a design's level, a line of `engine.py`). `step` checks the edit and keeps it, and lists the task as **edited by a person**. Never hand an edited task back to its agent, and never overwrite it. If an edit fails its checks, `step` prints `EDITED <task>` and exits 4: show the problems to the user and wait for them to fix it. `reset` refuses to discard an edit unless the user agrees (`--discard-edits`).

## Rules
1. **Only orchestrate.** Don't write responses yourself; each one is its agent skill's job.
2. **The textbook is the ground truth.** No document may invent a fact, number or answer, and no check, quote or expected value is ever edited to make something pass.
3. **Only `run-pipeline` writes the request, the library and the runs.** Change the request with `run-pipeline edit`; never write to `data/library`, `data/runs` or the database.
4. **Never approve anything.** Approval is a person's job: on the instructor pages for drafts, and in `packs/adapters/bio2e/registry.json` for generated adapters. Never edit that file or anything else in `packs/adapters/`.

## Hard stops
Stop and report when:
- `step` exits 4 (`EDITED`): a person's edit fails its checks, and only they decide how to fix it;
- `reset` refuses a third round trip for the same task;
- `revise` refuses a fourth round of screen changes;
- `step` or `save` exits 3: the section can't be extracted, the engine doesn't exist, or a task is out of attempts;
- the concept map leaves fewer than two playable concepts, or Founders has fewer than two calculator concepts;
- the concept-game-mapper returns `no_match`, even after the game-idea-scout (`step` prints `FAILED: no mechanic fits`);
- the user's request needs something the section doesn't teach (it is out of scope).

## Engine instructions
A generated engine can't be approved without instructions on how to play; the engine-generator writes them. For an older engine without them, run `run-pipeline instructions <engine-id>`, then hand the `instructions` task to the **instructions-writer** skill the same way, telling it to check with `run-pipeline instructions <engine-id>`. The result is the engine's next draft version.

## Report
Give the run id and its link (`http://127.0.0.1:8000/instructor/runs/<id>`), each stage with its attempts, the screen review (rounds of changes, and what changed), the drafts saved (engine, pack, game with versions), each generated adapter with its approval status, and any warnings (for example an engine screen that wasn't built because Node.js is missing). End with what the user does next: approve any generated adapters in `packs/adapters/bio2e/registry.json` (after reading their code), start the server (`.venv/Scripts/python -m uvicorn server.main:app`), open the run, **Preview the game**, and **Approve all** so students see it.
