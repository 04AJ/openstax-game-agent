---
name: engine-fit-judge
description: Judge which of this repo's game engines suit part of OpenStax Biology 2e - rank every engine with a reason and whether it fits, and optionally suggest a new kind of game - as data/skill-jobs/rank-<scope>/fit.response.json, checked against the deterministic pre-score. Use when the game-research skill hands over a `fit` task, usually in a subagent.
---

# Engine Fit Judge

The pre-score (`rank_engines`) already says how much of each engine's content this part of the book can supply. This agent judges the gameplay: which engines suit the sections' learning objectives, in order, with reasons.

**Instructions:** [prompt.md](prompt.md), the rules the ranking check (`claude_ranking` in `core/pipeline/engine_fit.py`) enforces. Editing them changes the API path too.

## Inputs
From the **game-research** skill: the job folder and the command, `run-pipeline rank "<scope>" --claude`. The task file `fit.task.md` holds the instructions, then the **Request**: the scope's sections (objectives, fact kinds, calculators) and every engine with its content, pre-score and sections. The schema is `fit.schema.json`.

## Steps
1. **Read** [prompt.md](prompt.md) and the task file.
2. **Write** `fit.response.json`: every engine ranked exactly once, each with a reason. An engine whose pre-score is 0 can't fit.
3. **Check** by running the same command again. On `REJECTED fit`, fix every problem and check again (2 attempts).
4. **Stop** when it prints the ranking, or on `FAILED`.

## Report
To the orchestrator: the ranking with each engine's fit and reason, and any new kind of game you suggested.
