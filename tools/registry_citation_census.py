"""Census over the coordinates in ``docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md``.

The registry document cites source lines in two shapes. ``tools/assistant_audit_matrix.py --cites`` reads
the *other* document, so nothing else in the repository checked these, and a catalog whose prose leads the
code it describes is exactly the failure this slice is meant to make loud: an anchor that survives its
module growing is an anchor nobody read.

Three legs, because the shapes fail differently.

* **links** — every ``file:///…#L<N>`` URL resolves inside this checkout, at a line the file has, and not a
  blank one. The absolute prefix is ignored deliberately: the document's links are written against the
  canonical ``consttruction-pm-platform`` checkout while the instrument runs from any worktree, so what is
  resolved is the path after a known top-level directory (``src``, ``tests``, ``docs``, ``tools``, ``apps``).
* **text/fragment** — a link is one claim, so the visible ``module.py:N`` and its ``#LN`` fragment must
  agree. A slice that re-pins the text and forgets the fragment is caught here and nowhere else.
* **continuations** — a bare ``:NNN`` inherits the last ``xxx.py`` named before it *in the same sentence*,
  because prose here is hard-wrapped. These are counted and printed, never failed on: a sentence that cites
  two files legitimately, or a dated record that quotes a coordinate it knows to be superseded, is prose
  this rule cannot read.

Usage::

    PYTHONPATH=src py -3 tools/registry_citation_census.py            # exit 0 when every coordinate holds
    PYTHONPATH=src py -3 tools/registry_citation_census.py --quiet     # counts and verdict only
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md"

LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)\)")
ANCHOR = re.compile(r"#L(\d+)$")
TOPS = ("src/", "tests/", "docs/", "tools/", "apps/")
CITED = re.compile(r"([A-Za-z0-9_./-]+\.(?:py|md))#?L?:?(\d+)?|(?<![A-Za-z0-9_/.]):(\d{2,5})\b")

CACHE: dict[str, list[str] | None] = {}


def lines_for(cited: str) -> list[str] | None:
    """Lines of a cited file inside this checkout, or ``None`` when it is not here.

    Accepts a checkout-relative path, a bare module name (resolved by scanning ``src``, which is how prose
    writes most coordinates), or a full path from another checkout — the last two only after ``topcut``
    strips the foreign prefix, so a citation cannot resolve to the file it names on some other tree.
    """
    if cited not in CACHE:
        rel = topcut(cited) or cited
        p = REPO / rel
        body: list[str] | None = None
        if p.is_file():
            body = p.read_text(encoding="utf-8", errors="ignore").replace("\r\n", "\n").splitlines()
        elif rel.endswith(".py") and "/" not in rel:
            hits = [h for h in (REPO / "src").rglob(rel) if h.is_file()]
            if len(hits) == 1:
                body = hits[0].read_text(encoding="utf-8", errors="ignore").replace("\r\n", "\n").splitlines()
        CACHE[cited] = body
    return CACHE[cited]


def topcut(path: str) -> str | None:
    """The part of a cited path that starts at a known top-level directory, or ``None``.

    The document's links are written against the canonical ``consttruction-pm-platform`` checkout while the
    instrument runs from any worktree, so an absolute prefix carries no information here — and it cannot be
    resolved naively either, because joining ``/CUBI/Documents/GitHub/…`` onto a worktree root lands on the
    *other* checkout if this machine happens to have one. Template links (``%s/…``, ``…#Lm``) name no file in
    the repository and resolve to nothing.
    """
    if "://" in path:
        if not path.startswith("file:///"):
            return None
        path = path[len("file:///"):]
    for top in TOPS:
        i = path.find("/" + top)
        if i != -1:
            return path[i + 1 :]
        if path.startswith(top):
            return path
    return None


def rel_of(url: str) -> str | None:
    """The checkout-relative path a URL names, or ``None`` when it names no file in this repository."""
    return topcut(url.split("#", 1)[0])


def coordinate(label: str, body: list[str] | None, n: int) -> str | None:
    """A line number must be a line the file has, and a line with something on it."""
    if body is None:
        return f"{label} — not in this checkout"
    if not 0 < n <= len(body):
        return f"{label} — the file has {len(body)} lines"
    if not body[n - 1].strip():
        return f"{label} — blank line"
    return None


def link_leg(text: str) -> tuple[int, list[str], list[str], int]:
    checked = 0
    bad: list[str] = []
    skipped: list[str] = []
    uncoordinated = 0
    for visible, url in LINK.findall(text):
        rel = rel_of(url)
        if rel is None:
            if ANCHOR.search(url) or url.startswith(("file:///", "%s/", "…")):
                skipped.append(url)
            continue
        frag = ANCHOR.search(url)
        if not frag:
            uncoordinated += 1
            if lines_for(rel) is None:
                bad.append(f"LINK {rel} — not in this checkout")
            continue
        checked += 1
        label = f"{rel}#L{frag.group(1)}"
        miss = coordinate(label, lines_for(rel), int(frag.group(1)))
        if miss:
            bad.append(f"LINK {miss}")
    return checked, bad, skipped, uncoordinated


def visible_leg(text: str) -> list[str]:
    """A link's visible ``module.py:N`` and its ``#LN`` fragment must name the same line."""
    bad: list[str] = []
    for visible, url in LINK.findall(text):
        frag = ANCHOR.search(url)
        shown = re.search(r":(\d+)", visible)
        if frag and shown and shown.group(1) != frag.group(1):
            bad.append(
                f"TEXT [{visible}] — visible :{shown.group(1)} against fragment #L{frag.group(1)}"
            )
    return bad


def continuation_leg(text: str) -> tuple[int, list[str]]:
    counted = 0
    misses: list[str] = []
    for sentence in re.split(r"(?<=[.;])\s+", text.replace("\n", " ")):
        last: str | None = None
        for token in CITED.finditer(sentence):
            if token.group(1):
                last = token.group(1)
                continue
            if last is None:
                continue
            body = lines_for(last)
            if body is None:
                continue
            counted += 1
            n = int(token.group(3))
            miss = coordinate(f":{n} after {last}", body, n)
            if miss:
                misses.append(miss)
    return counted, misses


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quiet", action="store_true", help="print counts and verdict only")
    args = ap.parse_args(argv)
    if not DOC.is_file():
        print(f"no such document: {DOC}")
        return 2
    text = DOC.read_text(encoding="utf-8")
    checked, bad, skipped, uncoordinated = link_leg(text)
    bent = visible_leg(text)
    continuation, misses = continuation_leg(text)
    print(
        f"checked {checked} link coordinates, {uncoordinated} links without one, "
        f"{len(bent)} text/fragment disagreements, {continuation} bare continuations, "
        f"bad {len(bad) + len(bent)}"
    )
    if not args.quiet:
        for line in bad + bent:
            print("  ", line)
        print(f"continuation misses {len(misses)} (informational, sentence-scoped)")
        for line in misses:
            print("  ~", line)
        if skipped:
            print(f"skipped shapes this instrument cannot resolve: {sorted(set(skipped))}")
    return 1 if bad or bent else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
