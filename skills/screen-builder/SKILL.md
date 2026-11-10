---
name: screen-builder
description: Design the screen of a new kind of game the instructor described in their own words (no researched brief) - layout, board, pieces, clicks, focus, and colors and symbols - as data/skill-jobs/<job>/screen-design.response.json, checked for answers and out-of-scope terms. The engine generator then builds the screen to it. Use when the game-pipeline skill hands over a `screen-design` task, usually in a subagent.
---

# Screen Builder

When game research proposes a design, it also researches the screen (its `screen` design). When the instructor writes their own game idea instead, nothing has decided how the game looks, and the engine generator would have to guess. This agent decides it first, from the instructor's gameplay, the design's levels, and the section's content.

**Instructions:** [prompt.md](prompt.md), the rules the screen check (`build_screen` in `core/pipeline/screen_builder.py`) enforces. Editing them changes the API path too.

## Inputs
From the **game-pipeline** skill: the job id and folder, `data/skill-jobs/<job>/`. The task file `screen-design.task.md` holds the instructions, then the **Request**: the instructor's gameplay and notes, the design brief (the design stage's levels and mechanic), and the selected concepts with the kinds of facts and the calculators they offer. The schema is `screen-design.schema.json`.

## Steps
1. **Read** [prompt.md](prompt.md) and the task file.
2. **Write** `screen-design.response.json`: `layout`, `board`, `pieces`, `interaction`, `focus`, and `encoding`, one to three concrete sentences each (20 to 400 characters).
3. **Check** with the command the orchestrator gave you (normally `.venv/Scripts/run-pipeline step <job>`). On `REJECTED screen-design`, fix every problem and check again.
4. **Stop** when the screen-design stage passes, or on `FAILED`. Never write another task's response.

## Report
To the orchestrator: passed or failed, attempts used, and the screen in a few lines: what the board shows, what the pieces are, and what the student clicks.
