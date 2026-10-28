"""Validation for the pipeline's files: concept maps, adapter registries, game designs, and games."""

from .files import validate_file
from .games import validate_design, validate_game
from .registry import validate_registry
from .validate import Issue, errors, get_path, normalize, same_value, scope_issues, validate_concepts

__all__ = [
    "Issue",
    "errors",
    "get_path",
    "normalize",
    "same_value",
    "scope_issues",
    "validate_concepts",
    "validate_design",
    "validate_file",
    "validate_game",
    "validate_registry",
]
