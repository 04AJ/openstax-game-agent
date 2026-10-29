---
name: adapter-writer
description: Write a small Python adapter that computes answers for a calculation concept in a concept map (one marked `needs_adapter`, or one whose adapter isn't registered yet), and accept it only if it reproduces every result the book states in that concept's textbook checks. If it can't, the concept stays facts-only. Use after concept-mapper and before game design.
---

# Adapter Writer

An adapter is the calculator behind a concept: `run(inputs) -> dict`. Games get every number from adapters, never from an LLM. Writing one is your job; **deciding whether it's right is not**: the gate in `validate-pack` reruns it against the results the book itself states.

**Example:** [examples/incomplete_dominance.py](examples/incomplete_dominance.py) and [examples/registry.json](examples/registry.json). **Format:** [core/schema/adapters.schema.json](../../core/schema/adapters.schema.json).

## Rules
1. **Never edit a textbook check, an `expect` value or a `tolerance` to make the gate pass.** Those are the book's answers. If the adapter disagrees with them, the adapter is wrong.
2. **Compute the rule; don't look up answers.** If the expected values were deleted, the adapter must still produce them. No tables of results keyed by the checks' inputs.
3. **Safe imports only.** `fractions`, `math`, `statistics`, `random`, `itertools`, `collections`, `functools`, `dataclasses`, `re`, `typing`, `numpy` and `scipy`; use the libraries rather than reimplementing them. No files, network, `eval`, `getattr` or dunder attributes. The gate's code scan rejects them.
4. **Exact when possible, simulated only when necessary.** Prefer an exact calculation: probabilities as fraction strings (`"1/4"`, `"1"`), ratios as `[[label, count], …]` in lowest terms. Simulate (sampling many times) only when an exact answer is impractical *and* the concept's checks carry a `tolerance` because the book's own result is approximate. A simulating adapter must **seed** its randomness (for example from the inputs), so the same inputs always give the same result. The gate runs every check twice and rejects an adapter whose results differ.
5. **Plain JSON out.** Return dicts keyed by readable labels; convert numpy values with `.item()` or `.tolist()`. Raise `ValueError` with a clear message for bad inputs.
6. **Never approve.** New adapters are registered with `"approved": false`. Only a person reviews and approves them.

## Steps

1. **Find the work.** In the concept map, these need an adapter:
   - concepts with `needs_adapter`;
   - adapter-source concepts whose adapter isn't registered, which `validate-pack` reports as "not run" or "unknown adapter".

   Group concepts that need the same calculation, so one adapter serves them all.

2. **Check there is evidence.** The concept needs at least one textbook check. With none, nothing can verify an adapter: **stop for that concept**, leave it facts-only, and report it.

3. **Read the inputs and expected outputs.** Read the concept's passages (`python skills/concept-mapper/scripts/show_passages.py <extract> --id <ids>`) and every textbook check. The `expect` paths fix your output field names; the other keys (except `passage` and `tolerance`) fix your inputs. If a check names an example (such as `"gene": "pea_seed_color"`) instead of spelling it out, define it in an `EXAMPLES` dict, using only what the book says about it.

4. **Write `packs/adapters/<book>/<name>.py`.**
   - Start with a docstring saying what it computes, which passages it's based on, its inputs, and its output fields.
   - Then `def run(inputs):`, plus small private helpers. Keep it under about 200 lines.

5. **Register it** in `packs/adapters/<book>/registry.json`. Create the file if needed with `"kind": "adapter-registry"`, `"schema_version": "0.1"` and `"book"`. Each entry has:
   - `name`, `file`, `description`;
   - `asks`: the question types it answers;
   - `inputs`;
   - `sample_field`: the outcome → probability map a game may sample, if any;
   - `used_by`: one `{concept_map, concept}` per concept;
   - `"generated": true`, `"approved": false`.

6. **Run the gate.**
   ```
   validate-pack packs/adapters/<book>/registry.json
   ```
   - **Passes** (only the "not yet approved" warning): go to step 7.
   - **Fails:** read every error, fix the **adapter** (rule 1), and run it again. You get **one** retry. If it still fails, delete the file and its registry entry, leave the concept facts-only, and report the errors.
   - **Fails because a check looks wrong** (the book seems to state a different result from the one recorded): don't change it. Report it to the pipeline as a concept-map problem, so the concept-mapper rereads that passage.

7. **Switch the concept over.** In the concept map:
   - set `answer_source: "adapter"` and `adapter: "<name>"`;
   - remove `needs_adapter` and `no_adapter_reason`;
   - add `problem_templates` whose `ask` values are in the adapter's `asks`;
   - keep its facts.

   Then run `validate-pack` on the concept map, which now reruns its checks through the adapter.

## Report
For each concept, say whether its adapter was accepted or rejected (with the gate's errors), or skipped for lack of textbook checks. End with the review step for a person:

> Approve an adapter by reading its code against the cited passages, confirming it computes the rule rather than looking up answers, then setting `"approved": true` and `"approved_by": "<name>"` in the registry. Students never see an unapproved adapter.
