"""Count the parity ledger's verdict buckets on two heads, for the row's before/after sentence.

Reads ``docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`` straight out of the two commits, so
nothing in the working tree is touched while a leg is running. A bucket is the verdict column of every scored
row; the header and blank lines are not rows. The instrument prints the file it read, its byte length and its
sha256 so a rebase that moved the ledger is visible rather than silently accepted.
"""

from __future__ import annotations

import collections
import hashlib
import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
LEDGER = "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv"


def blob(rev: str) -> bytes:
    return subprocess.run(["git", "show", f"{rev}:{LEDGER}"], cwd=REPO, capture_output=True).stdout


def buckets(raw: bytes) -> tuple[collections.Counter, int, int]:
    text = raw.decode("utf-8", "replace").replace("\r\n", "\n")
    lines = [l for l in text.split("\n") if l.strip()]
    header = lines[0].split("\t")
    col = next((i for i, name in enumerate(header) if name.strip().lower() == "verdict"), None)
    counts: collections.Counter = collections.Counter()
    for line in lines[1:]:
        cells = line.split("\t")
        if col is None or len(cells) <= col:
            continue
        counts[cells[col].strip()] += 1
    return counts, len(lines) - 1, (col if col is not None else -1)


def main() -> int:
    heads = sys.argv[1:] or ["HEAD", "origin/main"]
    for rev in heads:
        raw = blob(rev)
        counts, rows, col = buckets(raw)
        print(
            f"{rev} bytes={len(raw)} sha={hashlib.sha256(raw).hexdigest()[:16]} "
            f"rows={rows} verdict_col={col} :: "
            + " ".join(f"{k}={v}" for k, v in sorted(counts.items())),
            flush=True,
        )
    if len(heads) == 2:
        a = buckets(blob(heads[0]))[0]
        b = buckets(blob(heads[1]))[0]
        moved = {k: (b.get(k, 0), a.get(k, 0)) for k in set(a) | set(b) if a.get(k, 0) != b.get(k, 0)}
        print("bucket delta (base -> head):", moved, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
