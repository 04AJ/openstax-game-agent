---
name: concept-mapper
description: Write the concept map for one OpenStax Biology 2e section in a game-pipeline job (data/skill-jobs/<job>/concepts.response.json) - its concepts, every fact the section states with a word-for-word quote, calculators where one computes the answers, and out-of-scope terms - and keep fixing it until the pipeline's checks pass. Use when the game-pipeline skill hands over a `concepts` task, usually in a subagent.
---

# Concept Mapper

The first agent of a run. Games answer only from this map's facts (or a calculator), so it has to be the textbook's own words. On the API the same instructions are the agent's system prompt; here you follow them yourself.

**Instructions:** [prompt.md](prompt.md). These are the rules the checks enforce (`validate_concepts` in `core/validation/validate.py`). Editing them changes the API path too.

## Inputs
From the **game-pipeline** skill: the job id and its folder, `data/skill-jobs/<job>/`. The task file `concepts.task.md` holds the same instructions, then the **Request**: every passage of the section with its ID, the calculators `core/calculators` offers, the fields code fills in, and two worked examples (§10.2 facts only; §12.2 facts plus the genetics calculator). The schema is `concepts.schema.json`.

## Steps
1. **Read** [prompt.md](prompt.md) and the whole task file. It is about 130 KB, so read it in parts. Study the worked examples: they are what a passing map looks like. To reread passages later, use the helper instead of the task file: `python skills/concept-mapper/scripts/show_passages.py <job folder>/rehearsal/extract.json --id <ids>` (or `--grep "<words>"`, or `--objectives`). `python skills/concept-mapper/scripts/list_adapters.py` lists every calculator operation and generated adapter. [skills/adapter-writer/examples/bio2e-12-3.concepts.json](../adapter-writer/examples/bio2e-12-3.concepts.json) shows `needs_adapter` concepts with their textbook checks.
2. **Map the section.** Concepts first (one per teachable idea, each citing its passages and learning objectives), then the facts for every paragraph that states one, then `out_of_scope`. No misconceptions (the instructions say why).
3. **Quote exactly.** Copy each quote from the passage text in the task file, character for character, including curly quotes (’ “ ”). Every value in a fact's `fields` must appear inside its quote.
4. **Write** `concepts.response.json`: one JSON object, the whole map. Leave out the fields the Request says code fills in.
5. **Check** with the command the orchestrator gave you (normally `.venv/Scripts/run-pipeline step <job>`). The concepts stage has passed when the output shows `concepts ok` (and is now waiting for the next task, or READY). On `REJECTED concepts`, fix **every** problem listed (also in `concepts.feedback.md`), write the whole map again, and check again. When a quote isn't in its passage, fix the quote, never the passage.
6. **Stop** when the concepts stage passes, or on `FAILED` (no attempts left). Never write another task's response.

## Report
To the orchestrator: passed or failed, attempts used, the number of concepts and facts, which concepts have a calculator, which need an adapter (with how many textbook checks each), any warnings `step` printed, and anything a person should look at (a paragraph you were unsure how to quote, a concept with no facts).
