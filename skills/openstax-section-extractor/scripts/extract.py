"""Extract one OpenStax Biology 2e section from CNXML into passage chunks.

Usage:
    python extract.py 12.2
    python extract.py 12.2 --ref <commit-sha> --out content/extracted/bio2e-12-2.json
    python extract.py 12.2 --cnxml path/to/index.cnxml   # offline, skips module lookup

The source is the openstax/osbooks-biology-bundle repo on GitHub. Every passage
keeps its CNXML element id, so packs can cite it and re-extraction keeps ids stable.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

from lxml import etree

REPO = "openstax/osbooks-biology-bundle"
COLLECTION = "collections/biology-2e.collection.xml"
RAW = "https://raw.githubusercontent.com/{repo}/{ref}/{path}"

NS = {
    "c": "http://cnx.rice.edu/cnxml",
    "md": "http://cnx.rice.edu/mdml",
    "col": "http://cnx.rice.edu/collxml",
}
C = "{%s}" % NS["c"]

SUBSCRIPT_DIGITS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")

# Section classes that mark end-of-section material rather than exposition.
ROLE_BY_CLASS = {
    "summary": "summary",
    "visual-exercise": "visual_connection_questions",
    "multiple-choice": "review_questions",
    "critical-thinking": "critical_thinking_questions",
}

SOURCE_META = {
    "book": "Biology 2e",
    "publisher": "OpenStax",
    "authors": ["Mary Ann Clark", "Matthew Douglas", "Jung Choi"],
    "book_url": "https://openstax.org/details/books/biology-2e",
    "license": "CC BY-NC-SA 4.0",
    "license_url": "https://creativecommons.org/licenses/by-nc-sa/4.0/",
    "attribution": (
        "Access for free at https://openstax.org/books/biology-2e. "
        "Biology 2e by Mary Ann Clark, Matthew Douglas, and Jung Choi, OpenStax. "
        "Licensed under CC BY-NC-SA 4.0; derived content stays non-commercial and share-alike."
    ),
}



class ExtractError(ValueError):
    """The section cannot be extracted (unknown section, bad CNXML, broken references)."""


# --------------------------------------------------------------------------- fetch


def fetch(path: str, ref: str) -> bytes:
    url = RAW.format(repo=REPO, ref=ref, path=path)
    with urllib.request.urlopen(url, timeout=60) as resp:
        return resp.read()


def resolve_ref(ref: str) -> str:
    """Turn a branch name into a commit sha so the output is reproducible."""
    if re.fullmatch(r"[0-9a-f]{40}", ref):
        return ref
    url = f"https://api.github.com/repos/{REPO}/commits/{ref}"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github.sha"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode().strip()


def find_module(collection: bytes, section: str) -> dict:
    """Map "12.2" to its module id. Chapters are the subcollections that hold
    modules directly; in each chapter, module 0 is the introduction."""
    chapter_no, section_no = (int(x) for x in section.split("."))
    root = etree.fromstring(collection)
    chapters = [
        sc
        for sc in root.iter("{%s}subcollection" % NS["col"])
        if sc.find("col:content/col:module", NS) is not None
    ]
    if not 1 <= chapter_no <= len(chapters):
        raise ExtractError(f"chapter {chapter_no} not found ({len(chapters)} chapters)")
    chapter = chapters[chapter_no - 1]
    modules = chapter.findall("col:content/col:module", NS)
    if not 1 <= section_no < len(modules):
        raise ExtractError(f"section {section} not found in chapter {chapter_no}")
    return {
        "chapter_title": chapter.findtext("md:title", namespaces=NS),
        "module_id": modules[section_no].get("document"),
    }


# --------------------------------------------------------------------------- text


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace(chr(0x200B), "")).strip()


def inline_text(el, refs: list[str], skip=frozenset()) -> str:
    """Flatten inline CNXML to plain text.

    sub digits become Unicode subscripts (F₁); sup becomes ^X or ^{XY} (Iᴬ is
    written I^A, c^{ch}); empty cross-reference links become [target-id].
    Child elements whose tag is in `skip` are dropped (their tail is kept).
    """
    parts: list[str] = [el.text or ""]
    for child in el:
        tag = etree.QName(child).localname if isinstance(child.tag, str) else None
        if tag is None or tag in skip:
            pass
        elif tag == "sub":
            s = inline_text(child, refs)
            core = s.strip()  # some subscripts carry a space: <sub>0 </sub>
            parts.append(s.replace(core, core.translate(SUBSCRIPT_DIGITS)) if core.isdigit() else f"_{{{s}}}")
        elif tag == "sup":
            s = inline_text(child, refs)
            parts.append(f"^{s}" if len(s) == 1 else f"^{{{s}}}")
        elif tag == "link":
            label = inline_text(child, refs)
            target = child.get("target-id") or child.get("url") or child.get("document")
            if child.get("document") and child.get("target-id"):  # an element in another module
                target = f"{child.get('document')}#{child.get('target-id')}"
            if target and target not in refs:
                refs.append(target)
            parts.append(label if label.strip() else f"[{target}]")
        elif tag == "footnote":
            refs.append(child.get("id"))
            parts.append(f"[{child.get('id')}]")
        elif tag == "math":
            parts.append(re.sub(r" +", " ", mathml_text(child)).strip())
        elif tag == "list":
            items = [norm(inline_text(i, refs)) for i in child.findall("c:item", NS)]
            parts.append(" " + "; ".join(items) + " ")
        else:
            parts.append(inline_text(child, refs))
        parts.append(child.tail or "")
    return "".join(parts)


def mathml_text(el) -> str:
    """Render the small MathML subset OpenStax uses (fractions, scripts, tokens) as text."""
    tag = etree.QName(el).localname
    kids = [c for c in el if isinstance(c.tag, str)]
    parts = [mathml_text(c) for c in kids]
    if tag == "mfrac" and len(parts) == 2:
        num, den = (p if p.isalnum() else f"({p})" for p in parts)
        return f"{num}/{den}"
    if tag == "msub" and len(parts) == 2:
        return parts[0] + (parts[1].translate(SUBSCRIPT_DIGITS) if parts[1].isdigit() else f"_{{{parts[1]}}}")
    if tag == "msup" and len(parts) == 2:
        return parts[0] + (f"^{parts[1]}" if len(parts[1]) == 1 else f"^{{{parts[1]}}}")
    if tag == "mo":
        op = norm(el.text or "")
        return op if op in "()" else f" {op} "
    if kids:
        return "".join(parts)
    return norm(el.text or "")


def terms_in(el) -> list[str]:
    return [norm("".join(t.itertext())) for t in el.iter(C + "term")]


# --------------------------------------------------------------------------- walk


class Extractor:
    def __init__(self) -> None:
        self.passages: list[dict] = []
        self.headings: list[dict] = []

    def add(self, el, kind: str, ctx: dict, text: str, refs: list[str], **extra) -> None:
        pid = el.get("id")
        if not pid:
            raise ValueError(f"<{etree.QName(el).localname}> without id at line {el.sourceline}")
        passage = {
            "id": pid,
            "kind": kind,
            "section_id": ctx["section_id"],
            "heading_path": list(ctx["heading_path"]),
            "role": ctx["role"],
            # Structured kinds join already-normalized parts with newlines; keep those.
            "text": text.strip() if kind in ("table", "list", "exercise") else norm(text),
        }
        if ctx.get("note"):
            passage["note"] = ctx["note"]
        terms = terms_in(el)
        if terms:
            passage["terms"] = terms
        if refs:
            passage["refs"] = refs
        passage.update(extra)
        self.passages.append(passage)

    def block(self, el, ctx: dict) -> None:
        tag = etree.QName(el).localname
        handler = getattr(self, f"do_{tag}", None)
        if handler is None:
            raise ValueError(f"unhandled block <{tag}> at line {el.sourceline}")
        handler(el, ctx)

    def children(self, el, ctx: dict) -> None:
        for child in el:
            if isinstance(child.tag, str) and child.tag != C + "title":
                self.block(child, ctx)

    def do_section(self, el, ctx: dict) -> None:
        title_el = el.find("c:title", NS)
        title = norm(inline_text(title_el, [])) if title_el is not None else ""
        role = ROLE_BY_CLASS.get((el.get("class") or "").strip(), ctx["role"])
        self.headings.append(
            {"id": el.get("id"), "title": title, "level": len(ctx["heading_path"]) + 1,
             "parent_id": ctx["section_id"], "role": role}
        )
        self.children(el, {**ctx, "section_id": el.get("id"),
                           "heading_path": [*ctx["heading_path"], title], "role": role})

    def do_para(self, el, ctx: dict) -> None:
        # Figures, tables and media sometimes sit inside a para; split them out.
        nested = [c for c in el if isinstance(c.tag, str)
                  and etree.QName(c).localname in ("figure", "table", "media")]
        refs: list[str] = []
        text = inline_text(el, refs, skip={"figure", "table", "media"})
        if norm(text):
            self.add(el, "paragraph", ctx, text, refs)
        for child in nested:
            self.block(child, ctx)
        for footnote in el.iter(C + "footnote"):  # rendered inline as [id]; emitted on their own
            self.do_footnote(footnote, ctx)

    def do_list(self, el, ctx: dict) -> None:
        refs: list[str] = []
        items = [norm(inline_text(i, refs)) for i in el.findall("c:item", NS)]
        self.add(el, "list", ctx, "\n".join(f"- {i}" for i in items), refs, items=items)

    def do_figure(self, el, ctx: dict) -> None:
        refs: list[str] = []
        caption_el = el.find("c:caption", NS)
        caption = norm(inline_text(caption_el, refs)) if caption_el is not None else ""
        media = el.find("c:media", NS)
        alt = norm(media.get("alt", "")) if media is not None else ""
        image = media.find("c:image", NS) if media is not None else None
        # Caption is the authored text; alt text describes the image and is kept separately.
        self.add(el, "figure", ctx, caption, refs, alt_text=alt,
                 image=image.get("src") if image is not None else None)

    def do_table(self, el, ctx: dict) -> None:
        refs: list[str] = []
        rows = []
        for row in el.iter(C + "row"):
            rows.append([norm(inline_text(e, refs)) for e in row.findall("c:entry", NS)])
        title = None
        if rows and len(rows[0]) == 1:  # top-titled tables put the title in a spanning row
            title = rows.pop(0)[0]
        lines = ([title] if title else []) + [" | ".join(r) for r in rows]
        self.add(el, "table", ctx, "\n".join(lines), refs, title=title, rows=rows)

    def do_label(self, el, ctx: dict) -> None:
        """Notes start with an empty <label/> (a rendering hint); there is no text to keep."""
        if norm("".join(el.itertext())):
            raise ValueError(f"unhandled <label> with text at line {el.sourceline}")

    def do_note(self, el, ctx: dict) -> None:
        title_el = el.find("c:title", NS)
        note = {"id": el.get("id"), "class": (el.get("class") or "").strip()}
        if title_el is not None:
            note["title"] = norm(inline_text(title_el, []))
        self.children(el, {**ctx, "note": note})

    def do_equation(self, el, ctx: dict) -> None:
        refs: list[str] = []
        self.add(el, "equation", ctx, inline_text(el, refs), refs)

    def do_media(self, el, ctx: dict) -> None:
        iframe = el.find("c:iframe", NS)
        url = iframe.get("src") if iframe is not None else None
        self.add(el, "media", ctx, el.get("alt", ""), [], url=url)

    def do_footnote(self, el, ctx: dict) -> None:
        refs: list[str] = []
        self.add(el, "footnote", ctx, inline_text(el, refs), refs)

    def do_exercise(self, el, ctx: dict) -> None:
        refs: list[str] = []
        problem = el.find("c:problem", NS)
        choice_list = problem.find("c:list", NS)
        prompt = norm(inline_text(problem, refs, skip={"list"}))
        choices = ([norm(inline_text(i, refs)) for i in choice_list.findall("c:item", NS)]
                   if choice_list is not None else None)
        solution_el = el.find("c:solution", NS)
        solution = norm(inline_text(solution_el, refs, skip={"label"})) if solution_el is not None else None
        text = prompt
        if choices:
            text += "\n" + "\n".join(f"{chr(97 + i)}. {c}" for i, c in enumerate(choices))
        extra = {"prompt": prompt, "solution": solution}
        if choices:
            extra["choices"] = choices
        self.add(el, "exercise", ctx, text, refs, **extra)


def extract(cnxml: bytes, section: str, chapter_title: str | None, source: dict) -> dict:
    doc = etree.fromstring(cnxml)
    title = norm(doc.findtext("c:title", namespaces=NS))
    meta = doc.find("c:metadata", NS)
    abstract = meta.find("md:abstract", NS)
    objectives = [norm(inline_text(i, [])) for i in abstract.iter(C + "item")] if abstract is not None else []

    ex = Extractor()
    root_ctx = {"section_id": None, "heading_path": [], "role": "body"}
    ex.children(doc.find("c:content", NS), root_ctx)

    glossary = []
    for d in doc.iterfind("c:glossary/c:definition", NS):
        meaning = d.find("c:meaning", NS)
        glossary.append({"id": d.get("id"), "term": norm(inline_text(d.find("c:term", NS), [])),  # keeps subscripts (G₀)
                         "definition": norm(inline_text(meaning, []))})
    for g in glossary:
        ex.passages.append({"id": g["id"], "kind": "glossary", "section_id": None,
                            "heading_path": ["Glossary"], "role": "glossary",
                            "text": f"{g['term']}: {g['definition']}", "terms": [g["term"]]})

    out = {
        "schema_version": "0.1",
        "source": {**SOURCE_META, **source, "module_id": meta.findtext("md:content-id", namespaces=NS),
                   "module_uuid": meta.findtext("md:uuid", namespaces=NS)},
        "section": {"number": section, "title": title,
                    "chapter": {"number": int(section.split(".")[0]), "title": chapter_title}},
        "learning_objectives": objectives,
        "headings": ex.headings,
        "passages": ex.passages,
    }
    dangling = prune_dangling_refs(out)
    if dangling:
        out["dangling_refs"] = dangling
    check(out)
    return out


def prune_dangling_refs(out: dict) -> list[dict]:
    """Drop links to ids that exist nowhere (broken links in the source) and report them."""
    known = {p["id"] for p in out["passages"]} | {h["id"] for h in out["headings"]}
    dangling = []
    for p in out["passages"]:
        bad = [r for r in p.get("refs", []) if r not in known and not r.startswith("http") and not re.match(r"m\d+(#|$)", r)]
        if bad:
            dangling += [{"passage": p["id"], "ref": r} for r in bad]
            p["refs"] = [r for r in p["refs"] if r not in bad]
            if not p["refs"]:
                del p["refs"]
    return dangling


def check(out: dict) -> None:
    """Fail loudly on duplicate ids or cross-references that point nowhere."""
    ids = [p["id"] for p in out["passages"]] + [h["id"] for h in out["headings"]]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ExtractError(f"duplicate ids: {sorted(dupes)}")
    known = set(ids)
    for p in out["passages"]:
        for r in p.get("refs", []):
            if r not in known and not r.startswith("http") and not re.match(r"m\d+(#|$)", r):  # other modules are external
                raise ExtractError(f"{p['id']} references unknown id {r}")


# --------------------------------------------------------------------------- api


def extract_section(section: str, ref: str = "main", cnxml: Path | None = None) -> dict:
    """Extract one section and return the extract dict (what the CLI writes to disk).

    Fetches the bundle repo at `ref` (resolved to a commit sha), or reads `cnxml` offline.
    Raises ExtractError for an unknown section or a broken extract.
    """
    if not re.fullmatch(r"\d+\.\d+", section):
        raise ExtractError(f'section must look like "12.2", not {section!r}')
    if cnxml is not None:
        data = Path(cnxml).read_bytes()
        chapter_title = None
        source = {"repo": REPO, "commit": None, "path": str(cnxml)}
    else:
        sha = resolve_ref(ref)
        mod = find_module(fetch(COLLECTION, sha), section)
        path = f"modules/{mod['module_id']}/index.cnxml"
        data = fetch(path, sha)
        chapter_title = mod["chapter_title"]
        source = {"repo": REPO, "commit": sha, "path": path}
    return extract(data, section, chapter_title, source)


# --------------------------------------------------------------------------- cli


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("section", help='section number, e.g. "12.2"')
    ap.add_argument("--ref", default="main", help="git ref of the bundle repo (branch or commit sha)")
    ap.add_argument("--cnxml", type=Path, help="read this local index.cnxml instead of fetching")
    ap.add_argument("--out", type=Path, help="output path (default: content/extracted/bio2e-<ch>-<sec>.json)")
    args = ap.parse_args(argv)

    if not re.fullmatch(r"\d+\.\d+", args.section):
        ap.error('section must look like "12.2"')

    try:
        out = extract_section(args.section, args.ref, args.cnxml)
    except ExtractError as e:
        raise SystemExit(str(e)) from None

    repo_root = Path(__file__).resolve().parents[3]
    dest = args.out or repo_root / "content" / "extracted" / f"bio2e-{args.section.replace('.', '-')}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    kinds: dict[str, int] = {}
    for p in out["passages"]:
        kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
    print(f"§{args.section} {out['section']['title']} ({out['source']['module_id']}): "
          f"{len(out['passages'])} passages {kinds} -> {dest}", file=sys.stderr)


if __name__ == "__main__":
    main()
