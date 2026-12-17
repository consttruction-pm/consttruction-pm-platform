#!/usr/bin/env python3
"""Look up the committed Version 26 reference set.

The PDFs and their extracted text live under ``docs/reference/help/<slug>`` so the
reference survives every session without re-uploading it. This tool is the only
supported way to read them, which keeps page numbers and topic titles consistent
with ``docs/traceability/engineering-v26.json`` and
``docs/workspace/reference/v26-source-register.md``.

Every command takes ``--doc``; it defaults to the primary Help so existing
invocations keep working unchanged.

Usage:
    python3 tools/help_pdf_lookup.py docs
    python3 tools/help_pdf_lookup.py page 271
    python3 tools/help_pdf_lookup.py search "leveling" --limit 5
    python3 tools/help_pdf_lookup.py topic "Scheduling Projects"
    python3 tools/help_pdf_lookup.py chapters
    python3 tools/help_pdf_lookup.py search "financial period" --doc reporting-guide-v26
    python3 tools/help_pdf_lookup.py topic "Restricted Use" --doc licensing-v26
"""

from __future__ import annotations

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELP_ROOT = ROOT / "docs" / "reference" / "help"
DEFAULT_DOC = "engineering-v26"


def available() -> list[str]:
    """Every indexed document, Help first, then the companion guides."""
    found = [
        child.name
        for child in HELP_ROOT.iterdir()
        if child.is_dir() and (child / "pages.txt").exists()
    ] if HELP_ROOT.exists() else []
    ordered = ([DEFAULT_DOC] if DEFAULT_DOC in found else []) + sorted(
        name for name in found if name != DEFAULT_DOC
    )
    return ordered


def _slug(doc: str) -> str:
    """Turn an Oracle document id into the folder that holds it, so `--doc G57530-01` works.

    The citation in an audit row names the document the way Oracle names it, not the way this repository folders it;
    the mapping is read from the corpora themselves by ``help_booklets``, so the lookup tool cannot drift from it.
    A slug passes through untouched, and an id no corpus prints passes through too, which lands in the existing
    "unknown document" error rather than guessing a sheet.
    """
    if not re.fullmatch(r"[Gg]\d{5}-\d{2}", doc):
        return doc
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        from help_booklets import slug_for
    except ImportError:  # the register is an addition, not a dependency of the extractor
        return doc
    return slug_for(doc.upper()) or doc


def _dir(doc: str) -> Path:
    doc = _slug(doc)
    if doc not in available():
        print(
            f"unknown document {doc!r}; indexed: {', '.join(available()) or 'none'}\n"
            f"build it with: python tools/index_v26_references.py --source \"D:/کنترل پروژه\"",
            file=sys.stderr,
        )
        raise SystemExit(2)
    return HELP_ROOT / doc


def _text(doc: str) -> str:
    return (_dir(doc) / "pages.txt").read_text(encoding="utf-8", errors="replace")


def _outline(doc: str) -> dict:
    path = _dir(doc) / "outline.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"entries": []}


def page(number: int, doc: str) -> int:
    pages = _text(doc).split("\f")
    if not 1 <= number <= len(pages) - 1:
        print(f"page {number} outside 1..{len(pages) - 1} for {doc}", file=sys.stderr)
        return 2
    print(f"===== {doc} page {number} =====")
    print(pages[number - 1].rstrip())
    return 0


def search(term: str, limit: int, doc: str) -> int:
    pattern = re.compile(re.escape(term), re.IGNORECASE)
    pages = _text(doc).split("\f")
    hits = 0
    for number, body in enumerate(pages, start=1):
        lines = [line.strip() for line in body.splitlines() if line.strip()]
        matches = [line for line in lines if pattern.search(line)]
        if not matches:
            continue
        hits += 1
        print(f"[{doc} page {number}] {matches[0][:160]}")
        for extra in matches[1:3]:
            print(f"           {extra[:160]}")
        if hits >= limit:
            break
    if not hits:
        print(f"no match for {term!r} in {doc}", file=sys.stderr)
        return 1
    return 0


def search_all(term: str, limit: int) -> int:
    """Same phrase across the whole v26 set, so a topic is not missed because
    it lives in a companion guide instead of the Help."""
    pattern = re.compile(re.escape(term), re.IGNORECASE)
    total = 0
    for doc in available():
        pages = _text(doc).split("\f")
        hits = 0
        for number, body in enumerate(pages, start=1):
            lines = [line.strip() for line in body.splitlines() if line.strip()]
            matches = [line for line in lines if pattern.search(line)]
            if not matches:
                continue
            hits += 1
            total += 1
            print(f"[{doc} page {number}] {matches[0][:160]}")
            if hits >= limit:
                break
    if not total:
        print(f"no match for {term!r} in any indexed document", file=sys.stderr)
        return 1
    return 0


def topic(title: str, doc: str) -> int:
    entries = _outline(doc).get("entries", [])
    pattern = re.compile(re.escape(title), re.IGNORECASE)
    found = [e for e in entries if pattern.search(e.get("title", ""))]
    if not found:
        print(f"topic {title!r} not in the {doc} outline; use search", file=sys.stderr)
        return 1
    for entry in found[:20]:
        indent = "  " * entry.get("depth", 0)
        where = f"p. {entry['page']}" if entry.get("page") else "page unresolved"
        print(f"{indent}{entry.get('title', '')}  -> {where}")
    return 0


def chapters(doc: str) -> int:
    index_path = _dir(doc) / "index.json"
    if index_path.exists():
        for chapter in json.loads(index_path.read_text(encoding="utf-8"))["chapters"]:
            print(f"Chapter {chapter['number']:>2}  p. {chapter['page']:>3}  {chapter['runningHeader']}")
        return 0
    # Companion guides carry no chapter index, so their depth-0 bookmarks are the
    # chapter list. This reports only what the PDF itself declares.
    entries = _outline(doc).get("entries", [])
    top = [e for e in entries if e.get("depth") == 0]
    if not top:
        print(f"{doc} has no chapter index and no outline", file=sys.stderr)
        return 1
    for entry in top:
        where = f"{entry['page']:>3}" if entry.get("page") else "  ?"
        print(f"Topic    p. {where}  {entry.get('title', '')}")
    return 0


def docs() -> int:
    for doc in available():
        path = HELP_ROOT / doc / "outline.json"
        meta = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        entries = meta.get("entries", [])
        resolved = sum(1 for e in entries if e.get("page"))
        print(
            f"{doc:<22} {meta.get('document', '?')}  "
            f"[{meta.get('edition', '?')}]  pages={meta.get('pages', '?')}  "
            f"bookmarks={resolved}/{len(entries)}"
        )
    return 0


def main(argv: list[str]) -> int:
    # A Help page carries en-dashes, check marks and (in the Persian sheets) RTL text; on a Windows console the
    # default cp1252 stdout raises UnicodeEncodeError partway through printing a page, which loses the answer this
    # tool exists to give. Reconfigure once, loudly, before any subcommand prints.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def with_doc(name: str):
        p = sub.add_parser(name)
        p.add_argument(
            "--doc",
            default=DEFAULT_DOC,
            help=f"indexed document (default {DEFAULT_DOC}; see the docs command)",
        )
        return p

    p_page = with_doc("page")
    p_page.add_argument("number", type=int)
    p_search = with_doc("search")
    p_search.add_argument("term")
    p_search.add_argument("--limit", type=int, default=8)
    p_search.add_argument("--all", action="store_true", help="search every indexed document")
    p_topic = with_doc("topic")
    p_topic.add_argument("title")
    with_doc("chapters")
    sub.add_parser("docs")

    args = parser.parse_args(argv)
    if args.command == "page":
        return page(args.number, args.doc)
    if args.command == "search":
        return search_all(args.term, args.limit) if args.all else search(args.term, args.limit, args.doc)
    if args.command == "topic":
        return topic(args.title, args.doc)
    if args.command == "chapters":
        return chapters(args.doc)
    return docs()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
