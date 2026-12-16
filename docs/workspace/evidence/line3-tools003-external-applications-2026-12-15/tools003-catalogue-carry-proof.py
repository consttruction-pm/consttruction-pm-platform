#!/usr/bin/env python3
"""TOOLS-003 root cause 2 carry proof: the regenerated shortcut catalogue moved line numbers only.

``scan-shortcut-catalogue.mjs --check`` compares the committed TSV against ``DESKTOP_SHORTCUTS`` and its
second column is each row's physical line number in the shell. Appending the Tools rows shifted those
numbers, so one client-suite test failed on the merged tree; commit ``948f6b96b`` reran the documented
generator instead of editing the TSV by hand.

The claim this proves is narrow: the regeneration changed *no* semantic content. Dropping the line
column makes the old and new files equal; keeping it shows every data line differing. The second number
is the control -- if the column-dropping comparator reports equality while the same comparison with the
column present also reports equality, the comparator is vacuous and the verdict is worthless.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(r"C:/Users/SAAM FF/Documents/GitHub/cubi-line3-tools003")
TSV = "docs/workspace/evidence/v26-keyboard-parity-2026-12-01/cubi-shortcut-catalogue.tsv"
COMMIT = "948f6b96b"


def blob(rev: str) -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(REPO), "show", f"{rev}:{TSV}"],
        capture_output=True,
        check=True,
    )
    return out.stdout.decode("utf-8").splitlines()


def drop_line_column(lines: list[str]) -> list[str]:
    kept = []
    for line in lines:
        parts = line.split("\t")
        if len(parts) < 2 or not parts[1].isdigit():
            kept.append(line)
            continue
        kept.append("\t".join(parts[:1] + parts[2:]))
    return kept


def main() -> int:
    before = blob(f"{COMMIT}^")
    after = blob(COMMIT)
    same_order = len(before) == len(after)
    raw_diff = sum(1 for a, b in zip(before, after) if a != b)
    stripped_diff = sum(1 for a, b in zip(drop_line_column(before), drop_line_column(after)) if a != b)
    header_row = before[0].split("\t") if before else []
    print(f"CATALOGUE_PROOF commit={COMMIT} lines_before={len(before)} lines_after={len(after)} same_line_count={same_order}")
    print(f"header_columns={header_row}")
    print(f"lines_differing_with_line_column={raw_diff}")
    print(f"lines_differing_without_line_column={stripped_diff}")
    # Control: the comparator must see the raw difference it claims the column explains.
    if raw_diff == 0:
        print("CONTROL_FAILED no raw difference to attribute; the check proves nothing")
        return 1
    if not same_order or stripped_diff != 0:
        print("PROOF_FAILED content moved beyond the line-number column")
        return 1
    print("PROOF_OK content identical once the physical-line column is dropped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
