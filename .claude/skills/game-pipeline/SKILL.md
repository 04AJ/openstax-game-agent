---
name: game-pipeline
description: Turn an OpenStax Biology 2e section into a game in this repo's library without the Anthropic API, by orchestrating the agent skills (concept-mapper, adapter-writer, concept-game-mapper with game-idea-scout, screen-builder, pack-builder, engine-generator, instructions-writer), each in its own subagent, with the pipeline's deterministic checks between them and review checkpoints for the user. The run appears on the instructor Runs page as drafts to preview and approve. Use when asked to make, generate or build a game for a section in Claude Code, or to resume such a run.
---

Read [skills/game-pipeline/SKILL.md](../../../skills/game-pipeline/SKILL.md) in full and follow it. That file is the skill; this one only registers it with Claude Code.
