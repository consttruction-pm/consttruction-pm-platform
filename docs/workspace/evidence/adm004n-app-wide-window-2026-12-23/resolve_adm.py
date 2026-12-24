"""ADM-004n: resolve the matrix row conflicts a rebase onto a moving main produces.

The hunk shape is always the same two: main lands a booking into the ADM-005 row (HS-010, #2760) while this branch
lands its ADM-004n clause into the ADM-004 row, and git reports the pair as one conflicting block. Neither side may
be dropped: main's ADM-005 row carries the witness number this line must not overwrite, and my ADM-004 row carries
the clause that says the organization's row joined the witnessed set. So the rule is per row key, not per side -
take the incoming row for the keys this unit owns, the upstream row for every other key, and keep any row that
appears on only one side. The register TSV has the milder shape of the same problem: both sides only append rows at
end of file, so upstream's rows are kept in order and this unit's row follows them, which is also the order the
census test reads.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
MINE = ("| ADM-004 ", "| 2026-12-23 | ADM-004n (", "adm004n-application-wide-prefs-v26\t")


def key(line: str) -> str:
    for m in MINE:
        if line.startswith(m):
            return m
    cells = line.split(" | ")
    return cells[0][:40] if line.startswith("|") else line[:40]


def resolve(path: Path) -> int:
    raw = path.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.replace("\r\n", "\n").split("\n")
    out, i, hunks = [], 0, 0
    while i < len(lines):
        if lines[i].startswith("<<<<<<<"):
            j = next(k for k in range(i, len(lines)) if lines[k].startswith("======="))
            k = next(m for m in range(j, len(lines)) if lines[m].startswith(">>>>>>>"))
            head, inc = lines[i + 1:j], lines[j + 1:k]
            by_inc = {key(l): l for l in inc}
            chosen, used = [], set()
            for l in head:
                kk = key(l)
                chosen.append(by_inc[kk] if kk in MINE and kk in by_inc else l)
                used.add(kk)
            # either the hunk held a row this unit owns on both sides, in which case one of them was swapped, or
            # the upstream side passes through untouched and only rows that exist on one side were appended
            swapped = any(key(l) in MINE and key(l) in by_inc for l in head)
            chosen += [l for l in inc if key(l) not in used]
            assert swapped or chosen[:len(head)] == head, "hunk neither swapped an owned row nor kept upstream intact"
            out.extend(chosen)
            i, hunks = k + 1, hunks + 1
            continue
        out.append(lines[i])
        i += 1
    path.write_bytes(nl.join(out).encode("utf-8"))
    print(f"{path.name}: {hunks} hunk(s) resolved, {len(lines)} -> {len(out)} lines")
    return hunks


if __name__ == "__main__":
    total = sum(resolve(Path(p)) for p in sys.argv[1:])
    raise SystemExit(0 if total else 1)
