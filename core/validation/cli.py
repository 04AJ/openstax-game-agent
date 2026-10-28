"""validate-pack: check concept maps.

Usage:
    validate-pack packs/concepts/bio2e-12-2.concepts.json
    python -m core.validation <files...> [--root DIR] [--quiet]

Exits 1 if any file has errors. Warnings are printed but do not fail. Textbook checks
and misconception signatures need an adapter provider; until core/runtime exists they
are reported as a warning that they were not run.
"""

from __future__ import annotations

import argparse
import sys

from .validate import errors, validate_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="validate-pack", description=__doc__.split("\n")[0])
    parser.add_argument("files", nargs="+")
    parser.add_argument("--root", help="repo root that relative paths in the files resolve against")
    parser.add_argument("--quiet", action="store_true", help="hide warnings")
    args = parser.parse_args(argv)

    failed = False
    for path in args.files:
        issues = validate_file(path, args.root)
        shown = errors(issues) if args.quiet else issues
        n_errors = len(errors(issues))
        print(f"{path}: {'FAIL' if n_errors else 'ok'} ({n_errors} errors, {len(issues) - n_errors} warnings)")
        for issue in shown:
            print(f"  {issue}")
        failed |= bool(n_errors)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
