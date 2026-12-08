"""Each pipeline agent's instructions live in its skill (skills/<skill>/), not in the code.

The API path sends this text as the agent's system prompt; in Claude Code the same skill is
followed directly (core/pipeline/handoff.py writes the text into the task file too). So a change
to an agent's rules is made once, in its skill folder, and both paths get it.

    skills/concept-mapper/prompt.md       core/pipeline/concept_map.py
    skills/adapter-writer/prompt.md       core/pipeline/adapter_writer.py
    skills/pack-builder/founders.md       core/pipeline/builders/founders.py
    skills/pack-builder/generated.md      core/pipeline/builders/generated.py
    skills/screen-builder/prompt.md       core/pipeline/screen_builder.py
    skills/engine-generator/prompt.md     core/pipeline/engine_gen.py
    skills/instructions-writer/prompt.md  core/pipeline/instructions_gen.py   ({min_steps} ... placeholders)
    skills/engine-fit-judge/prompt.md     core/pipeline/engine_fit.py
    skills/game-researcher/prompt.md      core/pipeline/game_research.py      ({kinds}, {calculators})
"""

from __future__ import annotations

from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2] / "skills"


def skill_prompt(skill: str, name: str = "prompt.md", **values: object) -> str:
    """The instructions in skills/<skill>/<name>, with each {key} in `values` filled in. Other
    braces are left as they are (prompts quote JSON)."""
    text = (SKILLS / skill / name).read_text(encoding="utf-8")
    text = text[:-1] if text.endswith("\n") else text  # the file ends with a newline; the prompt doesn't
    for key, value in values.items():
        text = text.replace("{" + key + "}", str(value))
    return text
