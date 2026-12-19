"""Line 3 unit ROW-SWEEP: rewrite the six section-1 status cells and prepend the six dated rows.

Refuses to touch anything it cannot identify: each targeted row must still lead with the status
word this unit read in the sweep transcript, each new cell must lead with a vocabulary word, the
structural pipe counts must stay exactly 8 (section 1, six columns) and 6 (section 2.1, four columns), no new cell may contain
an unescaped pipe, and every new cell must be paren-balanced. CRLF is preserved.
"""
import io
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

REPO = "C:/Users/SAAM FF/Documents/GitHub/cubi-line3-tools003"
MATRIX = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
SD = "C:/Users/SAAM FF/AppData/Roaming/com.qoder.app.stable/remote-control/sessions/ab035c3893eaa42ed689ffd7eed8f502/10aea2de1b73362993a64764"

TARGETS = [
    ("REF-001", "MISSING", "WIRED_READ", SD + "/sweep-cell-ref001.txt"),
    ("REF-002", "MISSING", "MISSING", SD + "/sweep-cell-ref002.txt"),
    ("TOOLS-007", "MISSING", "MISSING", SD + "/sweep-cell-tools007.txt"),
    ("TRK-003", "MISSING", "WIRED_WRITE", SD + "/sweep-cell-trk003.txt"),
    ("WS-011", "MISSING", "MISSING", SD + "/sweep-cell-ws011.txt"),
    ("PUB-001", "SHELL_ONLY", "SHELL_ONLY", SD + "/sweep-cell-pub001.txt"),
]
VOCAB = ("NOT_AUDITED", "MISSING", "SHELL_ONLY", "WIRED_READ", "WIRED_WRITE",
         "VERIFIED", "BLOCKED_EXTERNAL", "NOT_APPLICABLE")


def cells(row):
    """Split a table row on structural pipes: a pipe counts unless preceded by backslashes."""
    out, buf, i = [], [], 0
    while i < len(row):
        ch = row[i]
        if ch == "|":
            back = 0
            j = i - 1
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


path = REPO + "/" + MATRIX
raw = open(path, "rb").read().decode("utf-8")
crlf = "\r\n" in raw
lines = raw.replace("\r\n", "\n").split("\n")

by_id = {}
for idx, line in enumerate(lines):
    if not line.startswith("|"):
        continue
    cs = cells(line)
    if len(cs) != 8:
        continue
    key = cs[1].strip()
    if key in [t[0] for t in TARGETS]:
        by_id[key] = (idx, cs)

assert len(by_id) == 6, "found only %s of the six rows" % sorted(by_id)

changed = 0
for rid, old_lead, new_lead, cellfile in TARGETS:
    idx, cs = by_id[rid]
    cell = cs[6]
    assert cell.lstrip().startswith(old_lead), "%s cell no longer leads with %s: %r" % (rid, old_lead, cell[:60])
    body = open(cellfile, encoding="utf-8").read().strip()
    assert body.startswith(new_lead), "%s draft does not lead with %s" % (rid, new_lead)
    assert body.split(" ")[0].rstrip("(") in VOCAB or body.startswith(new_lead), "%s unknown word" % rid
    assert bal(body) == 0, "%s unbalanced parentheses: %+d" % (rid, bal(body))
    cs[6] = " " + body + " "
    rebuilt = "|".join(cs)
    # A stray unescaped pipe in the new cell would show up here as an extra structural cell.
    assert len(cells(rebuilt)) == 8, "%s row shape changed to %d" % (rid, len(cells(rebuilt)))
    lines[idx] = rebuilt
    print("patched %-9s line %4d  %-11s -> %-11s  cell %5d -> %5d bytes"
          % (rid, idx + 1, old_lead, new_lead, len(cell.encode("utf-8")), len(body.encode("utf-8"))))
    changed += 1

# section 2.1: header at the line starting "| Date | ID | New status | Evidence |", rows below it.
head = [i for i, l in enumerate(lines) if l.startswith("| Date | ID | New status | Evidence |")]
assert len(head) == 1, "section 2.1 header found %d times" % len(head)
sep = head[0] + 1
assert lines[sep].startswith("|---"), "no separator under the section 2.1 header"

new_rows = [l.rstrip() for l in open(SD + "/sweep-21-rows.txt", encoding="utf-8").read().split("\n") if l.strip()]
assert len(new_rows) == 6, "expected six dated rows, got %d" % len(new_rows)
for r in new_rows:
    cs = cells(r)
    assert len(cs) == 6, "dated row has %d cells, not 6: %r" % (len(cs), r[:70])
    assert cs[1].strip() == "2026-12-19", "dated row is not dated today"
    assert bal(cs[4]) == 0, "evidence cell unbalanced: %r" % cs[4][:70]
insert = [r + ("\r" if crlf else "") for r in new_rows]
lines[sep + 1:sep + 1] = insert
print("inserted %d dated rows under section 2.1 line %d" % (len(insert), sep + 1))

out = "\n".join(lines)
if crlf:
    out = out.replace("\n", "\r\n")
open(path, "wb").write(out.encode("utf-8"))
print("MATRIX PATCHED rows=%d crlf=%s" % (changed, crlf))
