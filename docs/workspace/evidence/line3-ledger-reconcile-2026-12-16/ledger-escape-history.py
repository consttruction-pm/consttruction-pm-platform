"""Escape literal pipes inside §2.1 history rows of the acceptance matrix.

Rules, in order, applied only to rows that do not already parse to 4 cells:
  R1  a '|' inside an inline code span is a literal
  R2  a '|' lacking a space on at least one side is a literal
  R3  a row carrying two rows on one line (a '. || date' seam) is split
  R4  if exactly one stray interior separator remains, escape the last interior
      pipe (the only position that cannot be a real cell boundary, since the
      trailing terminator is the final character)

Every repaired line must be content-preserving: unescaping all '\\|' returns the
original with the same unescaping applied. Anything else aborts before writing.
"""
import io
import re
import sys

BS = chr(92)
PIPE = chr(124)
CELL = re.compile("(?<!" + BS + BS + ")" + BS + PIPE)
NAME = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"


def code_spans(line):
    inside, i, open_run, span_start = set(), 0, 0, 0
    while i < len(line):
        if line[i] == "`":
            j = i
            while j < len(line) and line[j] == "`":
                j += 1
            run = j - i
            if not open_run:
                open_run, span_start = run, i
            elif run == open_run:
                inside.update(range(span_start + open_run, i))
                open_run = 0
            i = j
        else:
            i += 1
    return inside


def cells(line):
    return [c.strip() for c in CELL.split(line.strip().strip(PIPE))]


def unesc(s):
    return s.replace(BS + PIPE, PIPE)


def literals(line, force_last_interior=False):
    spans = code_spans(line)
    hits = []
    for m in CELL.finditer(line):
        i = m.start()
        before = line[i - 1] if i else ""
        after = line[i + 1] if i + 1 < len(line) else ""
        if i in spans or (before not in (" ", "")) or (after not in (" ", "")):
            hits.append(i)
    if force_last_interior:
        interior = [m.start() for m in CELL.finditer(line)
                    if m.start() not in hits and m.start() != len(line) - 1]
        if interior:
            hits.append(interior[-1])
    return sorted(set(hits))


def escape(line, offs):
    offs = set(offs)
    return "".join((BS + c) if idx in offs else c for idx, c in enumerate(line))


path = sys.argv[1]
lines = io.open(path, encoding="utf-8", newline="").read().split(chr(10))
start = next(i for i, l in enumerate(lines) if l.startswith("| Date | ID |")) + 2
end = start
while end < len(lines) and lines[end].startswith(PIPE):
    end += 1
print("history_block lines %d-%d rows=%d" % (start + 1, end, end - start))

SEAM = " " + PIPE + PIPE + " "
DATE = re.compile("^[0-9]{4}-[0-9]{2}-[0-9]{2}")
fixed, unresolved, splits = [], [], []
out = lines[:start]
for i in range(start, end):
    line = lines[i]
    if len(cells(line)) == 4:
        out.append(line)
        continue
    work = [line]
    if SEAM in line and DATE.match(line.split(SEAM, 1)[1]):
        a, b = line.split(" " + PIPE + PIPE + " ", 1)
        work = [a + " " + PIPE, PIPE + " " + b.lstrip(PIPE + " ")]
        splits.append((i + 1, [len(cells(x)) for x in work]))
    final = []
    for w in work:
        cand, offs = w, []
        for force in (False, True):
            offs = literals(w, force_last_interior=force)
            trial = escape(w, offs)
            if unesc(trial) != unesc(w):
                raise SystemExit("ABORT line %d: not content-preserving" % (i + 1))
            if len(cells(trial)) == 4:
                cand = trial
                break
        final.append((cand, len(offs)))
    if all(len(cells(f[0])) == 4 for f in final):
        for f in final:
            fixed.append(i + 1)
            print("FIXED line=%d escapes=%d" % (i + 1, f[1]))
        out.extend(f[0] for f in final)
    else:
        unresolved.append((i + 1, len(cells(line)), [len(cells(f[0])) for f in final]))
        out.append(line)

print("fixed=%d unresolved=%d split_rows=%s" % (len(fixed), len(unresolved), splits))
for n, c, after in unresolved:
    print("  UNRESOLVED line=%d cells_before=%d cells_after=%s" % (n, c, after))
out.extend(lines[end:])
tail_line = next(l for l in reversed(lines) if l.strip())
if any(k not in "\n".join(out) for k in (lines[0], lines[start - 2], tail_line)):
    raise SystemExit("ABORT: rebuilt file lost its header, table start or tail")
if "--write" in sys.argv:
    if unresolved:
        raise SystemExit("ABORT: unresolved rows, nothing written")
    io.open(path, "w", encoding="utf-8", newline="").write(chr(10).join(out))
    print("written lines=%d (block was %d, now %d)" % (len(out), end - start, end - start + len(splits)))
