"""Check every path:line citation this unit's diff adds, against the tree it is booked on.

Scans the added lines of the whole unit diff (product, tests, register, ledger, matrix) and for each
``file.py:NNN`` or ``file.py:NNN-MMM`` reference reports whether the target file exists on this head and
whether the range fits inside it. A rebase shifts numbers, so the instrument is re-run after every rebase
rather than trusting the numbers the text was written with.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

REPO = "D:/CUBI/Documents/GitHub/cubi-line1-pub001"
PATTERN = re.compile(r"([A-Za-z0-9_./-]+\.(?:py|ts|tsx|md|tsv|mjs|json)):(\d{2,})(?:-(\d{2,}))?")
TRACKED = subprocess.run(
    ["git", "ls-files"], cwd=REPO, capture_output=True, text=True
).stdout.split()


def line_count(ref: str):
    cand = [p for p in TRACKED if p == ref or p.endswith("/" + ref)]
    if not cand:
        return None
    path = os.path.join(REPO, cand[0])
    with open(path, "rb") as handle:
        raw = handle.read()
    return raw.replace(bytes([13, 10]), b"\n").count(b"\n") + 1


def main() -> int:
    scope = sys.argv[1:] or [None]
    args = ["git", "diff", "origin/main..HEAD"]
    if scope[0]:
        args += ["--"] + scope
    diff = subprocess.run(args, cwd=REPO, capture_output=True).stdout.decode("utf-8", "replace")
    cites = set()
    for line in diff.split("\n"):
        if not line.startswith("+") or line.startswith("+++"):
            continue
        for m in PATTERN.finditer(line):
            cites.add((m.group(1), int(m.group(2)), m.group(3) and int(m.group(3))))
    bad = 0
    for ref, start, end in sorted(cites):
        n = line_count(ref)
        if n is None:
            print(f"NOPATH {ref} {start}-{end}")
            bad += 1
            continue
        fits = start <= n and (end is None or end <= n)
        print(f"{'OK ' if fits else 'BAD '} {ref} {start}-{end} target_lines={n}")
        bad += 0 if fits else 1
    print(f"cite check: {len(cites)} references, {bad} unusable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
