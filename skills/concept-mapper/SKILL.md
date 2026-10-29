---
name: concept-mapper
description: Turn one extracted OpenStax section (content/extracted/<book>-<sec>.json) into a validated concept map (packs/concepts/<book>-<sec>.concepts.json) listing the section's concepts, their prerequisites and cited passages, every fact the section states (each with an exact quote), how answers about each concept are checked (an adapter, or its facts), the book's own worked examples as textbook checks, and out-of-scope topics. Use after the section is extracted and before writing adapters or designing a game.
---

# Concept Mapper

A concept map is a study guide for one section, written as data. Games, adapters and the teacher UI all read it, so it must be **true to the book and checkable**: every idea cites a passage, every number is one the book states, and every fact is an exact quote. It says nothing about any particular game.

**Golden example:** [packs/concepts/bio2e-12-2.concepts.json](../../packs/concepts/bio2e-12-2.concepts.json) (§12.2, built by hand). **Format:** [core/schema/concepts.schema.json](../../core/schema/concepts.schema.json).

## Rules
1. **Never invent a number.** Every value under `textbook_checks[].expect` must be a result the cited passage states. If the book gives no worked result, write no check. Add a `tolerance` only when the book itself gives the result as approximate ("approximately 3:1", a measured count); never to make a check easier to pass.
2. **Quote exactly.** A fact's `quote` is copied character for character from its passage's text, as printed by `show_passages.py`, including curly quotes (’ “ ”) and notation such as `C^RC^W`. Only whitespace may differ. Pick a short span: one clause or sentence.
3. **Cite only this section.** Every passage ID must come from this section's extract.
4. **Copy the learning objectives** from the extract, in order.
5. **Stay in scope.** Teach only what this section teaches. Topics later sections teach go in `scope.exclude`, and the map must not mention them.
6. **No misconceptions.** Don't list wrong ideas students might hold. They vary between schools, the book rarely states them, and invented ones would mislead the games. A wrong answer is simply one that doesn't match the adapter or the facts.

## Steps

1. **Read the section.**
   ```
   python skills/concept-mapper/scripts/show_passages.py content/extracted/<book>-<sec>.json --objectives
   python skills/concept-mapper/scripts/show_passages.py content/extracted/<book>-<sec>.json
   ```
   Use `--id <ids>` to reread passages and `--grep <text>` to find them.

2. **See what can already compute answers.**
   ```
   python skills/concept-mapper/scripts/list_adapters.py packs/adapters/<book>
   ```

3. **List the concepts.** A concept is one teachable idea, usually one per heading or learning objective; a section typically has 6–15. For each one, fill in:
   - `id` (kebab-case), `name`, and a one- or two-sentence `summary` paraphrasing the passages;
   - `objectives`: the indexes of the learning objectives it serves. Every objective needs at least one concept;
   - `passages`: every passage that teaches it, with the clearest one as `primary_passage`;
   - `prerequisites`: other concepts in this map it builds on;
   - `limits`: what its model deliberately leaves out, so games don't overreach.

4. **Choose each concept's answer source.**

   | The concept… | Set |
   |---|---|
   | involves a calculation, and a listed adapter computes it | `answer_source: "adapter"`, `adapter`, `problem_templates` (each `ask` must be in the adapter's `asks`), `textbook_checks` |
   | involves a calculation, but no adapter exists | `answer_source: "facts"`, `needs_adapter: "<snake_case_name>"`, `textbook_checks`, `facts`, `no_adapter_reason`. The adapter-writer picks this up |
   | is explained in words only | `answer_source: "facts"`, `facts`, `no_adapter_reason` |

   **Textbook checks.** One per result the book states. Every key except `passage`, `expect` and `tolerance` is an adapter input. Make inputs **self-contained** (for genetics, give the gene inline: `{"name", "alleles", "phenotypes"}`), so the adapter-writer doesn't have to guess anything. Under `expect`, use dotted paths into the result (`phenotype_ratio`, `by_sex.male.phenotypes`). For an existing adapter, use its output fields. For `needs_adapter`, choose clear names, which the adapter must then produce. Write fractions as strings (`"1/4"`) and ratios as `[[label, count], …]`.

5. **Write every fact.** Go through the section paragraph by paragraph and record **every factual claim it states**, each attached to the concept it supports, as `{id, claim, passage, quote}`. Facts are the concept's supporting material, so calculation concepts get facts too (definitions, conditions, examples), not only facts concepts. There's no target count: a long paragraph may give several facts, a short one none. Keep the `claim` close to the `quote`; the claim is what a game asks about, and the quote is the evidence shown to the student.

6. **Fill in the header.**
   - `schema_version: "0.3"`, `section` (number and title, from the extract);
   - `source`: the extract path, and `commit` from the extract's `source.commit`;
   - `license`: CC BY-NC-SA 4.0, with the extract's attribution;
   - `adapters: "packs/adapters/<book>"`;
   - `scope.exclude`: case-insensitive regexes for topics neighbouring sections teach, plus a `note` saying which sections.

7. **Validate until there are no errors.**
   ```
   validate-pack packs/concepts/<book>-<sec>.concepts.json
   ```
   Fix every error. Read the warnings:
   - "body paragraph … is not cited": cite it, or leave it if it really isn't teaching content;
   - "cited body paragraphs have no fact quoting them": go back to step 5 for each one listed. Leave it only if the paragraph states no fact (for example, it only introduces the next heading);
   - "facts only until adapter … exists": expected for `needs_adapter` concepts;
   - "checks were not run": expected until those adapters exist.

## Report
Say how many concepts there are and how many use each answer source, list the `needs_adapter` names (the adapter-writer's to-do list), and list any objectives that only fact concepts cover. Mention any passage you couldn't quote cleanly.

## Editing
A teacher may edit the map directly, or through the teacher UI. After any edit, rerun `validate-pack`. Never overwrite a concept map someone has edited unless you're asked to regenerate it.
