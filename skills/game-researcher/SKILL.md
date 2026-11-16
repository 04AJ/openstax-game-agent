---
name: game-researcher
description: Research new kinds of game for part of OpenStax Biology 2e on the web and write two or three engine briefs (genre, gameplay, content, how answers are derived, objectives in the book's words, screen, why it fits, sources) as data/skill-jobs/research-<scope>/research.response.json, citing only URLs its own searches returned. Use when the game-research skill hands over a `research` task, usually in a subagent.
---

# Game Researcher

When no engine fits, this agent proposes new kinds of game grounded in what the sections can supply. A brief is what the **engine-generator** builds from, after the instructor approves it.

**Instructions:** [prompt.md](prompt.md) (`{kinds}` and `{calculators}` are filled in per scope), the rules the research check (`research_new_game` in `core/pipeline/game_research.py`) enforces. Editing them changes the API path too.

## Inputs
From the **game-research** skill: the job folder and the command, `run-pipeline research "<scope>"`. The task file `research.task.md` holds the instructions, then the **Request**: the scope's sections and the ranking, with why nothing fit. The schema is `research.schema.json`.

## Steps
1. **Read** [prompt.md](prompt.md) and the task file.
2. **Search** with WebSearch, as the instructions describe (game-based learning studies, classroom games for the topic, well-known turn-based games), at most about 8 searches.
3. **Log every URL** each search returned, cited or not, in `research.searched.json` (a JSON list), before writing the briefs. Cite only URLs in that list, and never add one you didn't see in a result: the check trusts this log.
4. **Write** `research.response.json`: two or three briefs, best first, each a different genre, with objectives copied word for word from the Request.
5. **Check** by running the same command again. On `REJECTED research`, fix every problem and check again (2 attempts).
6. **Stop** when it saves the briefs (`research.json`), or on `FAILED`.

## Report
To the orchestrator: each brief's name, genre, what it's made of, the gameplay in a sentence or two, why it fits, and how many searches you ran.
