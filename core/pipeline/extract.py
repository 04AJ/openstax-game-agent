"""Pipeline stage 1: the extract for a section (skills/openstax-section-extractor does the work).

An extract already in content/extracted/ is reused when its commit matches the requested
ref (or no ref is given), so known sections need no network. Otherwise the section is
fetched from the OpenStax bundle repo.
"""

from __future__ import annotations

import importlib.util
import json
import re
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EXTRACTOR = ROOT / "skills/openstax-section-extractor/scripts/extract.py"
CACHE_DIR = ROOT / "content/extracted"


class ExtractStageError(RuntimeError):
    """The section could not be extracted."""


@cache
def _extractor() -> ModuleType:
    spec = importlib.util.spec_from_file_location("openstax_section_extractor", EXTRACTOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cached_path(section: str, cache_dir: Path = CACHE_DIR) -> Path:
    return cache_dir / f"bio2e-{section.replace('.', '-')}.json"


def extract_section(section: str, ref: str | None = None, cache_dir: Path = CACHE_DIR, fetch: bool = True) -> dict[str, Any]:
    """The extract for `section` at `ref` (a commit sha or branch; None = cached or latest)."""
    if not re.fullmatch(r"\d+\.\d+", section):
        raise ExtractStageError(f'section must look like "12.2", not {section!r}')
    cached = cached_path(section, Path(cache_dir))
    if cached.is_file():
        data = json.loads(cached.read_text(encoding="utf-8"))
        if ref is None or data["source"].get("commit") == ref:
            return data
    if not fetch:
        raise ExtractStageError(f"no cached extract for section {section}" + (f" at {ref}" if ref else ""))
    try:
        return _extractor().extract_section(section, ref or "main")
    except ValueError as e:  # ExtractError
        raise ExtractStageError(str(e)) from None
    except OSError as e:  # network
        raise ExtractStageError(f"could not fetch section {section}: {e}") from None
