"""validate-pack: check the pipeline's files.

Usage:
    validate-pack packs/concepts/bio2e-12-2.concepts.json
    validate-pack packs/adapters/bio2e/registry.json packs/designs/<id>.design.json games/<id>/game.json
    python -m core.validation <files...> [--root DIR] [--quiet]

Each file is recognised from its contents: a concept map, an adapter registry (the gate
for generated adapters), a game design, or a game manifest. Exits 1 if any file has
errors. Warnings are printed but do not fail.
"""

from __future__ import annotations

import argparse
import sys

from .files import validate_file
from .validate import errors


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
