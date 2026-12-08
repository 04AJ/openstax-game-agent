---
name: pack-builder
description: Write the game content (a pack) for one section and an existing engine in a game-pipeline job (data/skill-jobs/<job>/pack.response.json) - the engine's items, each naming textbook facts or calculator inputs - and keep fixing it until the pipeline's checks and the engine's own gates pass. Use when the game-pipeline skill hands over a `pack` task, usually in a subagent.
---

# Pack Builder

The content of one game: a section's concepts made into an engine's cards, challenges or levels. Answers are never written here: a pack names textbook facts or calculator inputs, and the engine reads the answer from them.

**Instructions:** [generated.md](generated.md), for any engine. The pack is checked by the engine's own gates (its `validate_pack`, simulated games, the selected concepts). Editing it changes the API path too.

## Inputs
From the **game-pipeline** skill: the job id and folder, `data/skill-jobs/<job>/`. The task file `pack.task.md` holds the instructions, then the **Request**: the concept map, the selected concepts, the instructor's title and theme, the fields code fills in, and the engine's `engine.py`, pack schema and example pack. The schema is `pack.schema.json`.

## Steps
1. **Read** the instructions and the whole task file (in parts if long). Read the engine's `engine.py` and `validate_pack` in the Request: they decide what passes.
2. **Use only the selected concepts** and the facts of those concepts, by id. Cite passages of each item's own concept.
3. **Write** `pack.response.json`: one JSON object, the whole pack, without the fields code fills in.
4. **Check** with the command the orchestrator gave you (normally `.venv/Scripts/run-pipeline step <job>`). The pack has passed when the output shows `pack ok` and READY. On `REJECTED pack`, fix every problem (also in `pack.feedback.md`), write the whole pack again, and check again. Simulated games can take a little while.
5. **Stop** when the pack passes, or on `FAILED`. Never write another task's response.

## Report
To the orchestrator: passed or failed, attempts used, what the pack contains (its items, and the concepts they use), any concepts left out, and any warnings.
