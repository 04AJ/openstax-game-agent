---
name: engine-generator
description: Write a new kind of game (an engine) in a game-pipeline job (data/skill-jobs/<job>/engine.response.json) - engine.py (a BaseGame subclass and validate_pack), its pack schema, an example pack for the section, the React screen ui/Game.tsx, and how-to-play instructions - and keep fixing it until the sandbox gates (conformance, the example pack, simulated games, grounding, instructions, the screen build) pass. Use when the game-pipeline skill hands over an `engine` task, usually in a subagent.
---

Read [skills/engine-generator/SKILL.md](../../../skills/engine-generator/SKILL.md) in full and follow it. That file is the skill; this one only registers it with Claude Code.
