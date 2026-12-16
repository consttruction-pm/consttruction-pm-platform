"""Splice the repaired §2.1 history block back onto the main-table file.

Content control: after dropping the four rows this PR adds, every salvaged row
must equal the corresponding original row once escapes are normalised (the L168
seam is the one structural change: it yields two rows from one).
"""
import io
import re

BS = chr(92)
PIPE = chr(124)
CELL = re.compile("(?<!" + BS + BS + ")" + BS + PIPE)
P = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
S = io.open(
    __import__("os").environ["LOCALAPPDATA"] + r"\cubi-gates\salvage-block.md",
    encoding="utf-8", newline="").read().rstrip(chr(10)).split(chr(10))


def cells(line):
    return [c.strip() for c in CELL.split(line.strip().strip(PIPE))]


def unesc(s):
    return s.replace(BS + PIPE, PIPE)


lines = io.open(P, encoding="utf-8", newline="").read().split(chr(10))
j = next(i for i, l in enumerate(lines) if l.startswith("| Date | ID |"))
start = j + 2
end = start
while end < len(lines) and lines[end].startswith(PIPE):
    end += 1
orig = lines[start:end]
print("orig_history_rows=%d salvage_rows=%d" % (len(orig), len(S)))
assert len(S) == len(orig) + 4 + 1, "row count mismatch"
for r in S[:4]:
    assert len(cells(r)) == 4, "new row not 4 cells: %r" % r[:60]
new_tail, old_tail = S[4:], list(orig)
def flat(s):
    """Everything except table syntax: pipes (escaped or not) and whitespace."""
    s = unesc(s).replace(PIPE, "")
    return re.sub(r"\s+", "", s)


# content control: the salvage tail, flattened, must be exactly the original
# history block flattened again (so only pipes and whitespace moved)
a = "".join(flat(r) for r in new_tail)
b = "".join(flat(r) for r in old_tail)
# negative control: the comparator must see a genuine text change
probe = list(new_tail)
probe[10] = probe[10] + "X"
if "".join(flat(r) for r in probe) == a:
    raise SystemExit("ABORT: content comparator is blind")
print("negative_control=comparator_sees_a_change")
print("flatten_equal=%s len_new=%d len_old=%d" % (a == b, len(a), len(b)))
if a != b:
    k = next((x for x in range(min(len(a), len(b))) if a[x] != b[x]), min(len(a), len(b)))
    print("first_diff_at=%d\n new %r\n old %r" % (k, a[k - 60:k + 60], b[k - 60:k + 60]))
    raise SystemExit("ABORT: history content changed beyond table syntax")
row_checks = [len(cells(r)) for r in S]
if set(row_checks) != {4}:
    raise SystemExit("ABORT: some history row is not 4 cells: %s" % sorted(set(row_checks)))
print("all %d salvaged rows parse to 4 cells" % len(S))
lines[start:end] = S
io.open(P, "w", encoding="utf-8", newline="").write(chr(10).join(lines))
print("spliced; file lines=%d" % len(lines))
