---
name: game-pack-pipeline
description: Run the whole pipeline for one OpenStax Biology 2e section (extract, concept map, adapters, game design, game), validating after every step and pausing at review checkpoints. Use when asked to turn a section into a game, or to resume or redo part of that process.
---

# Game Pack Pipeline

This skill only orchestrates. Each step is done by its own skill or script, and each produces a file that the next step reads. That's what makes the pipeline resumable and lets a person review or edit any step's output.

**Arguments:**
- **section**, such as `12.2`. Required.
- **book:** only `bio2e` for now.
- **stop after** one of `extract`, `concepts`, `adapters`, `design`, `game`. Default: `game`.
- **resume from** one of the same steps. Earlier outputs must already exist.
- **ref:** the commit of `openstax/osbooks-biology-bundle` to extract from. Default: the one the existing extracts use, `89c14e6d065606fdbe1e696ce2e8d9612a080147`.

`<sec>` below is the section with a dash (`12-2`); `<id>` is the game's slug.

## Steps

| # | Step | Done by | Output | Check |
|---|---|---|---|---|
| 1 | extract | `python skills/openstax-section-extractor/scripts/extract.py <section> --ref <ref>` | `content/extracted/bio2e-<sec>.json` | the script's own checks |
| 2 | concepts | the **concept-mapper** skill | `packs/concepts/bio2e-<sec>.concepts.json` | `validate-pack` on it |
| 3 | adapters | the **adapter-writer** skill, for each `needs_adapter` or unregistered adapter | `packs/adapters/bio2e/` | `validate-pack packs/adapters/bio2e/registry.json`, then the concept map again |
| 4 | design | the **concept-game-mapper** skill (with **game-idea-scout** as its fallback) | `packs/designs/<id>.design.json` | `validate-pack` on it |
| 5 | game | the **game-builder** skill | `games/<id>/` | `validate-pack games/<id>/game.json` |

### Step 4: asking the concept-game-mapper
That skill belongs to Xinghe and reads "the supplied chapter". Don't edit it. Supply:
- the **concept map**: its path, plus a short list of each concept's id, name, answer source, facts and misconceptions;
- the **cited passages' text** (`python skills/concept-mapper/scripts/show_passages.py <extract> --id …`);
- the **constraints:** introductory college biology students, a browser game, 15–20 minutes;
- the **output request:** "Return the design as JSON matching `core/schema/game-design.schema.json`. Every level's `concept`, `answer` (the concept's adapter, or some of its fact ids) and `misconception` must come from this concept map." Save it to `packs/designs/<id>.design.json`.

Its own rules still apply: the fit scoring, the shortcut audit, and handing off to game-idea-scout when its pool has no match.

## Checkpoints
Unless told to run straight through, stop after these steps, show the result, and wait:
- **After step 2 (concept map):** a person checks the concepts, facts and misconceptions. This is the most important review.
- **After step 3 (adapters):** list the new adapters awaiting approval. The pipeline may continue with unapproved adapters; the game will validate but warn that students can't play it until they're approved.
- **After step 4 (design):** a person checks the mechanic, the levels and the time budget.

## Hard stops
Stop and report why when any of these happens:
- the extract fails;
- the concept map still has errors after the concept-mapper's fixes;
- no concept has an answer source;
- the concept-game-mapper returns `no_match`, even after the scout;
- the design or the game still has errors after the builder's one retry.

A failed adapter is **not** a hard stop: that concept stays facts-only, and the pipeline continues.

## Resuming and edits
- When resuming from step N, validate every earlier output first, and stop if one has errors.
- **Never overwrite a file a person has edited** (check `git diff`, and a design's `edits` list) unless asked to regenerate it. If an upstream file changed, rerun the downstream steps from it instead.

## Report
For each step, give the file written, its `validate-pack` result, and anything waiting on a person: concept-map review, adapter approvals, design review. End with what's needed before students can play: approved adapters, plus the game SDK and server, which aren't built yet.
