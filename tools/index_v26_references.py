#!/usr/bin/env python3
"""Index the authoritative Version 26 reference set into the repository.

The Engineering audit cites Help and companion guides by *page number*, so a
page number is only worth recording if it stays stable across sessions and
machines. ``docs/reference/help/engineering-v26`` already does that for the
815-page P6 Professional Help: the PDF is committed and shipped with a page
text layer and a bookmark outline.

This tool rebuilds every document in the v26 set - the Help included - from a
local folder that holds the official PDFs::

    python tools/index_v26_references.py --source "D:/کنترل پروژه"
    python tools/index_v26_references.py --source <pdfs> --out /tmp/v26-repro

For each document it writes ``docs/reference/help/<slug>/`` containing:

* ``<original>.pdf``   - the official PDF, verbatim
* ``pages.txt``        - ``pdftotext -layout`` output, ``\\f`` between pages
* ``outline.json``     - the PDF bookmark tree (same schema as engineering-v26)
* ``index.json``       - per-page heading digest (Help only)

``DOCUMENTS`` records each committed copy's text encoding and JSON indent, so a
rebuild is byte-comparable; ``--out`` writes elsewhere and leaves the tree alone.

The committed text layer was produced with xpdf ``pdftotext`` 4.06: ``-layout``,
``-enc Latin1`` for the four companion guides and ``-enc UTF-8`` for the Help,
with CRLF folded to LF. Extraction therefore defaults to ``-layout`` and LF and
both are settable (``--no-layout``, ``--line-endings``). Other builds (poppler,
xpdf 3.x) indent and reflow the companion guides differently, so only xpdf 4.06
reproduces those ``pages.txt`` files byte-for-byte.

Nothing here is invented: an outline entry only records a title the PDF itself
carries and the page that PDF destination points at. A document whose outline
cannot be resolved is still indexed, but ``outline.json`` records the reason
instead of a guessed tree.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "docs" / "reference" / "help"

# Each document records the exact serialization its committed copy uses, so a
# rebuild is byte-comparable instead of merely similar:
#   text_encoding  - encoding passed to pdftotext (-enc) and used to read it back
#   json_indent    - indent for outline.json/index.json
#   page_index     - also write index.json (per-page heading digest)
DOCUMENTS: dict[str, dict[str, object]] = {
    "engineering-v26": {
        "pdf": "P6_PROFESSIONAL_HELP_G57535-02.pdf",
        "document": "P6 Professional Help",
        "edition": "V26",
        "text_encoding": "utf-8",
        "json_indent": 0,
        "page_index": True,
    },
    "user-guide-v26": {
        "pdf": "p6-professional-user-guide.pdf",
        "document": "P6 Professional User Guide",
        "edition": "V26",
        "text_encoding": "latin1",
        "json_indent": 1,
        "page_index": False,
    },
    "reporting-guide-v26": {
        "pdf": "p6-professional-reporting-guide.pdf",
        "document": "P6 Professional Reporting Guide",
        "edition": "V26",
        "text_encoding": "latin1",
        "json_indent": 1,
        "page_index": False,
    },
    "administration-v26": {
        "pdf": "p6-professional-administration-guide.pdf",
        "document": "P6 Professional Administration Guide",
        "edition": "V26",
        "text_encoding": "latin1",
        "json_indent": 1,
        "page_index": False,
    },
    "visualizer-help-v26": {
        "pdf": "p6-visualizer-help.pdf",
        "document": "P6 Visualizer Help",
        "edition": "V26",
        "text_encoding": "latin1",
        "json_indent": 1,
        "page_index": False,
    },
    "licensing-v26": {
        "pdf": "p6-professional-licensing-information-user-manual.pdf",
        "document": "P6 Professional Licensing Information User Manual",
        "edition": "V26",
        "text_encoding": "latin1",
        "json_indent": 1,
        "page_index": False,
    },
}

PDFTOTEXT_ENCODING = {"utf-8": "UTF-8", "latin1": "Latin1"}

# The committed pages.txt files were produced with xpdf's pdftotext 4.06. Other
# builds (poppler, xpdf 3.x) lay the same text out differently, so a rebuild on
# another build is comparable per page but not byte-for-byte.
REFERENCE_PDFTOTEXT = {"vendor": "xpdf", "version": "4.06"}

LINE_ENDINGS = ("lf", "native")

OBJ_RE = re.compile(rb"(\d+)\s+(\d+)\s+obj\b(.*?)endobj", re.DOTALL)
OUTLINES_REF_RE = re.compile(rb"/Outlines\s+(\d+)\s+\d+\s+R")
TITLE_RE = re.compile(rb"/Title\s*(\(|<)", re.DOTALL)
KIDS_RE = re.compile(rb"/Kids\s*\[(.*?)\]", re.DOTALL)
REF_IN_ARRAY_RE = re.compile(rb"(\d+)\s+\d+\s+R")
FIRST_RE = re.compile(rb"/First\s+(\d+)\s+\d+\s+R")
NEXT_RE = re.compile(rb"/Next\s+(\d+)\s+\d+\s+R")
PAGES_ROOT_RE = re.compile(rb"/Type\s*/Pages\b")
NAMES_TOKEN_RE = re.compile(
    rb"(\((?:[^()\\]|\\.)*\)|<[0-9A-Fa-f\s]*>)|(\[[^\]]*\])|(\d+\s+\d+\s+R)"
)
DEST_FORM_RE = re.compile(
    rb"/(?:Dest|D)\s*(\[[^\]]*\]|\((?:[^()\\]|\\.)*\)|<[0-9A-Fa-f\s]*>)", re.DOTALL
)


def _objstm_parts(head: bytes, data_raw: bytes) -> tuple[int, int, bytes] | None:
    """Return (count, first, inflated data) for an object stream.

    Oracle writes these dictionaries compactly and in varying key order
    (``/First 96/Length 576/N 11/Type/ObjStm``), so each key is located
    independently instead of assuming an order.
    """
    if b"/ObjStm" not in head or not data_raw:
        return None
    count = re.search(rb"/N\s+(\d+)", head)
    first = re.search(rb"/First\s+(\d+)", head)
    if not count or not first:
        return None
    try:
        data = zlib.decompress(data_raw)
    except zlib.error:
        try:
            data = zlib.decompressobj().decompress(data_raw)
        except zlib.error:
            return None
    return int(count.group(1)), int(first.group(1)), data


def read_objects(raw: bytes) -> tuple[dict[int, bytes], dict[int, bytes]]:
    """Return (object dictionaries, stream payloads) keyed by object number.

    Two passes, because a stream length can itself be an indirect reference:
    the first pass records where every ``N G obj`` header starts, which bounds
    each object without parsing streams; the second resolves ``/Length`` — direct
    or indirect — and slices the payload from it.

    Neither pass may reach from ``obj`` to the next ``endobj``: compressed data
    routinely contains that word, which silently truncates the object and drops
    every object-stream member behind it. ``stream`` is matched with a word
    boundary plus its required end-of-line so ``endstream`` cannot be mistaken
    for the start of a payload.

    Objects packed inside compressed object streams (``/Type /ObjStm``) are then
    unpacked into the same map, which is where PDF 1.5 Oracle documents keep most
    of their page tree, outline tree and name tree.
    """
    headers = [
        (int(match.group(1)), match.start(), match.end())
        for match in re.finditer(rb"(\d+)\s+(\d+)\s+obj\b", raw)
    ]
    objects: dict[int, bytes] = {}
    streams: dict[int, bytes] = {}
    header_end: dict[int, int] = {}
    for index, (number, _start, end) in enumerate(headers):
        objects[number] = b""
        header_end[number] = end

    def literal(number: int) -> int | None:
        """Read a small integer object such as an indirect ``/Length`` value."""
        end = header_end.get(number)
        if end is None:
            return None
        body = raw[end : end + 40].strip()
        match = re.match(rb"^(\d+)\s*(>>|endobj|$)", body) or re.match(rb"^(\d+)$", body)
        return int(match.group(1)) if match else None

    for index, (number, _start, end) in enumerate(headers):
        limit = headers[index + 1][1] if index + 1 < len(headers) else len(raw)
        span = raw[end:limit]
        stream_at = re.search(rb"\bstream\r?\n", span[:8000])
        endobj_at = re.search(rb"\bendobj\b", span)
        owns_stream = bool(stream_at) and (endobj_at is None or stream_at.start() < endobj_at.start())
        if owns_stream:
            head = span[: stream_at.start()]
            data_start = end + stream_at.end()
            length_match = re.search(rb"/Length\s+(\d+)(?:\s+(\d+)\s+R)?", head)
            length: int | None = None
            if length_match:
                length = (
                    literal(int(length_match.group(1)))
                    if length_match.group(2)
                    else int(length_match.group(1))
                )
            endstream = raw.find(b"endstream", data_start)
            boundary = endstream if endstream != -1 else limit
            if length and 0 < length <= max(0, boundary - data_start + 2):
                data_end = data_start + length
            else:
                data_end = boundary
            objects[number] = head
            if data_end > data_start:
                streams[number] = raw[data_start:data_end]
        else:
            objects[number] = span[: endobj_at.start()] if endobj_at else span

    for number, head in list(objects.items()):
        parts = _objstm_parts(head, streams.get(number, b""))
        if parts is None:
            continue
        count, first, data = parts
        try:
            pairs = [int(item) for item in data[:first].split()]
        except ValueError:
            continue
        for offset_index in range(min(count, len(pairs) // 2)):
            member = pairs[offset_index * 2]
            offset = pairs[offset_index * 2 + 1]
            start = first + offset
            stop = (
                first + pairs[offset_index * 2 + 3]
                if offset_index * 2 + 3 < len(pairs)
                else len(data)
            )
            objects.setdefault(member, data[start:stop])
    return objects, streams


def decode_string(blob: bytes) -> str:
    """Decode a PDF literal or hex string, honouring the UTF-16BE BOM."""
    text = blob.decode("latin-1")
    if text.startswith("\xfe\xff"):
        return text.encode("latin-1").decode("utf-16-be", "replace")
    out: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            nxt = text[index + 1]
            escapes = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "(": "(", ")": ")", "\\": "\\"}
            if nxt in escapes:
                out.append(escapes[nxt])
                index += 2
                continue
            if nxt.isdigit():
                digits = ""
                probe = index + 1
                while probe < len(text) and len(digits) < 3 and text[probe].isdigit():
                    digits += text[probe]
                    probe += 1
                out.append(chr(int(digits, 8)))
                index = probe
                continue
            if nxt in "\r\n":
                index += 2 if (nxt == "\r" and index + 2 < len(text) and text[index + 2] == "\n") else 1
                continue
        out.append(char)
        index += 1
    return "".join(out)


def read_string_after(objects: dict[int, bytes], body: bytes, opener: bytes) -> str:
    """Return the string value that starts right after ``opener`` in ``body``."""
    start = len(opener)
    if opener == b"(":
        depth = 1
        index = start
        while index < len(body):
            char = body[index : index + 1]
            if char == b"\\":
                index += 2
                continue
            if char == b"(":
                depth += 1
            elif char == b")":
                depth -= 1
                if depth == 0:
                    return decode_string(body[start:index])
            index += 1
        return decode_string(body[start:])
    end = body.find(b">", start)
    if end == -1:
        return ""
    try:
        raw = bytes.fromhex(body[start:end].decode("latin-1").strip())
    except ValueError:
        return ""
    if raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16-be", "replace")
    return raw.decode("latin-1")


def page_order(objects: dict[int, bytes]) -> dict[int, int]:
    """Map page object number -> 1-based page index.

    The tree is traversed the way a viewer reads it: from the /Pages root down
    through every intermediate node, in /Kids order. Reading only one node's
    /Kids understates a document whose page tree is several levels deep.
    """
    referenced: set[int] = set()
    for body in objects.values():
        kids = KIDS_RE.search(body)
        if kids:
            for kid in REF_IN_ARRAY_RE.finditer(kids.group(1)):
                referenced.add(int(kid.group(1)))

    roots = [
        number
        for number, body in objects.items()
        if PAGES_ROOT_RE.search(body) and number not in referenced
    ]
    if not roots:
        candidates = [n for n, body in objects.items() if PAGES_ROOT_RE.search(body) and KIDS_RE.search(body)]
        roots = sorted(
            candidates,
            key=lambda n: -len(KIDS_RE.search(objects[n]).group(1)),
        )[:1]

    order: dict[int, int] = {}
    visited: set[int] = set()

    def is_leaf(body: bytes) -> bool:
        return b"/Type /Page" in body or b"/Type/Page" in body

    def is_pages_node(body: bytes) -> bool:
        return PAGES_ROOT_RE.search(body) is not None

    def visit(node: int) -> None:
        if node in visited:
            return
        visited.add(node)
        body = objects.get(node, b"")
        kids = KIDS_RE.search(body)
        if kids:
            for kid in REF_IN_ARRAY_RE.finditer(kids.group(1)):
                child = int(kid.group(1))
                child_body = objects.get(child, b"")
                if is_leaf(child_body) and not is_pages_node(child_body):
                    order[child] = len(order) + 1
                else:
                    visit(child)
        elif is_leaf(body):
            order[node] = len(order) + 1

    for root in roots:
        visit(root)
    return order


def named_destinations(objects: dict[int, bytes], pages: dict[int, int]) -> dict[str, int]:
    """Resolve ``(ID_TOC_…)`` destinations through the /Dests name tree.

    These documents point bookmarks at *named* destinations, so without this
    pass every outline entry would lose its page. Oracle writes the pairs with
    no separator at all — ``(key)6857 0 R`` — so the /Names array is tokenized
    rather than matched with a spacing-dependent pattern.
    """
    lookup: dict[str, int] = {}
    for body in objects.values():
        names = re.search(rb"/Names\s*\[", body)
        if not names:
            continue
        tokens = NAMES_TOKEN_RE.finditer(body, names.end())
        pending: str | None = None
        for token in tokens:
            key, inline, ref = token.group(1), token.group(2), token.group(3)
            if key is not None:
                pending = decode_string(key)
                continue
            if pending is None:
                continue
            target: int | None = None
            if inline is not None:
                found = REF_IN_ARRAY_RE.search(inline)
                target = int(found.group(1)) if found else None
            elif ref is not None:
                found = REF_IN_ARRAY_RE.search(objects.get(int(ref.split()[0]), b""))
                target = int(found.group(1)) if found else None
            if target is not None and target in pages:
                lookup[pending] = pages[target]
            pending = None
    return lookup


def resolve_page(
    body: bytes,
    pages: dict[int, int],
    named: dict[str, int],
) -> int | None:
    """Return the page an outline item points at, in whichever form it uses."""
    match = DEST_FORM_RE.search(body)
    if not match:
        return None
    target = match.group(1)
    if target.startswith(b"["):
        ref = REF_IN_ARRAY_RE.search(target)
        return pages.get(int(ref.group(1))) if ref else None
    return named.get(decode_string(target))


def walk_outline(
    objects: dict[int, bytes],
    node: int | None,
    depth: int,
    seen: set[int],
    pages: dict[int, int],
    named: dict[str, int],
) -> list[dict]:
    entries: list[dict] = []
    current: int | None = node
    while current is not None and current not in seen:
        seen.add(current)
        body = objects.get(current, b"")
        title = ""
        title_match = TITLE_RE.search(body)
        if title_match:
            title = read_string_after(objects, body[title_match.end() - 1 :], title_match.group(1))
        entry: dict = {"depth": depth, "title": title.strip()}
        page = resolve_page(body, pages, named)
        if page:
            entry["page"] = page
        entries.append(entry)
        first = FIRST_RE.search(body)
        if first:
            entries.extend(
                walk_outline(objects, int(first.group(1)), depth + 1, seen, pages, named)
            )
        nxt = NEXT_RE.search(body)
        current = int(nxt.group(1)) if nxt else None
        if len(seen) > 50000:
            break
    return entries


def build_outline(pdf: Path) -> tuple[list[dict], str | None]:
    raw = pdf.read_bytes()
    objects, _streams = read_objects(raw)
    pages = page_order(objects)
    named = named_destinations(objects, pages)
    catalog = next(
        (body for body in objects.values() if b"/Type /Catalog" in body or b"/Type/Catalog" in body),
        None,
    )
    if catalog is None:
        return [], "NO_CATALOG"
    outlines = OUTLINES_REF_RE.search(catalog)
    if not outlines:
        return [], "NO_OUTLINES"
    head = objects.get(int(outlines.group(1)), b"")
    first = FIRST_RE.search(head)
    if not first:
        return [], "EMPTY_OUTLINES"
    entries = walk_outline(objects, int(first.group(1)), 0, set(), pages, named)
    if not entries:
        return [], "UNRESOLVED_OUTLINE"
    return entries, None


def count_pages(pages_txt: str) -> int:
    return pages_txt.count("\f") or (1 if pages_txt.strip() else 0)


def normalize_line_endings(data: bytes) -> bytes:
    """Return ``data`` with CRLF and lone CR folded to LF.

    pdftotext writes the platform line separator, so an unnormalized rebuild on
    Windows would differ from the committed (LF) pages.txt for every document.
    """
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def pdftotext_command(
    pdf: Path, out: Path, text_encoding: str, *, layout: bool = True
) -> list[str]:
    """The pdftotext invocation for one document, ``-layout`` first."""
    command = ["pdftotext", "-q"]
    if layout:
        command.append("-layout")
    command += ["-enc", PDFTOTEXT_ENCODING[text_encoding], str(pdf), str(out)]
    return command


def extract_pages_text(
    pdf: Path,
    out: Path,
    *,
    text_encoding: str,
    layout: bool = True,
    line_endings: str = "lf",
) -> bytes:
    """Run pdftotext into ``out`` and return its bytes, LF-normalized by default."""
    subprocess.run(
        pdftotext_command(pdf, out, text_encoding, layout=layout),
        check=True,
        capture_output=True,
    )
    data = out.read_bytes()
    if line_endings == "lf":
        normalized = normalize_line_endings(data)
        if normalized != data:
            out.write_bytes(normalized)
        return normalized
    return data


def pdftotext_toolchain() -> dict:
    """Identify the installed pdftotext build.

    The reproduction gate can only demand byte-identical pages.txt from the
    build that produced them (xpdf 4.06); poppler reports the same option set
    but indents and reflows differently.
    """
    try:
        completed = subprocess.run(
            ["pdftotext", "-v"], capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        return {"available": False, "vendor": None, "version": None}
    output = f"{completed.stdout or ''}{completed.stderr or ''}"
    version_match = re.search(r"pdftotext version ([\w.]+)", output)
    if "Poppler" in output:
        vendor = "poppler"
    elif "xpdf" in output.lower() or "Glyph & Cog" in output:
        vendor = "xpdf"
    else:
        vendor = "unknown"
    return {
        "available": True,
        "vendor": vendor,
        "version": version_match.group(1) if version_match else None,
    }


def is_reference_extractor(toolchain: dict) -> bool:
    return (
        toolchain.get("vendor") == REFERENCE_PDFTOTEXT["vendor"]
        and toolchain.get("version") == REFERENCE_PDFTOTEXT["version"]
    )


CHAPTER_RE = re.compile(r"^Chapter\s+(\d+)$")
DIVIDER_RE = re.compile(r"^\d+$")


def _display_path(target: Path) -> str:
    try:
        return str(target.relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(target)


def build_page_index(pages_txt: str) -> dict:
    """Per-page digest: the first four non-empty lines, the heading and the chapter.

    The heading is the second line on a chapter opener (``Chapter N``) and the
    first line everywhere else; a page that only carries a divider number
    (``2``) stays outside the chapter. This mirrors the committed
    ``engineering-v26/index.json`` exactly.
    """
    chapters: list[dict] = []
    seen_chapters: set[int] = set()
    pages: list[dict] = []
    bodies = pages_txt.split("\f")
    if bodies and not bodies[-1].strip():
        bodies = bodies[:-1]
    for number, body in enumerate(bodies, start=1):
        lines = [line.strip() for line in body.splitlines() if line.strip()][:4]
        chapter = None
        heading = lines[0] if lines else ""
        if lines:
            if DIVIDER_RE.match(lines[0]) or CHAPTER_RE.match(lines[0]):
                heading = lines[1] if len(lines) > 1 else lines[0]
            opener = CHAPTER_RE.match(lines[0])
            if opener:
                chapter = int(opener.group(1))
                heading = lines[1] if len(lines) > 1 else lines[0]
                if chapter not in seen_chapters:
                    seen_chapters.add(chapter)
                    chapters.append(
                        {"number": chapter, "page": number, "runningHeader": heading}
                    )
        pages.append(
            {"page": number, "chapter": chapter, "heading": heading, "lines": lines}
        )
    return {"chapters": chapters, "pages": pages}


def index_document(
    slug: str,
    spec: dict,
    source: Path,
    out_root: Path,
    text_encoding: str,
    json_indent: int,
    page_index: bool,
    layout: bool = True,
    line_endings: str = "lf",
) -> dict:
    filename = str(spec["pdf"])
    src = source / filename
    if not src.exists():
        return {"slug": slug, "status": "MISSING", "file": filename}
    target = out_root / slug
    target.mkdir(parents=True, exist_ok=True)
    copied = target / filename
    if not copied.exists() or copied.stat().st_size != src.stat().st_size:
        shutil.copy2(src, copied)

    text_out = target / "pages.txt"
    pages_bytes = extract_pages_text(
        copied,
        text_out,
        text_encoding=text_encoding,
        layout=layout,
        line_endings=line_endings,
    )
    pages_txt = pages_bytes.decode(text_encoding, errors="replace")
    pages = count_pages(pages_txt)

    entries, outline_error = build_outline(copied)
    payload: dict = {
        "document": spec["document"],
        "edition": spec["edition"],
        "pdf": filename,
        "pages": pages,
        "entries": entries,
    }
    if outline_error:
        payload["outline_error"] = outline_error
    (target / "outline.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=json_indent), encoding="utf-8"
    )
    result = {
        "slug": slug,
        "status": "INDEXED",
        "file": filename,
        "pages": pages,
        "bookmarks": len(entries),
        "outline_error": outline_error,
        "text_encoding": text_encoding,
        "json_indent": json_indent,
        "path": _display_path(target),
    }
    if page_index:
        digest = build_page_index(pages_txt)
        (target / "index.json").write_text(
            json.dumps(digest, ensure_ascii=False), encoding="utf-8"
        )
        result["chapters"] = len(digest["chapters"])
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="Folder holding the official v26 PDFs")
    parser.add_argument(
        "--only",
        action="append",
        choices=sorted(DOCUMENTS),
        help="Index only the named slug (repeatable)",
    )
    parser.add_argument(
        "--out",
        help="Write artifacts here instead of docs/reference/help (keeps the tree untouched)",
    )
    parser.add_argument(
        "--text-encoding",
        choices=sorted(PDFTOTEXT_ENCODING),
        help="Override the per-document pages.txt encoding",
    )
    parser.add_argument(
        "--json-indent",
        type=int,
        help="Override the per-document outline.json/index.json indent",
    )
    parser.add_argument(
        "--no-layout",
        action="store_true",
        help="Drop pdftotext -layout and keep the raw reading order",
    )
    parser.add_argument(
        "--line-endings",
        choices=LINE_ENDINGS,
        default="lf",
        help="Normalize pages.txt line endings (default lf, matching the committed files)",
    )
    args = parser.parse_args(argv)

    source = Path(args.source)
    if not source.exists():
        print(f"source folder not found: {source}", file=sys.stderr)
        return 2

    out_root = Path(args.out) if args.out else REF
    wanted = args.only or sorted(DOCUMENTS)
    results = [
        index_document(
            slug,
            DOCUMENTS[slug],
            source=source,
            out_root=out_root,
            text_encoding=args.text_encoding or str(DOCUMENTS[slug]["text_encoding"]),
            json_indent=args.json_indent
            if args.json_indent is not None
            else int(DOCUMENTS[slug]["json_indent"]),
            page_index=bool(DOCUMENTS[slug]["page_index"]),
            layout=not args.no_layout,
            line_endings=args.line_endings,
        )
        for slug in wanted
    ]
    for item in results:
        print(json.dumps(item, ensure_ascii=False))
    return 0 if all(item["status"] == "INDEXED" for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
