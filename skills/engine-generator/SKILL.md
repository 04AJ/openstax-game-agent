---
name: engine-generator
description: Write a new kind of game (an engine) in a game-pipeline job (data/skill-jobs/<job>/engine.response.json) - engine.py (a BaseGame subclass and validate_pack), its pack schema, an example pack for the section, the React screen ui/Game.tsx, and how-to-play instructions - and keep fixing it until the sandbox gates (conformance, the example pack, simulated games, grounding, instructions, the screen build) pass. Use when the game-pipeline skill hands over an `engine` task, usually in a subagent.
---

# Engine Generator

A new kind of game: its rules and screen, reusable for other sections through new packs. Engines compute rules, never answers: every answer comes from the pack's textbook facts or a calculator.

**Instructions:** [prompt.md](prompt.md), the rules the static checks and the sandbox gates (`core/sandbox/gates.py`) enforce. Editing them changes the API path too.

## Inputs
From the **game-pipeline** skill: the job id and folder, `data/skill-jobs/<job>/`. The task file `engine.task.md` holds the instructions, then the **Request**: the instructor's gameplay (or an approved research brief), the concept map, the selected concepts, the pack envelope, the contracts (`core/engine_base.py`, `core/engine_pack.py`, `core/facts.py`, `core/grounding.py`), and two complete reference engines: Cycle Sprint (answers from facts) and Punnett Duel (answers from the genetics calculator). The schema is `engine.schema.json`.

## Steps
1. **Read** [prompt.md](prompt.md) and the whole task file, in parts. Follow the reference engine closest to the gameplay: same structure, same hooks, same way of getting answers.
2. **Write the source files** in the job folder: `engine.py` (the rules, run on the server) and `Game.tsx` (the screen, run in the browser). Follow the instructions' **Screen design** section for `Game.tsx`: the reference engines' screens are plain on purpose, so draw the game on an SVG board instead of copying them.
3. **Write** `engine.response.json` with `score_field`, `pack_schema`, `example_pack`, the instructions (`how_to_play`, `move_names`, `gameplay_loop`, `win_condition`), and the sources as file references: `"engine_py": {"$file": "engine.py"}`, `"ui_game_tsx": {"$file": "Game.tsx"}`.
4. **Check** with the command the orchestrator gave you (normally `.venv/Scripts/run-pipeline step <job>`). It writes the engine, runs it in the sandbox, plays simulated games, and builds the screen when Node.js is available, so it can take a minute or two. The engine has passed when the output shows `engine ok`. On `REJECTED engine`, fix every problem (also in `engine.feedback.md`; a crash shows the engine's traceback), update the files, and check again.
5. **Stop** when the engine passes, or on `FAILED`. Never write another task's response.

## Report
To the orchestrator: passed or failed, attempts used, the gameplay as built (a turn, the rival, scoring, the end), the moves, what the example game asks, and whether the screen was built.
