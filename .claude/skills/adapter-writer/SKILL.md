---
name: adapter-writer
description: Write a generated adapter (a small Python calculator) for a concept the concept map marks `needs_adapter`, in a game-pipeline job (data/skill-jobs/<job>/adapter-<name>.response.json), and keep fixing it until the gate passes - it must reproduce every result the book states in that concept's textbook checks. Use when the game-pipeline skill hands over an `adapter-<name>` task, usually in a subagent.
---

Read [skills/adapter-writer/SKILL.md](../../../skills/adapter-writer/SKILL.md) in full and follow it. That file is the skill; this one only registers it with Claude Code.
