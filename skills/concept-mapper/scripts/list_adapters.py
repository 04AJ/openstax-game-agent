"""List what can compute a concept's answers: the hand-written calculators and the generated adapters.

Usage:
    python skills/concept-mapper/scripts/list_adapters.py            (everything, as JSON)
    python skills/concept-mapper/scripts/list_adapters.py --generated (only packs/adapters/bio2e/)

Prints each calculator operation (core/calculators) with what it computes, its inputs and the
questions it answers, and for a generated adapter whether a person has approved it and which
concepts use it. A concept whose calculation nothing here computes gets `needs_adapter`, with
the results the book states as textbook checks; the pipeline's adapter-writer then writes it.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # run from anywhere in the repo

from core import calculators  # noqa: E402
from core.calculators.generated import GENERATED, adapters_dir  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--generated", action="store_true", help="only the generated adapters")
    args = parser.parse_args(argv)

    generated = [
        {**op, "used_by": GENERATED.entries()[op["name"]].get("used_by", [])}
        for op in GENERATED.describe()
    ]
    if args.generated:
        out = {"directory": str(adapters_dir()), "adapters": generated}
    else:
        out = {
            "calculators": [c for c in calculators.describe() if c["calculator"] != "generated"],
            "generated": {"directory": str(adapters_dir()), "adapters": generated},
        }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
