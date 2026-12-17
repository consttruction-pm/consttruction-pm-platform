"""Splice section 2.3 into the v26 acceptance matrix, additively.

The inserted block is the prose file followed by the emitted table, byte for byte. Nothing else in
the matrix may change: no requirement row, no status token, no section 2.1 row other than the one
this unit repairs. Refuses to run twice.

Usage:
    py -3 ledger-witness-splice.py --check     # report what would change, write nothing
    py -3 ledger-witness-splice.py --write     # apply
"""
import argparse
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CELL = re.compile(r"(?<!\\)\|")
ANCHOR = "## 3. Window completion checklist"
HEADING = "### 2.3 Witness-pointer reachability on `main`"
REPAIR_OLD = "c117e491d\u2026`, captured 2026-12-14T09:38:09.203Z, evidence "
REPAIR_NEW = ("c117e491d\u2026`, the tested branch commit of PR #2412 which `main` does not contain "
              "because that pull request was squash-merged as `14f229382766`, captured "
              "2026-12-14T09:38:09.203Z, evidence ")


def root():
    return subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                          text=True).stdout.strip()


def read(path):
    return io.open(path, encoding="utf-8", newline="").read()


def lines_of(path):
    return [l.rstrip("\r") for l in read(path).replace("\r\n", "\n").split("\n") if l.strip()]


def cells(line):
    return [c.strip() for c in CELL.split(line.strip().strip("|"))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--check", action="store_true", help="default behaviour; accepted for symmetry")
    ap.add_argument("--matrix")
    args = ap.parse_args()
    repo = root()
    mpath = args.matrix or os.path.join(
        repo, "docs", "workspace", "architecture",
        "v26-window-traceability-and-acceptance-matrix.md")
    raw = read(mpath)
    n_crlf = raw.count("\r\n")
    n_lf = raw.count("\n")
    if n_crlf != n_lf or n_lf == 0:
        print("VERDICT=RED reason=mixed_line_endings crlf=%d lf=%d" % (n_crlf, n_lf))
        return 1
    text = raw.replace("\r\n", "\n")
    lines = text.split("\n")

    if any(l.startswith(HEADING) for l in lines):
        print("VERDICT=REFUSED reason=section_2.3_already_present")
        return 1
    hits = [i for i, l in enumerate(lines) if l.strip() == ANCHOR]
    if len(hits) != 1:
        print("VERDICT=RED reason=anchor_count_%d" % len(hits))
        return 1
    at = hits[0]

    prose = lines_of(os.path.join(HERE, "section-23-prose.md"))
    table = lines_of(os.path.join(HERE, "witness-table.md"))
    hist_row = lines_of(os.path.join(HERE, "history-row.md"))
    if len(hist_row) != 1 or len(cells(hist_row[0])) != 4:
        print("VERDICT=RED reason=history_row_is_not_one_four_cell_line")
        return 1
    if not prose[0].startswith(HEADING):
        print("VERDICT=RED reason=prose_does_not_open_with_the_heading")
        return 1
    if any(l.startswith("|") for l in prose):
        print("VERDICT=RED reason=prose_contains_table_lines")
        return 1
    bad = [l for l in table if len(cells(l)) != 7]
    if bad:
        print("VERDICT=RED reason=table_cells_not_seven lines=%d e.g. %r" % (len(bad), bad[0][:70]))
        return 1
    if len(table) < 4:
        print("VERDICT=RED reason=table_too_short=%d" % len(table))
        return 1

    block = prose + [""] + table + [""]
    base_req = [l for l in lines if len(cells(l)) == 6 and l.startswith("|")]
    base_hist = [l for l in lines if len(cells(l)) == 4 and l.startswith("|")]
    head_before = lines[:at]
    tail_before = lines[at:]

    new = head_before + block + tail_before
    if new[:at] != head_before or new[at + len(block):] != tail_before:
        print("VERDICT=RED reason=section_2.3_insertion_not_contiguous")
        return 1

    j = next((i for i, l in enumerate(lines) if l.startswith("| Date | ID |")), None)
    if j is None or j + 1 >= len(lines) or not re.match(r"^\|[-\s|]+\|$", lines[j + 1]):
        print("VERDICT=RED reason=history_header_not_found")
        return 1
    out = new[:j + 2] + hist_row + new[j + 2:]
    if out[:j + 2] != new[:j + 2] or out[j + 3:] != new[j + 2:]:
        print("VERDICT=RED reason=history_row_insertion_not_contiguous")
        return 1

    # the SCH-006 pointer repair, asserted as a single unambiguous replacement
    joined = "\n".join(out)
    if joined.count(REPAIR_OLD) != 1:
        print("VERDICT=RED reason=repair_anchor_count_%d" % joined.count(REPAIR_OLD))
        return 1
    joined = joined.replace(REPAIR_OLD, REPAIR_NEW)
    out = joined.split("\n")

    req_after = [l for l in out if len(cells(l)) == 6 and l.startswith("|")]
    hist_after = [l for l in out if len(cells(l)) == 4 and l.startswith("|")]
    print("block_lines=%d (prose=%d table=%d) history_row_lines=%d" % (
        len(block), len(prose), len(table), len(hist_row)))
    print("matrix_lines=%d -> %d (+%d)" % (len(lines), len(out), len(out) - len(lines)))
    print("requirement_six_cell_lines=%d -> %d" % (len(base_req), len(req_after)))
    print("history_four_cell_lines=%d -> %d (this unit adds one section 2.1 row)" % (
        len(base_hist), len(hist_after)))
    if len(req_after) != len(base_req):
        print("VERDICT=RED reason=six_cell_line_count_moved")
        return 1
    if len(hist_after) != len(base_hist) + 1:
        print("VERDICT=RED reason=history_row_count_not_base_plus_one")
        return 1
    if len(out) - len(lines) != len(block) + 1:
        print("VERDICT=RED reason=line_delta_not_insertion_only delta=%d expect=%d" % (
            len(out) - len(lines), len(block) + 1))
        return 1
    if not args.write:
        print("VERDICT=CHECKED")
        return 0
    io.open(mpath, "w", encoding="utf-8", newline="").write("\r\n".join(out))
    print("VERDICT=WRITTEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
