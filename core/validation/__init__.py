"""Validation for concept maps, game designs, and generated adapters: schema, provenance, answers, coverage, and scope."""

from .validate import (
    CHECK_FIELDS,
    NO_SCOPE,
    Issue,
    check_inputs,
    compare_expected,
    errors,
    get_path,
    same_value,
    scope_pattern,
    scope_topics,
    validate_concepts,
    validate_file,
)

__all__ = [
    "CHECK_FIELDS",
    "NO_SCOPE",
    "check_inputs",
    "compare_expected",
    "Issue",
    "errors",
    "get_path",
    "same_value",
    "scope_pattern",
    "scope_topics",
    "validate_concepts",
    "validate_file",
]
