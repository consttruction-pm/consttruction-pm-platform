"""ADM-004n: resolve the matrix hunk where two lines both booked a row at the top of section 2.1.

`resolve_adm.py` handles the register TSV, where both sides merely append. The matrix hunk is harder: main lands its
own date-led rows and restamps an older line's row in the same place, while this branch's side carries those same
rows as they read when the branch was cut. Every row in the hunk opens with the same date, so a resolver keyed on the
first cell cannot tell them apart and either drops main's restamp or buries this unit's row under rows that were
already there when it was booked.

The rule is per row, keyed on the row's ID column, and it is the rule the booking has to follow to stay true:

- a row this unit owns is taken from this branch, because the prose that row carries is what the unit restamps;
- every other row is taken from main, including the restamped ones - this branch has no claim on another line's cell,
  and keeping the stale copy would quietly undo a booking that landed while the unit was in review;
- the unit's own row is placed topmost under the delimiter, which is what its evidence cell then claims, and is the
  same placement the landing lines give themselves;
- and it replaces whatever copy of itself the upstream side carries. A restamp commit conflicts with the row it is
  restamping, so a resolver that only prepends leaves two rows under one ID: the instrument that writes the row
  locates it by that prefix and would fail on the second one, and until it did the older copy would keep booking
  figures this unit has re-measured.

The script prints the rows it took from main over this branch's copy, because a silently dropped variant is exactly
the defect this file has produced twice. Afterwards it checks the file's own invariants: no markers left, no lone-LF
line, this unit's row first among the date-led rows of section 2.1, and every row key main printed still present.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
MINE = "| 2026-12-23 | ADM-004n ("


def row_id(line: str) -> str:
    """The row's identity: the ID column, not the whole cell, which restamps rewrite."""
    cells = line.split(" | ")
    assert line.startswith("| ") and len(cells) > 1, line[:40]
    return re.sub(r"\s+", " ", cells[1])[:30]


def resolve(path: Path) -> int:
    raw = path.read_bytes().decode("utf-8")
    assert "\r\n" in raw, "the matrix is booked CRLF; a lone-LF copy would mean the checkout drifted"
    lines = raw.replace("\r\n", "\n").split("\n")
    starts = [i for i, l in enumerate(lines) if l.startswith("<<<<<<<")]
    assert len(starts) == 1, [l[:20] for l in lines if l.startswith("<<<<<<<")]
    a = starts[0]
    m = next(k for k in range(a, len(lines)) if lines[k].startswith("======="))
    z = next(k for k in range(m, len(lines)) if lines[k].startswith(">>>>>>>"))
    head, inc = lines[a + 1:m], lines[m + 1:z]
    assert all(l.strip() and l.startswith("| ") for l in head + inc), "the hunk holds a non-row line"
    mine = [l for l in inc if l.startswith(MINE)]
    assert len(mine) == 1, len(mine)
    ids_head = [row_id(l) for l in head]
    other = [i for i in ids_head if i != row_id(mine[0])]
    assert len(other) == len(set(other)), f"section 2.1 opened with a duplicated row: {ids_head}"
    dupes = len(ids_head) - len(other)
    dropped, moved = [], []
    for l in inc:
        if l.startswith(MINE):
            continue
        match = [h for h in head if row_id(h) == row_id(l)]
        if not match:
            dropped.append(row_id(l))
        elif match[0] != l:
            moved.append(row_id(l))
    # the unit's row replaces the copy of itself that is already upstream instead of joining it: two rows under one ID
    # make the restamp instrument ambiguous, and the older copy states figures this unit has since re-measured
    out = mine + [h for h in head if row_id(h) != row_id(mine[0])]
    kept = [f"{row_id(l)} {len(l)}" for l in out]
    body = lines[:a] + out + lines[z + 1:]
    path.write_bytes("\n".join(body).replace("\n", "\r\n").encode("utf-8"))
    text = path.read_text(encoding="utf-8", newline="").replace("\r\n", "\n")
    new = text.split("\n")
    start = next(i for i, l in enumerate(new) if l.startswith("### 2.1 "))
    stop = next(i for i, l in enumerate(new) if i > start and l.startswith("### 2.2 "))
    rows = [l for l in new[start:stop] if re.match(r"^\| 2026-\d\d-\d\d ", l)]
    assert rows[0].startswith(MINE), rows[0][:60]
    assert sum(l.startswith(MINE) for l in rows) == 1, f"the section holds {sum(l.startswith(MINE) for l in rows)} rows for this unit"
    assert not [l for l in new if l.startswith(("<<<<<<<", "=======", ">>>>>>>"))], "markers remain"
    assert all(any(row_id(h) == row_id(l) for l in rows) for h in head), "a main row left the section"
    raw2 = path.read_bytes().decode("utf-8", "replace")
    assert raw2.count("\n") == raw2.count("\r\n"), "a lone-LF line landed in the matrix"
    print(f"{path.name}: hunk of {len(head)} upstream + {len(inc)} branch lines -> {len(out)} rows")
    print(f"  older copies of this unit's row removed from the upstream side: {dupes}")
    print(f"  rows kept from main, restamped there: {', '.join(moved) or 'none'}")
    print(f"  rows only on the branch side, dropped: {', '.join(dropped) or 'none'}")
    print(f"  this unit's row topmost of {len(rows)} date-led rows in section 2.1: {kept[:3]}")
    return 1


if __name__ == "__main__":
    raise SystemExit(0 if resolve(REPO / REL if len(sys.argv) < 2 else Path(sys.argv[1])) else 1)
