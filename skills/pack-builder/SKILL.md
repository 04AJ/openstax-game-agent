---
name: pack-builder
description: Write the game content (a pack) for one section and an existing engine in a game-pipeline job (data/skill-jobs/<job>/pack.response.json) - a Founders pack (species, habitats, crosses from the genetics calculator) or a pack for a generated engine (items that name textbook facts) - and keep fixing it until the pipeline's checks and the engine's own gates pass. Use when the game-pipeline skill hands over a `pack` task, usually in a subagent.
---

# Pack Builder

The content of one game: a section's concepts made into an engine's habitats, cards or challenges. Answers are never written here: a pack names textbook facts or calculator inputs, and the engine reads the answer from them.

**Instructions**, one per kind of engine (the task file says which applies):
- [founders.md](founders.md): Founders, checked by `validate_pack` (provenance, calculator answers recomputed, scope, solvability).
- [generated.md](generated.md): any generated engine, checked by the engine's own gates (its `validate_pack`, simulated games, the selected concepts).

Editing them changes the API path too.

## Inputs
From the **game-pipeline** skill: the job id and folder, `data/skill-jobs/<job>/`. The task file `pack.task.md` holds the instructions, then the **Request**: the concept map, the selected concepts, the instructor's title and theme, the fields code fills in, and a reference (the golden §12.2 Founders pack, or the engine's `engine.py`, pack schema and example pack). The schema is `pack.schema.json`.

## Steps
1. **Read** the applicable instructions and the whole task file (in parts if long). For a generated engine, read its `engine.py` and `validate_pack` in the Request: they decide what passes.
2. **Use only the selected concepts** and the facts of those concepts, by id. Cite passages of each item's own concept.
3. **Write** `pack.response.json`: one JSON object, the whole pack, without the fields code fills in.
4. **Check** with the command the orchestrator gave you (normally `.venv/Scripts/run-pipeline step <job>`). The pack has passed when the output shows `pack ok` and READY. On `REJECTED pack`, fix every problem (also in `pack.feedback.md`), write the whole pack again, and check again. Simulated games can take a little while.
5. **Stop** when the pack passes, or on `FAILED`. Never write another task's response.

## Report
To the orchestrator: passed or failed, attempts used, what the pack contains (habitats or items, and the concepts they use), any concepts left out, and any warnings.
