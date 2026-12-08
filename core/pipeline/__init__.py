"""The content pipeline: section -> extract -> concept map -> pack -> library drafts.

    extract.py      stage 1, wraps skills/openstax-section-extractor
    concept_map.py  stage 2, the concept-mapper (Claude, validated by core/validation)
    builders/       stage 3, the pack builder for an engine already in the library
    llm.py          Claude calls that return validated JSON, retrying with the problems
    runner.py       runs the stages, records each run, saves drafts to the library
    book_index.py   the whole-book index (content/bio2e-index.json) behind engine suggestions
    engine_fit.py   ranks engines by how well they fit a section, chapter, or unit
    game_research.py  when none fits: web research for a new kind of game (Claude + web search)
"""

from .builders import BuildError, build_generated_pack
from .concept_map import build_concept_map
from .extract import ExtractStageError, extract_section
from .llm import GenerationError, StructuredLLM, api_schema, create_pipeline_llm, pipeline_unavailable_reason
from .runner import RequestError, Runner

__all__ = [
    "BuildError",
    "ExtractStageError",
    "GenerationError",
    "RequestError",
    "Runner",
    "StructuredLLM",
    "api_schema",
    "build_concept_map",
    "build_generated_pack",
    "create_pipeline_llm",
    "extract_section",
    "pipeline_unavailable_reason",
]
