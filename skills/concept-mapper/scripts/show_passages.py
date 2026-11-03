"""Print an extracted section's passages with their IDs, for reading and for copying exact quotes.

Usage:
    python skills/concept-mapper/scripts/show_passages.py content/extracted/bio2e-12-2.json
    python skills/concept-mapper/scripts/show_passages.py <extract> --id fs-id1871522 fig-ch12_02_04
    python skills/concept-mapper/scripts/show_passages.py <extract> --grep "incomplete dominance"
    python skills/concept-mapper/scripts/show_passages.py <extract> --objectives

Each passage prints as `[id] kind/role | heading path` followed by its full text.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("extract", type=Path)
    parser.add_argument("--id", nargs="+", help="only these passage IDs")
    parser.add_argument("--grep", help="only passages containing this text (case-insensitive)")
    parser.add_argument("--objectives", action="store_true", help="print the learning objectives with their indexes, then stop")
    args = parser.parse_args(argv)

    extract = json.loads(args.extract.read_text(encoding="utf-8"))
    out = sys.stdout
    section = extract["section"]
    out.write(f"Section {section['number']}: {section['title']} (commit {extract['source']['commit']})\n\n")
    if args.objectives:
        for n, objective in enumerate(extract["learning_objectives"]):
            out.write(f"{n}: {objective}\n")
        return 0

    passages = extract["passages"]
    if args.id:
        by_id = {p["id"]: p for p in passages}
        missing = [pid for pid in args.id if pid not in by_id]
        if missing:
            out.write(f"unknown passage IDs: {missing}\n")
            return 1
        passages = [by_id[pid] for pid in args.id]
    if args.grep:
        needle = args.grep.lower()
        passages = [p for p in passages if needle in p["text"].lower()]

    for p in passages:
        heading = " > ".join(p.get("heading_path", [])) or "(no heading)"
        out.write(f"[{p['id']}] {p['kind']}/{p['role']} | {heading}\n{p['text']}\n\n")
    out.write(f"{len(passages)} passages\n")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
