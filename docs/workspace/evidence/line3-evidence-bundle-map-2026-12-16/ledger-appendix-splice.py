"""Splice the evidence-bundle appendix into the v26 matrix without touching a row.

The whole file is read, the new text is built in memory, every assertion is checked
against the in-memory result, and only then is the file written. This is the discipline
that `ledger-replay-note.txt` records as the reason: an earlier tool rebuilt the file
from one block and truncated it. Nothing here writes unless the rebuilt file still
contains the original head, the original tail, a byte-identical requirement table, and
the history table plus exactly one new row.

  py -3 ledger-appendix-splice.py --check
  py -3 ledger-appendix-splice.py --write
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, *[os.pardir] * 4))
MATRIX = os.path.join(ROOT, "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md")
BLOCK = os.path.join(HERE, "bundle-appendix.md")
HIST_ROW = os.path.join(HERE, "history-row.md")
SEC3_ANCHOR = "## 3. Window completion checklist"
HIST_HDR = "| Date | ID |"
CELL = re.compile(r"(?<!\\)\|")

INTRO = (
    "### 2.2 Evidence bundles on `main` that no requirement row named\n"
    "\n"
    "The reconcile audit opened this gap and did not close it: witness exists on `main` with no\n"
    "pointer from this file. Measured again here, against `origin/main` `f30c00432` and excluding the\n"
    "bundle that runs the measurement, of the 48 directories under `docs/workspace/evidence/` dated\n"
    "2026-12-10 or later, 19 were named somewhere in this file and 29 were not.\n"
    "`ledger-bundle-map.py` in `docs/workspace/evidence/line3-evidence-bundle-map-2026-12-16/`\n"
    "re-derives that census from the repository itself - the commit that added each directory, the PR\n"
    "in its subject, the source paths that commit touched, and the matrix row ids the bundle names in\n"
    "its own filenames or markdown - and the table below is that tool's emitted output, not prose\n"
    "written by hand.\n"
    "\n"
    "The table names each bundle and says who owns it; it changes no status token. Pointers are\n"
    "deliberately not inserted into the requirement rows themselves: several of these rows belong to\n"
    "other delivery lines, and a row's evidence cell is that line's to edit. Where the owner register\n"
    "column reads `-`, the bundle belongs to a delivery line rather than to one of the three audit fix\n"
    "logs, and this line names no register document for it.\n"
    "\n"
    "These counts count themselves. They are a property of this file's text, so the same instrument\n"
    "reports `absent=29` at `--ref origin/main` and `absent=0` at `--ref HEAD` once this table exists;\n"
    "both readings are in `ledger-bundle-map.txt` beside the ref they were taken at. All this\n"
    "subsection claims is that every one of the 29 now has a named owner and a landing PR - not that\n"
    "any new witness was produced, and not that any row is closer to `VERIFIED`.\n"
    "\n"
)

CLOSER = (
    "\n"
    "One row is left `unattributed` on purpose (`workbook-roundtrip-2026-12-14`, PR #2442, 3 files,\n"
    "`tests` and `src/construction_pm/importing`): its name, contents and landing commit say nothing a\n"
    "row or a register can be matched to without inventing something. It is listed so the gap is\n"
    "visible rather than smoothed over.\n"
)


def cells(line):
    return [c.strip() for c in CELL.split(line.strip().strip("|"))]


def main():
    write = "--write" in sys.argv
    raw = io.open(MATRIX, encoding="utf-8", newline="").read()
    n_lf = raw.count("\n")
    n_crlf = raw.count("\r\n")
    print("lines=%d crlf=%d bare_lf=%d" % (n_lf, n_crlf, n_lf - n_crlf))
    assert n_lf == n_crlf, "mixed line endings; normalise first (ledger-normalise-crlf.py)"
    nl = "\r\n"
    lines = raw.split(nl)

    anchors = [i for i, l in enumerate(lines) if l.strip() == SEC3_ANCHOR]
    print("section3_anchor_occurrences=%d at %s" % (len(anchors), [a + 1 for a in anchors]))
    assert len(anchors) == 1, "anchor must be unique"
    already = [i + 1 for i, l in enumerate(lines) if l.startswith("### 2.2 Evidence bundles")]
    print("section_2_2_already_present_at=%s" % (already or "no"))
    if already:
        print("VERDICT=REFUSED (the appendix exists; revert the file before re-splicing)")
        return 1
    hdrs = [i for i, l in enumerate(lines) if l.startswith(HIST_HDR)]
    assert len(hdrs) == 1, "history header must be unique"
    hdr = hdrs[0]

    req_start = next(i for i, l in enumerate(lines) if l.startswith("| ID | Requirement |"))
    req_end = req_start
    while req_end + 1 < len(lines) and lines[req_end + 1].startswith("|"):
        req_end += 1
    hist_end = hdr
    while hist_end + 1 < len(lines) and lines[hist_end + 1].startswith("|"):
        hist_end += 1
    req_before = "\n".join(lines[req_start:req_end + 1])
    hist_before = "\n".join(lines[hdr:hist_end + 1])
    print("requirement_rows=%d history_rows=%d" % (req_end - req_start - 1, hist_end - hdr - 1))

    block = io.open(BLOCK, encoding="utf-8", newline="").read().replace("\r\n", "\n").rstrip("\n").split("\n")
    row_lines = io.open(HIST_ROW, encoding="utf-8", newline="").read().replace("\r\n", "\n").strip("\n").split("\n")
    assert len(block) >= 4 and block[0].startswith("| Evidence bundle |"), "appendix block missing its header"
    data = [l for l in block[2:] if l.strip()]
    print("appendix_rows=%d" % len(data))
    for l in [block[0], block[1]] + data:
        assert len(cells(l)) == 6, "appendix cell count %d in %r" % (len(cells(l)), l[:60])
    assert all(len(cells(l)) == 4 for l in row_lines), "history row must have 4 cells"

    insert_at = anchors[0]
    while lines[insert_at - 1].strip() == "":
        insert_at -= 1
    section = (INTRO + "\n".join(block) + "\n" + CLOSER).split("\n")
    new = (lines[:insert_at] + [""] + section + [""] + lines[insert_at:])
    new = new[:hdr + 2] + row_lines + new[hdr + 2:]

    req_after = "\n".join(new[req_start:req_end + 1])
    assert req_after == req_before, "requirement table changed"
    h_end2 = next(i for i in range(hdr + 2, len(new)) if not new[i].startswith("|"))
    rows_after = (h_end2 - 1) - hdr - 1
    print("history_rows_after=%d (delta %+d)" % (rows_after, rows_after - (hist_end - hdr - 1)))
    assert rows_after == (hist_end - hdr - 1) + len(row_lines), "history delta wrong"
    for l in row_lines:
        assert new.count(l) == 1, "inserted history row is not unique"
    assert new[0] == lines[0] and new[-1] == lines[-1], "head or tail moved"
    print("requirement_table_identical=%s" % (req_after == req_before))
    print("appendix_named_bundles=%d" % sum(1 for l in data if l.startswith("| `")))
    if not write:
        print("VERDICT=CHECKED (nothing written; pass --write to apply)")
        return 0
    io.open(MATRIX, "w", encoding="utf-8", newline="").write(nl.join(new))
    print("written lines=%d (was %d, +%d)" % (len(new), len(lines), len(new) - len(lines)))
    print("VERDICT=WRITTEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
