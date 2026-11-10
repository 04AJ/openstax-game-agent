---
name: game-research
description: Find the best kind of game for part of OpenStax Biology 2e (a section, chapter, unit or topic) in Claude Code without the Anthropic API, by orchestrating the engine-fit-judge and game-researcher skills in subagents - rank this repo's engines by fit, and always research new kinds of game on the web as checked engine briefs for the game-pipeline skill to build. Use when asked which game suits a section, or to research or suggest a new kind of game.
---

# Game Research (in Claude Code)

This is the Generate page's **Find the best-fitting kind of game** and **Research a new kind of game**. It only orchestrates: the free pre-score comes from code, and each judgment is written by its agent skill in a subagent, checked by the same code as on the API (`core/pipeline/engine_fit.py`, `core/pipeline/game_research.py`). Run the command as `.venv/Scripts/run-pipeline` on Windows (`.venv/bin/run-pipeline` on macOS/Linux).

**Arguments:** the **scope**: a section (`12.2`), a chapter (`12` or `chapter 12`), a unit (`unit 3`), or a topic (`blood types`).

## Steps

| # | Step | Done by | Writes (in `data/skill-jobs/…`) | Checked by |
|---|---|---|---|---|
| 1 | pre-score | `run-pipeline rank "<scope>"` | nothing | deterministic |
| 2 | fit judgment (optional, recommended) | the **engine-fit-judge** skill | `rank-<scope>/fit.response.json` | every engine ranked once; no fit at pre-score 0 |
| 3 | research (always) | the **game-researcher** skill | `research-<scope>/research.response.json`, `research.searched.json` | the brief schema, sources from its own searches, objectives word for word, distinct genres |

1. **Rank:** `run-pipeline rank "<scope>"` prints every engine's pre-score and reason, instantly.
2. **Judge:** `run-pipeline rank "<scope>" --claude` prints `WAITING fit`. Hand it to the **engine-fit-judge** skill in a subagent (the Agent tool, type `general-purpose`):
   > Follow the `engine-fit-judge` skill: read `skills/engine-fit-judge/SKILL.md` in full and do what it says. Your task file is `<task file>`; write `fit.response.json` beside it. Check it with `.venv/Scripts/run-pipeline rank "<scope>" --claude` until it prints the ranking or no attempts are left. Reply with the skill's Report.
3. **Research**, always, even when an engine fits: the user compares new designs with the ranking. `run-pipeline research "<scope>"` prints `WAITING research`. Hand it to the **game-researcher** skill the same way, checking with `.venv/Scripts/run-pipeline research "<scope>"`. When it passes, the briefs are in the job's `research.json`.
4. **Show the ranking and the briefs** to the user: for each brief its name, genre, what it's made of (fact kinds, calculators), the gameplay, its screen design, why it fits, and its sources. Ask which to build (a brief, or an existing engine from the ranking) and for which section (a game covers one section).
5. **Hand off** to the **game-pipeline** skill with the research job and proposal number:
   ```
   run-pipeline new --research research-<scope> --proposal <n> --section <number> --title "<title>"
   ```

## Rules
1. **Only orchestrate.** The judgments and briefs are their agent skills' work.
2. **Sources must be real.** A brief cites only URLs its own searches returned, as logged in `research.searched.json`.
3. **Nothing is built until the user picks a brief.**

## Report
The ranking (best first, with each fit and reason), the briefs with their sources, and the build command for the one the user chose.
