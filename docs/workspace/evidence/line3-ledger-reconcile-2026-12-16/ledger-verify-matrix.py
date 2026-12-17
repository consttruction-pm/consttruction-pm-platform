"""Escaped-pipe-aware shape + status verifier for the v26 acceptance matrix.

Usage: py -3 verify-matrix.py <path-to-matrix.md>
Exit 0 only when both tables are well-shaped.
"""
import collections
import io
import re
import sys

CELL = re.compile(r"(?<!\\)\|")


def cells(line):
    return [c.strip() for c in CELL.split(line.strip().strip("|"))]


def main(path):
    lines = io.open(path, encoding="utf-8", newline="").read().split("\n")
    i_hdr = next(i for i, l in enumerate(lines) if l.startswith("| ID | Requirement |"))
    rows, bad = [], []
    for i in range(i_hdr + 2, len(lines)):
        l = lines[i]
        if not l.startswith("|"):
            break
        c = cells(l)
        (rows if len(c) == 6 else bad).append((i + 1, c))
    j_hdr = next(i for i, l in enumerate(lines) if l.startswith("| Date | ID |"))
    hrows, hbad = [], []
    for i in range(j_hdr + 2, len(lines)):
        l = lines[i]
        if not l.startswith("|"):
            break
        c = cells(l)
        (hrows if len(c) == 4 else hbad).append((i + 1, c))
    hist = collections.Counter(c[5].split()[0].strip("`(").upper() for _, c in rows)
    print("main_rows=%d main_shape_problems=%d" % (len(rows), len(bad)))
    for n, c in bad:
        print("  BAD_MAIN line=%d cells=%d id=%r" % (n, len(c), c[0]))
    print("history_rows=%d history_shape_problems=%d" % (len(hrows), len(hbad)))
    for n, c in hbad:
        print("  BAD_HIST line=%d cells=%d id=%r" % (n, len(c), c[0]))
    watch = ("PRO-002", "TOOLS-001", "AUTH-001", "DOC-002", "RES-007", "TRK-003")
    idx = {c[0]: c for _, c in rows}
    for w in watch:
        hit = [v for k, v in idx.items() if k.startswith(w)]
        for c in hit:
            print("ROW %-9s token=%r head=%r" % (w, c[5][:60], c[1][:45]))
    print("histogram=" + " ".join("%s:%d" % (k, v) for k, v in sorted(hist.items())))
    print("TOTALS status_rows=%d open=%d" % (
        len(rows),
        sum(v for k, v in hist.items() if k not in ("VERIFIED", "NOT_APPLICABLE"))))
    if bad or hbad:
        print("VERDICT=RED")
        return 1
    print("VERDICT=GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
