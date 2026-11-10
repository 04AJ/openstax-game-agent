"""Each agent's instructions live in its skill folder, and both the API and Claude Code use them."""

import re
from pathlib import Path

import pytest

from core.pipeline import build_concept_map
from core.pipeline.extract import extract_section
from core.pipeline.prompts import SKILLS, skill_prompt

ROOT = Path(__file__).resolve().parents[2]
PROMPTS = {  # skill folder -> its instructions files
    "concept-mapper": ["prompt.md"],
    "adapter-writer": ["prompt.md"],
    "pack-builder": ["founders.md", "generated.md"],
    "engine-generator": ["prompt.md"],
    "instructions-writer": ["prompt.md"],
    "engine-fit-judge": ["prompt.md"],
    "game-researcher": ["prompt.md"],
    "screen-builder": ["prompt.md"],
}
ORCHESTRATORS = ("game-pipeline", "game-research")
XINGHE = ("concept-game-mapper", "game-idea-scout")  # used unchanged: their SKILL.md is the instructions


def frontmatter(path: Path) -> dict[str, str]:
    block = re.match(r"---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    assert block, f"{path} has no frontmatter"
    return dict(line.split(": ", 1) for line in block.group(1).splitlines())


@pytest.mark.parametrize("skill", PROMPTS)
def test_every_agent_skill_links_its_instructions(skill):
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    assert frontmatter(SKILLS / skill / "SKILL.md")["name"] == skill
    for name in PROMPTS[skill]:
        assert (SKILLS / skill / name).is_file() and f"]({name})" in text


@pytest.mark.parametrize("skill", ORCHESTRATORS)
def test_orchestrators_name_skills_that_exist(skill):
    text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
    named = set(re.findall(r"\*\*([a-z]+(?:-[a-z]+)+)\*\*", text))
    assert named and named <= {*PROMPTS, *ORCHESTRATORS, *XINGHE}, named - {*PROMPTS, *ORCHESTRATORS, *XINGHE}


def test_claude_code_registers_every_skill():
    for skill in [*PROMPTS, *ORCHESTRATORS, *XINGHE]:
        entry = ROOT / ".claude/skills" / skill / "SKILL.md"
        assert frontmatter(entry) == frontmatter(SKILLS / skill / "SKILL.md"), f"{entry} is out of date"
        assert f"skills/{skill}/SKILL.md" in entry.read_text(encoding="utf-8")


def test_templates_leave_no_placeholder_unfilled():
    from core.pipeline import instructions_gen

    assert not re.search(r"\{(min_steps|max_steps|title_max|body_max)\}", instructions_gen.SYSTEM)
    filled = skill_prompt("game-researcher", kinds="KINDS", calculators="CALCS")
    assert "KINDS" in filled and "CALCS" in filled and "{kinds}" not in filled
    assert '{"proposals": [...]}' in filled  # other braces are the prompt's own JSON, kept as they are


def test_the_api_sends_the_skills_instructions():
    from test_pipeline import GOLD_CONCEPTS, llm  # tests/pipeline is on sys.path (rootdir-relative)

    model, client = llm(GOLD_CONCEPTS)
    build_concept_map(model, extract_section("12.2", fetch=False))
    assert client.requests[0]["system"][0]["text"] == (SKILLS / "concept-mapper/prompt.md").read_text(encoding="utf-8").rstrip("\n")

