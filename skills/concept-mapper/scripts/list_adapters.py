"""List the adapters registered for a book, so the concept mapper knows what can compute answers.

Usage:
    python skills/concept-mapper/scripts/list_adapters.py packs/adapters/bio2e

Prints JSON: each adapter's name, description, asks (question types it answers), inputs,
the concepts already using it, and whether a person has approved it. A missing
directory prints an empty list: every calculation concept then needs `needs_adapter`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from core.runtime import REGISTRY, load_registry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("directory", type=Path, help="packs/adapters/<book>")
    args = parser.parse_args(argv)

    if not (args.directory / REGISTRY).is_file():
        print(json.dumps({"directory": str(args.directory), "adapters": [], "note": "no registry yet"}, indent=2))
        return 0
    registry = load_registry(args.directory)
    adapters = [
        {k: a[k] for k in ("name", "description", "asks", "inputs", "used_by", "approved") if k in a}
        for a in registry["adapters"]
    ]
    print(json.dumps({"directory": str(args.directory), "book": registry["book"], "adapters": adapters}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
