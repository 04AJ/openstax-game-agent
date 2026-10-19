"""Deterministic genetics adapters: the single source of truth for every answer in a game."""

from .mendel import (
    Cell,
    CrossResult,
    Gene,
    GeneticsError,
    consistent_genotypes,
    cross,
    format_ratio,
    gametes,
    ratio,
    test_cross,
    tester,
)
from .patterns import PATTERNS, TEXTBOOK_EXAMPLES, check_pattern
from .registry import ADAPTERS, Adapter, example_gene, get_adapter, list_adapters, load_gene, run

__all__ = [
    "ADAPTERS",
    "PATTERNS",
    "TEXTBOOK_EXAMPLES",
    "Adapter",
    "Cell",
    "CrossResult",
    "Gene",
    "GeneticsError",
    "check_pattern",
    "consistent_genotypes",
    "cross",
    "example_gene",
    "format_ratio",
    "gametes",
    "get_adapter",
    "list_adapters",
    "load_gene",
    "ratio",
    "run",
    "test_cross",
    "tester",
]
