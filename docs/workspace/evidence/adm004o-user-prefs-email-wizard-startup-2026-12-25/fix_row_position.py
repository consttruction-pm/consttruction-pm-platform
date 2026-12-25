"""Move ADM-004o's change-log row below the table's separator row.

apply_docs.py inserted the row directly under the `| Date | ID | ... |` header; this table's
dialect (and every markdown reader in the tree) puts the separator before the data rows, so the
row landed where a header cell would be parsed. The fix is a line move, not a rewrite, and running
it twice is a no-op: the second pass reads the corrected shape and says so.
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"D:\CUBI\Documents\GitHub\cubi-line1-pub001\docs\workspace\architecture\v26-window-traceability-and-acceptance-matrix.md"
HEAD = "| Date | ID | New status | Evidence |"

raw = open(PATH, "rb").read().decode("utf-8")
crlf = "\r\n" in raw
lines = raw.replace("\r\n", "\n").split("\n")

mine = [i for i, l in enumerate(lines) if l.startswith("| 2026-12-25 | ADM-004o ")]
assert len(mine) == 1, "expected exactly one ADM-004o row, found %d" % len(mine)
at = mine[0]
if lines[at - 1].startswith("|---"):
    print("already below the separator (line %d)" % (at + 1))
    raise SystemExit(0)
assert lines[at - 1].startswith(HEAD), "the row is neither under the header nor under a separator: %r" % lines[at - 1][:60]
sep = at + 1
assert lines[sep].startswith("|---"), "no separator row under the header, so the table shape is not what this reads"
assert lines[sep + 1].startswith("| 2026-12-23 | ADM-004n "), "the previous newest row is not where this move puts it back"

row = lines.pop(at)
lines.insert(sep, row)
body = "\n".join(lines)
open(PATH, "wb").write((body.replace("\n", "\r\n") if crlf else body).encode("utf-8"))

check = open(PATH, "rb").read().decode("utf-8").replace("\r\n", "\n").split("\n")
assert check[sep - 2].startswith(HEAD), "the header moved: %r" % check[sep - 2][:60]
assert check[sep - 1].startswith("|---"), "the separator moved: %r" % check[sep - 1][:60]
assert check[sep].startswith("| 2026-12-25 | ADM-004o "), "the row did not land under the separator"
assert check[sep + 1].startswith("| 2026-12-23 | ADM-004n "), "the previous newest row moved: %r" % check[sep + 1][:60]
print("MOVED ADM-004o row to line %d (header, separator, ADM-004o, ADM-004n)" % (sep + 1))
