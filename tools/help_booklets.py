#!/usr/bin/env python3
"""Which booklet a Help citation names, derived from the committed v26 set.

A citation to Oracle Help has to answer two questions before a page number means anything: *which document* and
*which numbering inside that document*. Six documents are committed under ``docs/reference/help/<slug>``, each of them
stitched together out of several booklets that restart their own ``Page N of M`` footer, so a bare ``p.113`` is not an
address until the reader knows whether it is `113 of 187` (the reference region) or `13 of 61` (a scenario FAQ). The
audit has been bitten by exactly this: SC-28 left one citation unresolved because the line named a *different* document
(``G57530-01 §5 pp.43-51``) while the judge only ever read the Engineering Help, and the Administration guide prints no
footer above 25, so that range looks impossible until it is read as a position in the PDF instead.

This module answers both questions from the corpus bytes rather than from prose:

``booklets()``        every indexed document with the Oracle document id printed *inside its own text*, the footer
                      booklets it prints (the ``of M`` totals, each with the page range that series reaches), and the
                      PDF page count read off the form-feed boundary.
``resolve(ref)``      a document id (``G57530-01``) or a folder slug (``administration-v26``) -> ``Booklet``.
``reading(booklet, n)`` whether ``n`` is a printed footer page (with the series that print it), a position in the PDF,
                      or neither — the distinction a cross-document citation needs.
``chapter_span(booklet, n)`` the PDF-page span one chapter occupies, taken from the committed ``outline.json``.
``citations(root)``   every ``p.N``/``p.N-M`` citation in the audit's own file scope, with the document its line names.

Usage:
    python3 tools/help_booklets.py docs
    python3 tools/help_booklets.py page G57530-01 68
    python3 tools/help_booklets.py reading G57530-01 68
    python3 tools/help_booklets.py chapter G57530-01 5
    python3 tools/help_booklets.py check "G57530-01 §5 pp.43-51"
    python3 tools/help_booklets.py census [--root <checkout>]
"""
from __future__ import annotations

import collections
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELP_ROOT = ROOT / "docs" / "reference" / "help"

DOC_ID = re.compile(r"\bG\d{5}-\d{2}\b")
FOOTER = re.compile(r"\bPage\s+(\d+)\s+of\s+(\d+)\b")
# `p.43`, `p. 43`, `pp.43-51` and the singular-range form `p.43-51`. `pp.` is matched through the same shape because
# the `p.` of it sits inside the word: the audit's own checker keeps the plural rule separate (SC-27).
CITE = re.compile(r"\bp\.\s?(\d{1,3})(?:\s?(?:-|–|—)\s?(?:pp?\.\s?)?(\d{1,3}))?\b")
HINT = re.compile(r"\bof\s+(\d{1,3})\b")
SECTION = re.compile(r"§\s*(\d+)|\bchapter\s+(\d+)\b", re.IGNORECASE)
# A backtick run in markdown quotes a string; it does not vouch for a page. The committed checker skips these as
# *mentions* and counts them separately, and the register has to count the same population or the two tools would
# disagree about how many citations the audit contains (`docs/audit/fix-log-scenario.md` tabulates dozens).
CODE = re.compile(r"`[^`\n]{1,200}`")
# The audit's citation scope, kept identical to the committed checker's selection so both tools count the same thing.
SCOPE_SUBS = ("src/construction_pm", "tests", "apps/web/src", "apps/web/e2e", "docs/audit")
SCOPE_NAMES = ("scenario", "e2e", "reflection")


@dataclass
class Booklet:
    """One committed document, described only by facts its own bytes state."""

    slug: str
    doc_ids: list[str]
    pdf_pages: int
    line_count: int
    #: `of M` -> the printed pages that series reaches, as measured (never as the guide's front matter claims)
    series: dict[int, set[int]] = field(default_factory=dict)

    @property
    def doc_id(self) -> str | None:
        return self.doc_ids[0] if self.doc_ids else None

    def footer_series(self, page: int) -> list[int]:
        """The booklets of this document that print `page` as a footer number."""
        return sorted(t for t, pages in self.series.items() if page in pages)

    def max_footer_page(self) -> int:
        return max((max(pages) for pages in self.series.values()), default=0)

    def is_pdf_page(self, page: int) -> bool:
        return 1 <= page <= self.pdf_pages

    def text_of_pdf_page(self, page: int) -> str | None:
        body = _raw(self.slug).split("\f")
        return body[page - 1] if 1 <= page <= len(body) else None

    def chapters(self) -> list[tuple[int, str, int, int]]:
        """(chapter number, title, first PDF page, last PDF page) from the committed bookmarks.

        ``outline.json`` records the PDF page a bookmark lands on, and the guide's own chapters are its depth-0
        bookmarks, so a chapter ends where the next begins. Front matter ("Contents", "About This Guide") is kept: a
        citation may name it, and dropping entries would silently shorten the spans of the chapters that follow.
        """
        path = HELP_ROOT / self.slug / "outline.json"
        if not path.exists():
            return []
        entries = json.loads(path.read_text(encoding="utf-8")).get("entries", [])
        tops = sorted((int(e["page"]), e.get("title", "")) for e in entries
                      if e.get("depth") == 0 and e.get("page"))
        out = []
        for i, (start, title) in enumerate(tops):
            end = (tops[i + 1][0] if i + 1 < len(tops) else self.pdf_pages)
            out.append((_chapter_number(title), title, start, max(start, end - 1)))
        return out

    def chapter_span(self, number: int) -> tuple[int, int] | None:
        for n, _title, start, end in self.chapters():
            if n == number:
                return (start, end)
        return None


_CACHE: dict[str, Booklet] = {}


def _raw(slug: str) -> str:
    """The committed text with CRLF folded to LF, the way the audit's checker reads every file.

    A working copy smudged to CRLF on Windows changes nothing about the footers, but the byte offset of every phrase
    would differ from what Linux CI sees, so the fold happens once here.
    """
    return (HELP_ROOT / slug / "pages.txt").read_bytes().replace(b"\r\n", b"\n").decode("utf-8", "replace")


def booklets(root: Path | None = None) -> dict[str, Booklet]:
    """Every indexed document keyed by its folder slug."""
    base = root or HELP_ROOT
    out: dict[str, Booklet] = {}
    for child in sorted(base.iterdir()):
        pages = child / "pages.txt"
        if not child.is_dir() or not pages.exists():
            continue
        if child.name in _CACHE and root is None:
            out[child.name] = _CACHE[child.name]
            continue
        text = pages.read_bytes().replace(b"\r\n", b"\n").decode("utf-8", "replace")
        counted = text.count("\f")
        pdf_pages = counted if text.endswith("\f") else counted + 1
        series: dict[int, set[int]] = {}
        for line in text.split("\n"):
            m = FOOTER.search(line)
            if m:
                series.setdefault(int(m.group(2)), set()).add(int(m.group(1)))
        # An id is *this* document's identity when the document prints it in its own running foot. The count, not the
        # first match, decides, because a guide can mention a companion document once.
        hits: dict[str, int] = {}
        for m in DOC_ID.finditer(text):
            hits[m.group(0)] = hits.get(m.group(0), 0) + 1
        ids = [k for k, _n in sorted(hits.items(), key=lambda x: -x[1])]
        bk = Booklet(slug=child.name, doc_ids=ids, pdf_pages=pdf_pages,
                     line_count=text.count("\n") + 1, series=series)
        out[child.name] = bk
        if root is None:
            _CACHE[child.name] = bk
    return out


def resolve(ref: str, root: Path | None = None) -> Booklet | None:
    """A document by folder slug or by the Oracle id printed inside it."""
    docs = booklets(root)
    if ref in docs:
        return docs[ref]
    for bk in docs.values():
        if ref.upper() in bk.doc_ids:
            return bk
    return None


def slug_for(doc_id: str, root: Path | None = None) -> str | None:
    bk = resolve(doc_id, root)
    return bk.slug if bk else None


def reading(bk: Booklet, page: int) -> tuple[str, list[int]]:
    """How a bare number is to be read in this document: a footer page, a PDF position, or neither.

    Both readings are legitimate in the audit's prose — the Engineering guide's Ch.14 dialogs are cited as footers
    while its companion Administration guide is cited by PDF position, because the latter restarts its footers every
    few pages. The function states which one a number can be, so a citation is never scored against a reading the
    document cannot support.
    """
    series = bk.footer_series(page)
    if series:
        return ("footer", series)
    if bk.is_pdf_page(page):
        return ("pdf-position", [])
    return ("unresolvable", [])


def pair_booklet(bk: Booklet, lo: int, hi: int) -> int | None:
    """The booklet whose own footers can hold both endpoints, or None when the sheet leaves the choice open.

    This is the identification rule SC-28 asked for. The 61-page scenario booklet of the Engineering guide cannot
    print page 112, so a cite written `p.112-114` names the 187-page reference region whether or not the line says
    so; but `p.19-20` is printed by four booklets, and guessing one of them would turn an unread citation into a
    wrong one. Exactly one candidate, or no answer.
    """
    both = set(bk.footer_series(lo)) & set(bk.footer_series(hi))
    return both.pop() if len(both) == 1 else None


def scope_files(root: Path) -> list[Path]:
    """The audit's citation scope: the same directories and name rule the committed checker walks."""
    files: list[Path] = []
    for sub in SCOPE_SUBS:
        d = root / sub
        if not d.is_dir():
            continue
        for path in sorted(d.rglob("*")):
            if not path.is_file() or path.suffix not in (".py", ".ts", ".tsx", ".mjs", ".md"):
                continue
            if not any(k in path.name for k in SCOPE_NAMES):
                continue
            if sub == "docs/audit" and path.name != "fix-log-scenario.md":
                continue
            files.append(path)
    return files


@dataclass
class Citation:
    rel: str
    line: int
    page: int
    page_to: int
    doc_ids: list[str]
    hint: int | None
    text: str
    section: int | None = None
    #: the id the *file* declares, used when the citing line itself names none
    file_default: str | None = None
    #: a page token inside a markdown code span: reported as a mention, never judged as a citation
    is_mention: bool = False

    @property
    def plural(self) -> bool:
        return self.page_to != self.page

    def sheet(self, docs: dict[str, Booklet]) -> Booklet | None:
        """The document this citation belongs to: the line's own id, else the file's declared id, else nothing.

        Lines 12 and 189 of `tests/e2e_baseline_inactivation_witness.py` cite "§8 p.61" without repeating the document,
        because line 11 of that file declares the whole witness `G57530-01`. Reading such a cite against the Engineering
        sheet is what produced SC-28's 19th unresolved row, so the declaration is part of the citation.
        """
        for doc in self.doc_ids:
            for bk in docs.values():
                if doc in bk.doc_ids:
                    return bk
        if self.file_default:
            for bk in docs.values():
                if self.file_default in bk.doc_ids:
                    return bk
        return None


def citations(root: Path | None = None, mentions: bool = False) -> list[Citation]:
    """Every page citation in scope, carrying the document ids its own line names.

    The first id on the line is taken as the claim: a line that cites two documents without saying which page belongs
    to which is a documentation defect, not something this function should guess about, and it is counted separately.
    A line that names none inherits the id the *file* declares — the one it prints most often, so a passing mention of
    a companion document cannot masquerade as the file's authority.

    With `mentions`, markdown code-span tokens come back flagged as such, which is how the census reports the skipped
    tally the committed checker reports. They stay out of the default walk: a register row quoting a citation is not
    itself a citation.
    """
    base = root or ROOT
    out: list[Citation] = []
    for path in scope_files(base):
        try:
            rel = path.relative_to(base).as_posix()
        except ValueError:
            continue
        text = path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8", "replace")
        counts = collections.Counter(DOC_ID.findall(text))
        declared = counts.most_common(1)[0][0] if counts else None
        markdown = rel.endswith(".md")
        for number, line in enumerate(text.split("\n"), 1):
            if markdown and number < 2:
                continue  # the checker skips a markdown file's title line: same selection, same counts
            ids = sorted(set(DOC_ID.findall(line)))
            hint = None
            for h in HINT.finditer(line):
                hint = int(h.group(1))
                break
            section = _section_of(SECTION.search(line))
            spans = list(CODE.finditer(line)) if markdown else []
            for m in CITE.finditer(line):
                lo = int(m.group(1))
                hi = int(m.group(2)) if m.group(2) else lo
                cited = Citation(rel, number, lo, hi, ids, hint, line.strip()[:160],
                                 section, declared,
                                 any(sp.start() <= m.start() < sp.end() for sp in spans))
                if cited.is_mention:
                    # a skipped mention is counted whatever its number says, exactly as the checker counts it; the
                    # range filter below only decides whether a *citation* is worth judging
                    if mentions:
                        out.append(cited)
                    continue
                if not 1 <= lo <= 400:
                    continue
                out.append(cited)
    return out


def classify(cit: Citation, docs: dict[str, Booklet]) -> dict:
    """What the committed sheet can say about one citation."""
    named = cit.sheet(docs)
    bk = named or docs.get("engineering-v26")
    #: how the document was identified: the cite's own line, the file's declared id, or the Engineering default
    scope = "line" if cit.doc_ids else ("file" if cit.file_default else "default")
    if bk is None:
        return {"sheet": None, "status": "no-sheet", "series": [], "cross_document": False,
                "scope": scope, "section": cit.section, "section_span": None, "section_matches": None,
                "pair_booklet": None}
    lo, hi = min(cit.page, cit.page_to), max(cit.page, cit.page_to)

    def out(status, series):
        # A citation that names a section (`§5`, "Chapter 8") can be checked a second way: the committed bookmarks say
        # which PDF pages that section spans, so a range outside the span is a wrong address even when the sheet has
        # pages high enough to look right. The check only means something once the document is identified — a bare
        # "§29" in an internal register citation names a matrix section, not a Help chapter, so scoring it against the
        # default sheet would manufacture a disagreement out of a cite that never claimed a Help document.
        anchor = cit.section if scope != "default" else None
        span = bk.chapter_span(anchor) if anchor else None
        agrees = (span[0] <= lo and hi <= span[1]) if span else None
        return {"sheet": bk.slug, "status": status, "series": series,
                "cross_document": named is not None and named.slug != "engineering-v26",
                "scope": scope, "section": cit.section, "section_span": span, "section_matches": agrees,
                "pair_booklet": pair_booklet(bk, lo, hi)}

    if cit.hint is not None:
        if cit.hint in bk.footer_series(lo):
            return out("footer", [cit.hint])
        if bk.is_pdf_page(lo) and bk.is_pdf_page(hi):
            return out("pdf-position", [])
        return out("hint-not-in-document", [])
    both = set(bk.footer_series(lo)) & set(bk.footer_series(hi))
    if both:
        return out("footer", sorted(both))
    all_pages = set().union(*bk.series.values()) if bk.series else set()
    if lo in all_pages or hi in all_pages:
        return out("footer-half", bk.footer_series(lo) or bk.footer_series(hi))
    if bk.is_pdf_page(lo) and bk.is_pdf_page(hi):
        return out("pdf-position", [])
    return out("unresolvable", [])


def _section_of(match) -> int | None:
    if not match:
        return None
    return int(match.group(1) or match.group(2))


def parse_claim(claim: str) -> dict | None:
    """Read a citation written the way the audit writes it: `G57530-01 §5 pp.43-51`."""
    ids = DOC_ID.findall(claim)
    sec = SECTION.search(claim)
    m = re.search(r"pp?\.\s?(\d{1,3})(?:\s*(?:-|–|—)\s*(?:pp?\.\s?)?(\d{1,3}))?", claim)
    if not m:
        return None
    return {"doc_id": ids[0] if ids else None, "section": _section_of(sec),
            "page": int(m.group(1)), "page_to": int(m.group(2)) if m.group(2) else int(m.group(1))}


def _chapter_number(title: str) -> int:
    m = re.match(r"\s*(\d+)", title or "")
    return int(m.group(1)) if m else 0


def check_claim(claim: str, root: Path | None = None) -> dict:
    """Answer one written citation: document, reading, and whether a named section's span covers the range."""
    parsed = parse_claim(claim)
    if not parsed:
        raise SystemExit("ABORT no page range found in %r" % claim)
    docs = booklets(root)
    ref = parsed["doc_id"] or "engineering-v26"
    bk = resolve(ref, root)
    if bk is None:
        return {"claim": claim, "known_document": False, "slug": None}
    lo, hi = min(parsed["page"], parsed["page_to"]), max(parsed["page"], parsed["page_to"])
    r_lo, s_lo = reading(bk, lo)
    r_hi, s_hi = reading(bk, hi)
    span = bk.chapter_span(parsed["section"]) if parsed["section"] else None
    matches = None
    if span is not None:
        matches = span[0] <= lo and hi <= span[1]
    return {"claim": claim, "known_document": True, "slug": bk.slug, "doc_id": bk.doc_id,
            "range": (lo, hi), "lo": (r_lo, s_lo), "hi": (r_hi, s_hi),
            "pair_booklet": pair_booklet(bk, lo, hi),
            "section": parsed["section"], "section_span": span,
            "section_matches": matches,
            "pdf_pages": bk.pdf_pages, "max_footer_page": bk.max_footer_page()}


# --------------------------------------------------------------------------- commands

def _cmd_docs() -> int:
    for bk in booklets().values():
        series = ", ".join("%d..%d of %d" % (min(p), max(p), t) for t, p in sorted(bk.series.items()))
        print("%-24s %s | pdf pages %4d | footer booklets: %s" % (bk.slug, ",".join(bk.doc_ids) or "-",
                                                                  bk.pdf_pages, series or "none"))
    return 0


def _cmd_page(ref: str, number: str) -> int:
    bk = resolve(ref)
    if bk is None:
        print("unknown document %r; known: %s" % (ref, ", ".join(sorted(
            [b.doc_id or b.slug for b in booklets().values()] + list(booklets())))), file=sys.stderr)
        return 2
    body = bk.text_of_pdf_page(int(number))
    if body is None:
        print("page %s outside 1..%d for %s" % (number, bk.pdf_pages, bk.slug), file=sys.stderr)
        return 2
    print("===== %s (%s) PDF page %s =====" % (bk.slug, bk.doc_id, number))
    print(body.rstrip())
    return 0


def _cmd_reading(ref: str, pages: list[str]) -> int:
    bk = resolve(ref)
    if bk is None:
        print("unknown document %r" % ref, file=sys.stderr)
        return 2
    print("%s | %d PDF pages | largest footer page %d | booklets %s"
          % (bk.slug, bk.pdf_pages, bk.max_footer_page(), sorted(bk.series)))
    for p in pages:
        kind, series = reading(bk, int(p))
        print("  p.%-4s -> %s%s" % (p, kind, (" " + str(series)) if series else ""))
    return 0


def _cmd_chapter(ref: str, number: str) -> int:
    bk = resolve(ref)
    if bk is None:
        print("unknown document %r" % ref, file=sys.stderr)
        return 2
    want = int(number) if number.isdigit() else None
    for n, title, start, end in bk.chapters():
        if want is None or n == want:
            print("  %2d  %s  PDF pp.%d-%d" % (n, title, start, end))
    span = bk.chapter_span(want) if want is not None else None
    if want is not None and span is None:
        print("no depth-0 bookmark numbered %d in %s" % (want, bk.slug), file=sys.stderr)
        return 1
    return 0


def _cmd_census(root: Path) -> int:
    docs = booklets()
    every = citations(root, mentions=True)
    cites = [c for c in every if not c.is_mention]
    skipped = len(every) - len(cites)
    stats: dict[str, int] = {}
    scope: dict[str, int] = {}
    cross: list[tuple[Citation, dict]] = []
    sectioned = {"match": 0, "mismatch": 0, "no-span": 0, "unanchored": 0}
    for c in cites:
        info = classify(c, docs)
        stats[info["status"]] = stats.get(info["status"], 0) + 1
        scope[info["scope"]] = scope.get(info["scope"], 0) + 1
        if info["section"]:
            if info["scope"] == "default":
                sectioned["unanchored"] += 1
            elif info["section_span"] is None:
                sectioned["no-span"] += 1
            else:
                sectioned["match" if info["section_matches"] else "mismatch"] += 1
        if info["cross_document"]:
            cross.append((c, info))
    named = len([c for c in cites if c.doc_ids])
    print("citations in scope: %d | lines naming a document id: %d | cross-document: %d"
          % (len(cites), named, len(cross)))
    print("markdown code-span mentions skipped: %d" % skipped)
    print("document identified from: %s" % dict(sorted(scope.items())))
    for k in sorted(stats):
        print("  %-18s %d" % (k, stats[k]))
    print("  citations naming a section: %d (span agrees %d, disagrees %d, section not in bookmarks %d, "
          "no document claimed %d)"
          % (sum(sectioned.values()), sectioned["match"], sectioned["mismatch"], sectioned["no-span"],
             sectioned["unanchored"]))
    print("cross-document citations:")
    for c, info in cross:
        print("  %-52s:%-6d p.%d-%d -> %s [%s, scoped by %s]"
              % (c.rel, c.line, c.page, c.page_to, info["sheet"], info["status"], info["scope"]))
    bad = [c for c, i in cross if i["status"] == "unresolvable"] + \
          [c for c, i in ((c, classify(c, docs)) for c in cites) if i["status"] == "hint-not-in-document"]
    print("citations no committed sheet can place: %d" % len(bad))
    for c in bad:
        print("  %-52s:%-6d p.%d-%d ids %s" % (c.rel, c.line, c.page, c.page_to, ",".join(c.doc_ids) or "-"))
    return 0


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "docs":
        return _cmd_docs()
    if cmd == "page" and len(rest) == 2:
        return _cmd_page(rest[0], rest[1])
    if cmd == "reading" and rest:
        return _cmd_reading(rest[0], rest[1:])
    if cmd == "chapter" and rest:
        return _cmd_chapter(rest[0], rest[1] if len(rest) > 1 else "")
    if cmd == "check" and rest:
        import pprint
        pprint.pprint(check_claim(" ".join(rest)), sort_dicts=False)
        return 0
    if cmd == "census":
        root = ROOT
        if "--root" in rest:
            root = Path(rest[rest.index("--root") + 1])
        return _cmd_census(root)
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
