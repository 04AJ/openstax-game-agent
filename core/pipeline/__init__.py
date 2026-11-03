"""The content pipeline: section -> extract -> concept map -> pack -> library drafts.

    extract.py      stage 1, wraps skills/openstax-section-extractor
    concept_map.py  stage 2, the concept-mapper (Claude, validated by core/validation)
    builders/       stage 3, one pack builder per engine (Founders first)
    llm.py          Claude calls that return validated JSON, retrying with the problems
    runner.py       runs the stages, records each run, saves drafts to the library
    book_index.py   the whole-book index (content/bio2e-index.json) behind engine suggestions
    engine_fit.py   ranks engines by how well they fit a section, chapter, or unit
    game_research.py  when none fits: web research for a new kind of game (Claude + web search)
"""

from .builders import BuildError, get_builder
from .concept_map import build_concept_map
from .extract import ExtractStageError, extract_section
from .llm import GenerationError, StructuredLLM, api_schema, create_pipeline_llm, pipeline_unavailable_reason
from .runner import NeedsClaude, RequestError, Runner

__all__ = [
    "BuildError",
    "ExtractStageError",
    "GenerationError",
    "NeedsClaude",
    "RequestError",
    "Runner",
    "StructuredLLM",
    "api_schema",
    "build_concept_map",
    "create_pipeline_llm",
    "extract_section",
    "get_builder",
    "pipeline_unavailable_reason",
]
