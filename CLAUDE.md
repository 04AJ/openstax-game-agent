# openstax-game-agent

ELEC 631 (Rice, Fall 2026) team project by group ARKX (Adharsh Vanchinathan, Alan Johnson, Alex Lyon, Xinghe Chen). This repo is the **pipeline** that turns an OpenStax section into a playable educational game, using a chain of Claude skills with deterministic checks between them. The MVP covers [OpenStax Biology 2e](https://openstax.org/details/books/biology-2e) only; any OpenStax book is phase 2.

The repo holds no hand-built games. The earlier Founders prototype (§12.2) is on the `archive-founders` branch, and Xinghe's Little Alleles is on `xinghe`.

## The flow

```
section → extract → concept map → adapters → game design → game
```

| # | Step | Done by | Writes | Checked by |
|---|---|---|---|---|
| 1 | extract | `skills/openstax-section-extractor/scripts/extract.py` (a script, not a skill) | `content/extracted/bio2e-<sec>.json` | the script |
| 2 | concept map | `skills/concept-mapper` | `packs/concepts/bio2e-<sec>.concepts.json` | `validate-pack` |
| 3 | adapters | `skills/adapter-writer` | `packs/adapters/bio2e/<name>.py` + `registry.json` | `validate-pack registry.json` (the gate) |
| 4 | game design | `skills/concept-game-mapper` (Xinghe's), with `skills/game-idea-scout` as its fallback | `packs/designs/<id>.design.json` | `validate-pack` |
| 5 | game | `skills/game-builder` | `games/<id>/`: a web game, or a desktop (Electron) app if the design chose it | `validate-pack games/<id>/game.json` |

`skills/game-pack-pipeline` runs 1→5 with review checkpoints after 2, 3 and 4, hard stops, and resume. It asks the user for the platform (`web` or `desktop`) before the design step, and sends each failed check back to the skill that owns the failing file: an error reported as `<file>#<where>` belongs to that file. `<sec>` is the section with a dash (`12-2`).

## Layout

| Zone | Folders | Rule |
|---|---|---|
| Pipeline | `skills/` | LLM-driven. Writes only pipeline output. Helper scripts may import `core/` |
| Pipeline output | `content/`, `packs/`, `games/` | Files a teacher can review and edit. Never overwrite one a person edited unless asked |
| Core | `core/` | Hand-written, tested, deterministic, subject-agnostic. Imports nothing from the other zones |

- **`core/schema/`:** JSON Schemas for `concepts`, `adapters` (registry), `game-design`, `game` (manifest) and `explanation`.
- **`core/validation/`:** `validate-pack`. It recognises each file from its contents (a `kind` field, or a `concepts` list).
- **`core/adapters.py`:** the `AdapterProvider` interface that validation runs adapters through.
- **`core/runtime/`:** loads a book's generated adapters, scans their code (maths imports only, now including numpy, scipy and `random`), runs each in an isolated subprocess with a timeout, and hides unapproved ones unless `include_unapproved=True`.
- **`core/desktop/`:** the Electron wrapper. A desktop game includes an unchanged copy of it in `games/<id>/desktop/`.

## Rules
- **Never let the LLM write answer keys.** Each concept's `answer_source` is either:
  - `adapter`: computed by a generated adapter that reproduces every `textbook_check` (a result the book states); or
  - `facts`: claims whose `quote` appears word for word in the cited passage.

  Never edit a textbook check, `expect` value or `tolerance` to make an adapter pass. A `tolerance` is set only when the book's own result is approximate.
- **Every fact.** The concept mapper records every factual claim the section states, attached to the concept it supports. Validation lists cited paragraphs that no fact quotes.
- **No misconceptions.** Concept maps and designs don't list misconceptions: they vary by school, the book rarely states them, and invented ones mislead. A wrong answer is one that doesn't match the adapter or the facts.
- **Approval is a person's job.** Generated adapters are registered with `"approved": false`. Never set it to `true`.
- **Games do no science.** They get answers, facts, passages and logging only through the game SDK (contract: [skills/game-builder/references/sdk.md](skills/game-builder/references/sdk.md)). The AI never predicts: a "prediction" is the student's answer, graded against the adapter's exact result before any sample is shown.
- **Chance comes from the SDK.** Science outcomes come from `sdk.run` samples (no limit on how many), and game mechanics use `sdk.random`. `validate-pack` rejects any other random call in a game's own code, plus direct networking, dynamic code and remote scripts. An adapter that simulates must seed itself; the gate runs every check twice.
- **Libraries are welcome.** Games may use any third-party library copied into `vendor/`, which isn't scanned. Adapters may use numpy and scipy.
- **Platform is the user's choice:** `web` or `desktop` (Electron), set in the design. Both use the same game files.
- **Provenance.** Every concept, fact and textbook check cites passage IDs that exist in the section's extract.
- **Scope.** Each concept map lists the topics its section doesn't teach in `scope.exclude`. They may not appear anywhere outside exact quotes, including in games.
- **Xinghe's skills** (`concept-game-mapper`, `game-idea-scout`) are used unchanged. `game-pack-pipeline` hands the concept map to his mapper as "the supplied chapter" and asks for a design in `core/schema/game-design.schema.json`. Don't edit his files without his agreement.
- **License.** Biology 2e is CC BY-NC-SA 4.0. Everything derived from it carries the attribution and stays non-commercial and share-alike.
- **Default branch:** `master`, not `main`.

## Extraction
`python skills/openstax-section-extractor/scripts/extract.py 12.2 --ref 89c14e6d065606fdbe1e696ce2e8d9612a080147` writes `content/extracted/bio2e-12-2.json` (81 passages, deterministic).
- **Source:** `openstax/osbooks-biology-bundle`, module `m66487`, pinned to that commit.
- **Passage IDs** are the native CNXML element IDs (such as `fs-id1404094`). Cite those.
- **Text** keeps the book's curly quotes (’ “ ”), so a terminal may display them as `�`. Quotes in facts must keep them exactly.

## Storage
Content stays as validated JSON files: extracts, concept maps, adapter registries, designs and game manifests. There's no vector DB or graph DB.
- One section (about 77 KB, 15–20k tokens) fits in context, so retrieval adds nothing.
- The concept map already links concepts to passages, adapters and facts.

Runtime data that needs real queries (play events, the learner model) goes in SQLite under `data/` (gitignored) once the server exists.

## Commands
```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"            # macOS/Linux: .venv/bin/python
.venv/Scripts/python -m pytest                              # 79 tests
.venv/Scripts/validate-pack <concept map | registry.json | design.json | game.json> ...
.venv/Scripts/python skills/concept-mapper/scripts/show_passages.py <extract> [--id IDs | --grep TEXT | --objectives]
.venv/Scripts/python skills/concept-mapper/scripts/list_adapters.py packs/adapters/<book>
```

Tests use the skills' own examples as fixtures (`tests/conftest.py` builds a small repo copy from them), so changing an example changes the tests.

## Current status
- **Built:** the extractor; the `concept-mapper`, `adapter-writer`, `game-builder` and `game-pack-pipeline` skills; Xinghe's two skills; and `core/` (concept map schema 0.3 with facts, the adapter runtime and gate, the design and game checks, and the desktop wrapper).
- **Golden example:** `packs/concepts/bio2e-12-2.concepts.json`, built by hand. It has 9 adapter concepts and 3 facts concepts, with 104 facts quoted from every paragraph that states one (the only paragraph without a fact, `fs-id1703217`, is a review question). It validates with 0 errors. Its 22 textbook checks are reported as "not run" until `packs/adapters/bio2e/` exists.
- **Xinghe is changing** "Retain one interaction across levels" in his `concept-game-mapper` (per-level interactions). `game-builder` step 3 still says "plan one interaction" until then.
- **Not built:** the game SDK (`core/sdk/game-sdk.js`) and the `server/` behind it. Generated games validate but can't be played.
- **Next:**
  1. Run `adapter-writer` to regenerate §12.2's 8 adapters, so all 22 textbook checks pass.
  2. Run the full pipeline on a new section.
  3. Build the SDK and the server.
