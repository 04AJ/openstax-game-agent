---
name: adapter-writer
description: Write a generated adapter (a small Python calculator) for a concept the concept map marks `needs_adapter`, in a game-pipeline job (data/skill-jobs/<job>/adapter-<name>.response.json), and keep fixing it until the gate passes - it must reproduce every result the book states in that concept's textbook checks. Use when the game-pipeline skill hands over an `adapter-<name>` task, usually in a subagent.
---

# Adapter Writer

An adapter is the calculator behind a concept no hand-written calculator covers: `run(inputs) -> dict`. Games get every number from adapters, never from an LLM. Writing one is your job; **deciding whether it's right is not**: the gate (`core/validation/registry.py`) reruns it against the results the book itself states.

**Instructions:** [prompt.md](prompt.md), the same text the API path sends as this agent's system prompt (`core/pipeline/adapter_writer.py`). Editing it changes both paths.

**Worked example (§12.3):** [examples/two_gene_cross.py](examples/two_gene_cross.py), its [registry entry](examples/registry.json), and the concept map whose checks gate it, [examples/bio2e-12-3.concepts.json](examples/bio2e-12-3.concepts.json). **Registry format:** [core/schema/adapters.schema.json](../../core/schema/adapters.schema.json).

## Inputs
From the **game-pipeline** skill: the job id and folder. Your task file is `adapter-<name>.task.md`: the instructions, then the **Request** with the concepts this adapter serves, their textbook checks, the cited passages, and the worked example. The schema is `adapter-<name>.schema.json`.

## Steps
1. **Read** [prompt.md](prompt.md) and the task file. To reread a passage, use `python skills/concept-mapper/scripts/show_passages.py <job folder>/rehearsal/extract.json --id <ids>` rather than the whole task file. `python skills/concept-mapper/scripts/list_adapters.py` lists the adapters already registered.
2. **Work out the rule** from the passages. The checks fix your input names (their keys other than `passage`, `expect`, `tolerance`) and output names (the dotted paths in `expect`).
3. **Write the code** to a file in the job folder (`<name>.py`) and try it on each check yourself:
   ```
   .venv/Scripts/python -c "import json, runpy; run = runpy.run_path('<job folder>/<name>.py')['run']; print(json.dumps(run({...the check's inputs...}), indent=1))"
   ```
4. **Write** `adapter-<name>.response.json`, giving the code as `{"$file": "<name>.py"}`.
5. **Check** with `.venv/Scripts/run-pipeline step <job>`. On `REJECTED adapter-<name>`, read `adapter-<name>.feedback.md`, fix the **adapter** (never a check), and check again.
6. **Stop** when the step moves past `adapter-<name>`, or when no attempts are left. A rejected adapter isn't a failed run: its concepts stay facts-only.

## Rules
1. **Never edit a textbook check, an `expect` value or a `tolerance`**, in the task or the concept map. Those are the book's answers. If you think a check misreads the book, say so in your report: it goes back to the concept-mapper.
2. **Compute; don't look up.** No answers keyed by the checks' inputs, and no stated result copied into the code.
3. **Never approve, and never edit `packs/adapters/`.** The pipeline saves your adapter there with `"approved": false`; only a person approves it.
4. Write nothing for any other task.

## Report
To the orchestrator: accepted or rejected (with the gate's last problems), attempts used, what the adapter computes and its inputs, and anything that looked wrong in a textbook check. End with the review step for a person:

> Approve an adapter by reading its code (`packs/adapters/bio2e/<name>.py`) against the cited passages, confirming it computes the rule rather than looking up answers, then setting `"approved": true` and `"approved_by": "<name>"` in `packs/adapters/bio2e/registry.json`. Students never get an unapproved adapter, and changing its code withdraws the approval.
