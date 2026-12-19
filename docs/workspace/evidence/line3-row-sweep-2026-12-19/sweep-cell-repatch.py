"""Line 3 unit ROW-SWEEP: re-apply a single section-1 cell after the cell text itself was repaired.

`sweep-matrix-patch.py` is a one-shot instrument: it refuses a row that no longer leads with the
pre-sweep status word and it inserts the six dated section-2.1 rows, so it cannot be re-run once the
matrix already carries the swept cells. This instrument does the narrower job the citation repair
needs - replace exactly one row's status cell with the corrected cell file - and it keeps the same
guards the first applier used:

  * the row must be found by id with exactly eight structural cells,
  * every cell other than the status cell must come back byte-identical,
  * the new body must lead with a vocabulary word, balance parentheses and carry no unescaped pipe,
  * line endings are preserved.

Usage: py -3 sweep-cell-repatch.py RID CELLFILE [--check]
  --check runs the same replace() on planted mutants and prints the controls instead of writing.
"""
import io
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

REPO = "C:/Users/SAAM FF/Documents/GitHub/cubi-line3-tools003"
MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
VOCAB = ("NOT_AUDITED", "MISSING", "SHELL_ONLY", "WIRED_READ", "WIRED_WRITE",
         "VERIFIED", "BLOCKED_EXTERNAL", "NOT_APPLICABLE")
args = [a for a in sys.argv[1:] if a != "--check"]
CHECK = "--check" in sys.argv


def cells(row):
    """Split on structural pipes only: a pipe counts unless preceded by an even number of backslashes."""
    out, buf, i = [], [], 0
    while i < len(row):
        ch = row[i]
        if ch == "|":
            back, j = 0, i - 1
            while j >= 0 and row[j] == "\\":
                back += 1
                j -= 1
            if back % 2 == 0:
                out.append("".join(buf))
                buf = []
                i += 1
                continue
        buf.append(ch)
        i += 1
    out.append("".join(buf))
    return out


def bal(text):
    return text.count("(") - text.count(")")


def replace(lines, rid, body):
    """Return the patched line index, or raise with the reason the row was refused."""
    hit = None
    for idx, line in enumerate(lines):
        if not line.startswith("|"):
            continue
        cs = cells(line)
        if len(cs) == 8 and cs[1].strip() == rid:
            if hit is not None:
                raise AssertionError("%s matches two rows" % rid)
            hit = (idx, cs)
    if hit is None:
        raise AssertionError("no 8-cell row with id %s" % rid)
    idx, cs = hit
    lead = body.split(" ")[0].rstrip("(")
    if lead not in VOCAB:
        raise AssertionError("%s body leads with %r, not a status word" % (rid, lead))
    if bal(body):
        raise AssertionError("%s body unbalanced parentheses: %+d" % (rid, bal(body)))
    old = cs[6]
    cs[6] = " " + body + " "
    rebuilt = "|".join(cs)
    after = cells(rebuilt)
    if len(after) != 8:
        raise AssertionError("%s row shape became %d cells - an unescaped pipe in the body" % (rid, len(after)))
    for i, (a, b) in enumerate(zip(cells(lines[idx]), after)):
        if i != 6 and a != b:
            raise AssertionError("%s cell %d changed, not just the status cell" % (rid, i))
    if after[6] == cells(lines[idx])[6]:
        raise AssertionError("%s body is identical to what the row already carries" % rid)
    lines[idx] = rebuilt
    return idx, len(old.encode("utf-8")), len(body.encode("utf-8"))


if CHECK:
    raw = open(REPO + "/" + MATRIX, "rb").read().decode("utf-8")
    base = raw.replace("\r\n", "\n").split("\n")
    good = None
    for line in base:
        cs = cells(line)
        if len(cs) == 8 and cs[1].strip() == "TRK-003":
            good = cs[6].strip()
            break
    mutants = [
        ("a body with an unescaped pipe", "WIRED_WRITE (x) | y"),
        ("a body with unbalanced parentheses", "WIRED_WRITE (x"),
        ("a body that is not a status word", "DONE (x)"),
        ("a duplicate of the cell already shipped", good),
    ]
    red = 0
    for label, body in mutants:
        try:
            replace(list(base), "TRK-003", body)
            print("RED control passed: %s was accepted" % label)
            red += 1
        except AssertionError as exc:
            print("ok  control refused: %-38s (%s)" % (label, exc))
    # Green control: the repair body really is accepted by the same replace(), so the four refusals above
    # cannot be an instrument that refuses everything.
    real = open(REPO + "/docs/workspace/evidence/line3-row-sweep-2026-12-19/sweep-cell-trk003.txt",
                encoding="utf-8").read().strip()
    trial = list(base)
    try:
        idx, b4, af = replace(trial, "TRK-003", real)
        same = [i for i in range(len(base)) if i != idx and trial[i] != base[i]]
        moved = cells(trial[idx])[6].strip() == real
        print("ok  control accepted: the repair body lands on line %d only, cell 6 -> %s, other lines moved: %s"
              % (idx + 1, moved, same or "none"))
        if same or not moved:
            red += 1
    except AssertionError as exc:
        print("RED control failed: the repair body was refused (%s)" % exc)
        red += 1
    print("REPATCH CONTROLS red=%d" % red)
    sys.exit(1 if red else 0)

rid, cellfile = args[0], args[1]
raw = open(REPO + "/" + MATRIX, "rb").read().decode("utf-8")
crlf = "\r\n" in raw
lines = raw.replace("\r\n", "\n").split("\n")
body = open(cellfile, encoding="utf-8").read().strip()
idx, before, after = replace(lines, rid, body)
out = "\n".join(lines)
if crlf:
    out = out.replace("\n", "\r\n")
open(REPO + "/" + MATRIX, "wb").write(out.encode("utf-8"))
print("repatched %s line %d cell %d -> %d bytes, crlf=%s" % (rid, idx + 1, before, after, crlf))
