"""An index of the whole textbook, for finding which engine fits a section, chapter, or unit.

    python -m core.pipeline.book_index --ref <commit-sha>   # writes content/bio2e-index.json

For every section: its number, title, chapter, unit, learning objectives, glossary terms, and
`signals`, how often its text names each genetics adapter's inheritance pattern. The index is
built once from the OpenStax bundle repo (the same source and extractor as the pipeline) and
committed, so searching needs no network and no Claude.

Signals are a keyword count, not a concept map: they say which patterns a section talks about,
which is enough to rank engines. A pack still needs the section's real concept map.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path
from typing import Any

from lxml import etree

from .extract import ROOT, _extractor

INDEX_PATH = ROOT / "content/bio2e-index.json"

# Phrases that show a section teaches an adapter's pattern. Keys are core.genetics adapter names.
ADAPTER_SIGNALS: dict[str, str] = {
    "monohybrid_cross": r"monohybrid|punnett square|heterozygo|homozygo",
    "test_cross": r"test ?cross",
    "incomplete_dominance": r"incomplete dominance|incompletely dominant",
    "codominance": r"codominan",
    "multiple_alleles": r"multiple alleles|ABO blood",
    "x_linked": r"x-linked|sex-linked|hemizygous",
    "recessive_lethal": r"recessive lethal|lethal alleles?\b",
    "dominant_lethal": r"dominant lethal",
}


def signals(text: str) -> dict[str, int]:
    """How often `text` names each adapter's pattern (adapters it never names are left out)."""
    counts = {name: len(re.findall(pattern, text, re.IGNORECASE)) for name, pattern in ADAPTER_SIGNALS.items()}
    return {name: n for name, n in counts.items() if n}


def outline(collection: bytes) -> list[dict[str, Any]]:
    """Every section in the collection: number, module id, chapter, and unit (module 0 of a chapter
    is its introduction, as in the extractor's find_module)."""
    ns = _extractor().NS
    root = etree.fromstring(collection)
    sections = []
    chapter_no = 0
    for unit_no, unit in enumerate(root.find("col:content", ns).findall("col:subcollection", ns), start=1):
        for chapter in unit.iter("{%s}subcollection" % ns["col"]):
            modules = chapter.findall("col:content/col:module", ns)
            if not modules:
                continue
            chapter_no += 1
            for section_no, module in enumerate(modules[1:], start=1):
                sections.append(
                    {
                        "number": f"{chapter_no}.{section_no}",
                        "module_id": module.get("document"),
                        "chapter": {"number": chapter_no, "title": chapter.findtext("md:title", namespaces=ns)},
                        "unit": {"number": unit_no, "title": unit.findtext("md:title", namespaces=ns)},
                    }
                )
    return sections


def index_section(entry: dict[str, Any], cnxml: bytes) -> dict[str, Any]:
    """One section's index entry from its CNXML. Reads the raw text rather than running the full
    extractor, which only accepts the block types the pipeline's sections use."""
    ex = _extractor()
    ns, norm = ex.NS, ex.norm
    doc = etree.fromstring(cnxml)
    abstract = doc.find("c:metadata/md:abstract", ns)
    objectives = [norm("".join(i.itertext())) for i in abstract.iter(ex.C + "item")] if abstract is not None else []
    title = norm(doc.findtext("c:title", namespaces=ns) or "")
    content = doc.find("c:content", ns)
    text = " ".join([title, *objectives, norm(" ".join(content.itertext())) if content is not None else ""])
    terms = sorted({norm("".join(t.itertext())) for t in doc.iterfind("c:glossary/c:definition/c:term", ns)} - {""})
    return {**entry, "title": title, "learning_objectives": objectives, "terms": terms, "signals": signals(text)}


def build_index(ref: str, fetch: Callable[[str, str], bytes] | None = None, workers: int = 8) -> dict[str, Any]:
    ex = _extractor()
    fetch = fetch or ex.fetch
    sha = ex.resolve_ref(ref) if fetch is ex.fetch else ref
    sections = outline(fetch(ex.COLLECTION, sha))

    def one(entry: dict[str, Any]) -> dict[str, Any]:
        return index_section(entry, fetch(f"modules/{entry['module_id']}/index.cnxml", sha))

    with ThreadPoolExecutor(workers) as pool:
        indexed = list(pool.map(one, sections))
    return {
        "schema_version": "0.1",
        "source": {**ex.SOURCE_META, "repo": ex.REPO, "commit": sha},
        "sections": indexed,
    }


@cache
def load_index(path: Path = INDEX_PATH) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ref", default="main", help="git ref of the bundle repo (branch or commit sha)")
    ap.add_argument("--out", type=Path, default=INDEX_PATH)
    args = ap.parse_args(argv)
    index = build_index(args.ref)
    args.out.write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    with_signals = sum(1 for s in index["sections"] if s["signals"])
    print(f"{len(index['sections'])} sections ({with_signals} name a genetics pattern) -> {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
