"""Replay the successful main-table matrix edits lost to the truncated write.

Anchors and replacements come verbatim from the transcript capture
(matrix-edits.json), so the replay reproduces the exact previous text.
Index list below are the successful Edit calls on this clone's main table.
"""
import io
import json
import re
import sys

BS = chr(92)
PIPE = chr(124)
EDITS = json.load(io.open(sys.argv[1], encoding="utf-8"))
P = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
text = io.open(P, encoding="utf-8", newline="").read()

for idx in (37, 38, 39, 40, 41, 34):
    e = EDITS[idx]
    old, new = e["old_string"], e["new_string"]
    n = text.count(old)
    if n != 1:
        raise SystemExit("ABORT edit #%d: anchor occurs %d times" % (idx, n))
    if old in new:
        pass
    text = text.replace(old, new, 1)
    print("replayed #%d oldlen=%d newlen=%d" % (idx, len(old), len(new)))

# RES-007 verb list: escape the pipes (the established convention of this file)
CLS = "[" + BS + BS + PIPE + "]+"
pat = re.compile("POST" + CLS + "PUT" + CLS + "PATCH" + CLS + "DELETE")
hits = pat.findall(text)
if len(hits) != 1:
    raise SystemExit("ABORT RES-007: verb list found %d times" % len(hits))
target = "POST" + BS + PIPE + "PUT" + BS + PIPE + "PATCH" + BS + PIPE + "DELETE"
text = pat.sub(lambda m: target, text, count=1)
print("res007 escaped ->", target)
io.open(P, "w", encoding="utf-8", newline="").write(text)
print("written")
