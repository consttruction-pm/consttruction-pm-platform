"""Splice section 2.4 into the v26 acceptance matrix, additively, and prove that nothing else moved.

Two modes. The insert mode is what landed the unit: it writes the section 2.4 block just before
section 3 and one section 2.1 history row, and refuses to run twice. The replace mode is what a
follow-up on the same subsection needs: it swaps the existing section 2.4 block for the bundle's
prose and table files, keeps every other byte of the document, and reports the line delta it caused.
In both modes the inserted block is the prose file, a blank line, the emitted summary table and a
blank line. No requirement row, no status token and no existing history row may change - this unit
measures pointers, it does not repair them.

Usage:
    py -3 ledger-rowpointer-splice.py --check                 # report, write nothing (default)
    py -3 ledger-rowpointer-splice.py --write                 # insert section 2.4
    py -3 ledger-rowpointer-splice.py --replace --write       # swap the existing block for the files
"""
import argparse
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CELL = re.compile(r"(?<!\\)\|")
HEX = re.compile(r"\b(?=[0-9a-f]{7,40}\b)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
ANCHOR = "## 3. Window completion checklist"
HEADING = "### 2.4 Requirement-row pointer reachability on `main`"
MATRIX_REL = os.path.join("docs", "workspace", "architecture",
                          "v26-window-traceability-and-acceptance-matrix.md")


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
    ap.add_argument("--replace", action="store_true",
                    help="swap the existing section 2.4 block instead of inserting a new one")
    ap.add_argument("--matrix")
    args = ap.parse_args()
    repo = root()
    mpath = args.matrix or os.path.join(repo, *MATRIX_REL.split(os.sep))
    raw = read(mpath)
    n_crlf = raw.count("\r\n")
    n_lf = raw.count("\n")
    if n_lf == 0 or (n_crlf and n_crlf != n_lf):
        print("VERDICT=RED reason=mixed_line_endings crlf=%d lf=%d" % (n_crlf, n_lf))
        return 1
    eol = "\r\n" if n_crlf else "\n"
    text = raw.replace("\r\n", "\n")
    lines = text.split("\n")

    present = [i for i, l in enumerate(lines) if l.startswith(HEADING)]
    if args.replace:
        if len(present) != 1:
            print("VERDICT=RED reason=section_2.4_block_count=%d" % len(present))
            return 1
        start = present[0]
        end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), None)
        if end is None or end - start < 4:
            print("VERDICT=RED reason=section_2.4_block_end_not_found start=%d end=%s"
                  % (start, end))
            return 1
        if lines[end - 1].strip():
            print("VERDICT=RED reason=block_does_not_end_on_a_blank_line line=%d" % end)
            return 1
        head_before, tail_before, removed = lines[:start], lines[end:], end - start
        print("mode=replace block=%d..%d (%d lines, ends before %r)"
              % (start + 1, end, removed, lines[end][:40]))
    else:
        if present:
            print("VERDICT=REFUSED reason=section_2.4_already_present")
            return 1
        hits = [i for i, l in enumerate(lines) if l.strip() == ANCHOR]
        if len(hits) != 1:
            print("VERDICT=RED reason=anchor_count_%d" % len(hits))
            return 1
        head_before, tail_before, removed = lines[:hits[0]], lines[hits[0]:], 0

    prose = lines_of(os.path.join(HERE, "section-24-prose.md"))
    table = lines_of(os.path.join(HERE, "rowpointer-summary.md"))
    hist_row = lines_of(os.path.join(HERE, "history-row.md"))
    if len(hist_row) != 1 or len(cells(hist_row[0])) != 4:
        print("VERDICT=RED reason=history_row_is_not_one_four_cell_line")
        return 1
    if HEX.search(hist_row[0]):
        print("VERDICT=RED reason=own_history_row_cites_a_hex_token:%s" % HEX.search(hist_row[0]).group())
        return 1
    if not prose[0].startswith(HEADING):
        print("VERDICT=RED reason=prose_does_not_open_with_the_heading")
        return 1
    if any(l.startswith("|") for l in prose):
        print("VERDICT=RED reason=prose_contains_table_lines")
        return 1
    if len(table[0]) < 4 or len(table) < 4:
        print("VERDICT=RED reason=table_too_short=%d" % len(table))
        return 1
    widths = {len(cells(l)) for l in table}
    if len(widths) != 1:
        print("VERDICT=RED reason=table_cell_widths_vary=%s" % sorted(widths))
        return 1
    n_cols = widths.pop()
    if n_cols != 10:
        print("VERDICT=RED reason=table_cells_not_ten=%d" % n_cols)
        return 1

    block = prose + [""] + table + [""]
    base_req = [l for l in lines if len(cells(l)) == 6 and l.startswith("|")]
    base_hist = [l for l in lines if len(cells(l)) == 4 and l.startswith("|")]

    new = head_before + block + tail_before
    if new[:len(head_before)] != head_before or \
            new[len(head_before) + len(block):] != tail_before:
        print("VERDICT=RED reason=section_2.4_insertion_not_contiguous")
        return 1

    hist_added = 0
    if any(l == hist_row[0] for l in lines):
        out = new
        print("history_row=already_present (this unit's row is in the document)")
    else:
        j = next((i for i, l in enumerate(lines) if l.startswith("| Date | ID |")), None)
        if j is None or j + 1 >= len(lines) or not re.match(r"^\|[-\s|]+\|$", lines[j + 1]):
            print("VERDICT=RED reason=history_header_not_found")
            return 1
        k = next((i for i, l in enumerate(new) if l.startswith("| Date | ID |")), None)
        if k is None or k == j:
            print("VERDICT=RED reason=history_header_moved_by_the_block")
            return 1
        out = new[:k + 2] + hist_row + new[k + 2:]
        hist_added = 1
        if out[:k + 2] != new[:k + 2] or out[k + 3:] != new[k + 2:]:
            print("VERDICT=RED reason=history_row_insertion_not_contiguous")
            return 1

    req_after = [l for l in out if len(cells(l)) == 6 and l.startswith("|")]
    hist_after = [l for l in out if len(cells(l)) == 4 and l.startswith("|")]
    print("block_lines=%d (prose=%d table=%d) history_row_lines=%d" % (
        len(block), len(prose), len(table), hist_added))
    print("matrix_lines=%d -> %d (+%d)" % (len(lines), len(out), len(out) - len(lines)))
    print("requirement_six_cell_lines=%d -> %d" % (len(base_req), len(req_after)))
    print("history_four_cell_lines=%d -> %d" % (len(base_hist), len(hist_after)))
    if len(req_after) != len(base_req):
        print("VERDICT=RED reason=six_cell_line_count_moved")
        return 1
    if req_after != base_req:
        print("VERDICT=RED reason=requirement_table_lines_changed")
        return 1
    tmp = list(hist_after)
    if hist_added:
        tmp.remove(hist_row[0])
    if tmp != base_hist:
        print("VERDICT=RED reason=history_rows_changed_beyond_the_insertion")
        return 1
    if len(hist_after) != len(base_hist) + hist_added:
        print("VERDICT=RED reason=history_row_count_not_base_plus_inserted")
        return 1
    want_delta = len(block) - removed + hist_added
    if len(out) - len(lines) != want_delta:
        print("VERDICT=RED reason=line_delta_not_insertion_only delta=%d expect=%d" % (
            len(out) - len(lines), want_delta))
        return 1
    if not args.write:
        print("VERDICT=CHECKED")
        return 0
    io.open(mpath, "w", encoding="utf-8", newline="").write(eol.join(out))
    print("VERDICT=WRITTEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
