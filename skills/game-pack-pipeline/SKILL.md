---
name: game-pack-pipeline
description: Run the whole pipeline for one OpenStax Biology 2e section (extract, concept map, adapters, game design, game), validating after every step, pausing at review checkpoints, and sending any error back to the step that owns it. Use when asked to turn a section into a game, or to resume or redo part of that process.
---

# Game Pack Pipeline

This skill only orchestrates. Each step is done by its own skill or script, and each produces a file that the next step reads. That's what makes the pipeline resumable, lets a person review or edit any step's output, and lets an error go back to the step that caused it.

**Arguments:**
- **section**, such as `12.2`. Required.
- **book:** only `bio2e` for now.
- **platform:** `web` (a browser game) or `desktop` (an Electron app). If it isn't given, **ask the user before step 4**, suggesting `web`.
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
- the **concept map**: its path, plus a short list of each concept's id, name, answer source, adapter and facts;
- the **cited passages' text** (`python skills/concept-mapper/scripts/show_passages.py <extract> --id …`);
- the **constraints:** introductory college biology students, the chosen **platform**, 15–20 minutes;
- the **output request:** "Return the design as JSON matching `core/schema/game-design.schema.json`, with `platform` set to `<platform>`. Every level's `concept` and `answer` (the concept's adapter, or some of its fact ids) must come from this concept map. Where a level uses chance, say where and why in its `randomness`. Don't include misconceptions; the format has no field for them." Save it to `packs/designs/<id>.design.json`.

Its own rules still apply: the fit scoring, the shortcut audit, and handing off to game-idea-scout when its pool has no match.

## When a check fails: send it back to the owner
After any step, read every `validate-pack` error and find the file it belongs to. An error reported as `<file>#<where>` belongs to `<file>`; anything else belongs to the file being validated. Then hand the error to the skill that owns that file:

| The error belongs to… | Owner | Typical cause |
|---|---|---|
| `content/extracted/…` | the extract script (rerun it) | missing or stale extract |
| `packs/concepts/….concepts.json` | **concept-mapper** | quote not word for word, unknown passage, scope term, a textbook check the adapter-writer reports as wrong |
| `packs/adapters/<book>/registry.json`, or an adapter that's unregistered or failing | **adapter-writer** | adapter disagrees with the book, unsafe import, not deterministic |
| `packs/designs/<id>.design.json` | **concept-game-mapper** | unknown fact or adapter in a level, score below the selection rule |
| `games/<id>/…` | **game-builder** | randomness outside the SDK, missing file, edited desktop wrapper |

A design that needs something the concept map lacks (a fact it doesn't record, a calculation without an adapter) goes to **concept-mapper**, then **adapter-writer** if there's a calculation.

After the owner fixes its file, **rerun every step after it**, since they may depend on what changed. Limit this to **two round trips per file**; if the same file fails a third time, stop and report. Never fix a file by editing it yourself: always go through its owner.

## Checkpoints
Unless told to run straight through, stop after these steps, show the result, and wait:
- **After step 2 (concept map):** a person checks the concepts and facts. This is the most important review.
- **After step 3 (adapters):** list the new adapters awaiting approval. The pipeline may continue with unapproved adapters; the game will validate but warn that students can't play it until they're approved.
- **After step 4 (design):** a person checks the mechanic, the levels, the platform and the time budget.

## Hard stops
Stop and report why when any of these happens:
- the extract fails;
- no concept has an answer source;
- the concept-game-mapper returns `no_match`, even after the scout;
- a file still fails after two round trips to its owner.

A failed adapter is **not** a hard stop: that concept stays facts-only, and the pipeline continues.

## Resuming and edits
- When resuming from step N, validate every earlier output first, and send any errors back to their owners before continuing.
- **Never overwrite a file a person has edited** (check `git diff`, and a design's `edits` list) unless asked to regenerate it. If a person's edit causes an error, report it to them instead of sending it to the owner skill.

## Report
For each step, give the file written, its `validate-pack` result, any errors sent back and how they were resolved, and anything waiting on a person: concept-map review, adapter approvals, design review. End with what's needed before students can play: approved adapters, plus the game SDK and server, which aren't built yet. For `desktop`, the Electron wrapper also needs that server.
