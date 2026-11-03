---
name: instructions-writer
description: Write the how-to-play instructions (how_to_play steps, move_names, gameplay_loop, win_condition) for a generated engine that has none, as data/skill-jobs/instructions-<engine>-v<n>/instructions.response.json, and keep fixing them until the instructions gate and the engine's sandbox gates pass. Use when the game-pipeline skill hands over an `instructions` task, usually in a subagent.
---

Read [skills/instructions-writer/SKILL.md](../../../skills/instructions-writer/SKILL.md) in full and follow it. That file is the skill; this one only registers it with Claude Code.
