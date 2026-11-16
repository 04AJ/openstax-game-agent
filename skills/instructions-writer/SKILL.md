---
name: instructions-writer
description: Write the how-to-play instructions (how_to_play steps, move_names, gameplay_loop, win_condition) for a generated engine that has none, as data/skill-jobs/instructions-<engine>-v<n>/instructions.response.json, and keep fixing them until the instructions gate and the engine's sandbox gates pass. Use when the game-pipeline skill hands over an `instructions` task, usually in a subagent.
---

# Instructions Writer

An engine can't be approved without instructions on how to play. Engines written by the **engine-generator** already have them; this is for older ones. The result is saved as the engine's next draft version.

**Instructions:** [prompt.md](prompt.md) (`{min_steps}` and the other placeholders are filled in from `core/instructions.py`), the rules the instructions gate (`core/instructions.py`) enforces. Editing them changes the API path too.

## Inputs
From the **game-pipeline** skill: the job folder and the command it was started with, `run-pipeline instructions <engine-id>`. The task file `instructions.task.md` holds the instructions, then the **Request**: the engine's manifest, `engine.py`, `ui/Game.tsx`, and the reference engines' instructions. The schema is `instructions.schema.json`.

## Steps
1. **Read** [prompt.md](prompt.md) and the task file. Describe what the code does, by the names its screen gives each move.
2. **Write** `instructions.response.json`.
3. **Check** by running the same command again (`.venv/Scripts/run-pipeline instructions <engine-id>`). It runs every gate on a pack the engine already has. On `REJECTED instructions`, fix every problem and check again.
4. **Stop** when it saves the new draft version, or on `FAILED`.

## Report
To the orchestrator: passed or failed, attempts used, and the engine version saved.
