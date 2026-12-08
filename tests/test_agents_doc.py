"""docs/agents.md stays true to the code: every module that calls Claude is in its table, every
agent is in the data-flow diagram, the diagrams' styles exist, and its links resolve."""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs/agents.md"
TEXT = DOC.read_text(encoding="utf-8")
CLAUDE_CALL = re.compile(r"\bllm\.generate\(|\.messages\.(create|stream)\(")
WRAPPER = "core/pipeline/llm.py"  # StructuredLLM itself: every pipeline agent calls Claude through it


def table() -> dict[str, str]:
    """Agent name -> module path, from the table under "## The agents"."""
    section = TEXT.split("## The agents", 1)[1].split("\n## ", 1)[0]
    rows = re.findall(r"^\| ([^|]+?) \| `([^`]+)` \|", section, re.MULTILINE)
    return {name: module for name, module in rows if name != "Agent"}


def mermaid_blocks() -> list[str]:
    return re.findall(r"```mermaid\n(.*?)```", TEXT, re.DOTALL)


def test_every_module_that_calls_claude_is_listed():
    callers = set()
    for folder in ("core", "games", "server", "skills"):
        for path in (REPO / folder).rglob("*.py"):
            rel = path.relative_to(REPO).as_posix()
            if rel != WRAPPER and CLAUDE_CALL.search(path.read_text(encoding="utf-8")):
                callers.add(rel)
    listed = set(table().values())
    assert callers, "found no Claude calls; has the call pattern changed?"
    assert callers <= listed, f"calls Claude but missing from docs/agents.md: {sorted(callers - listed)}"
    assert all((REPO / m).is_file() for m in listed), "docs/agents.md lists a module that doesn't exist"


def test_every_agent_has_a_section_and_is_in_the_data_flow_diagram():
    flow = mermaid_blocks()[0]
    for name in table():
        assert f"### {name}" in TEXT, f"no section for {name}"
        label = "Pack builder" if name.endswith("pack builder") else name  # the diagram draws both builders as one box
        assert label in flow, f"{name} is not in the data-flow diagram"


def test_the_diagrams_are_well_formed():
    blocks = mermaid_blocks()
    assert len(blocks) == 3
    assert blocks[0].startswith("flowchart ") and all(b.startswith("sequenceDiagram") for b in blocks[1:])
    flow = blocks[0]
    defined = set(re.findall(r"^\s*classDef (\w+)", flow, re.MULTILINE))
    nodes = set(re.findall(r"^\s*(\w+)[\[\(\{/]", flow, re.MULTILINE))
    for names, style in re.findall(r"^\s*class ([\w,]+) (\w+)$", flow, re.MULTILINE):
        assert style in defined, f"class {style} is not defined"
        assert set(names.split(",")) <= nodes, f"styled nodes that don't exist: {set(names.split(',')) - nodes}"
    assert flow.count("subgraph") == len(re.findall(r"^\s*end$", flow, re.MULTILINE))
    for block in blocks[1:]:
        assert ";" not in block and block.count("loop") + block.count("opt") + block.count("alt") == len(re.findall(r"^\s*end$", block, re.MULTILINE))


def test_links_resolve():
    for target in re.findall(r"\]\(([^)#]+)\)", TEXT):
        if not target.startswith("http"):
            assert (DOC.parent / target).exists(), target
    for doc in ("README.md", "docs/developer-docs.md", "docs/user-guide.md", "CLAUDE.md"):
        assert "agents.md" in (REPO / doc).read_text(encoding="utf-8"), f"{doc} doesn't link docs/agents.md"
