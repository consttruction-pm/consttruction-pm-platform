"""Resolve the eighth merge's single matrix conflict by row identity, not by line counting.

The conflict is in the section 2.1 date-led table: our side carries main's PUB-001c and PUB-001b rows exactly as they
stood at the merge base (81935d64d), because this branch never edited them, and main's tip carries newer versions of
both rows that another line wrote after we merged. A line-wise union would resurrect the superseded text - the trap a
previous landing recorded as "superset means additive" - so the shared rows go to main byte-for-byte and only this
unit's own ADM-004p row is added back, in the position the branch had it.

Every claim here is measured against git blobs before and after the write: ours == base for both shared keys, theirs
== tip for both, the ADM-004p row exists on exactly one side, and the resolved file carries each keyed row once.
Exit 0 = resolved and proven; 1 = a premise failed and nothing was written.
"""
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
MD = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
KEYS = ("| 2026-12-26 | PUB-001c", "| 2026-12-26 | PUB-001b", "| 2026-12-26 | ADM-004p")
BASE, TIP = "81935d64de26c35c9ff64867245faf5045a6b71a", "origin/main"


def git(*a):
    p = subprocess.run(["git", *a], cwd=str(REPO), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (p.stdout or "").replace("\r\n", "\n")


def keyed(lines):
    out = {}
    for l in lines:
        for k in KEYS:
            if l.startswith(k):
                assert k not in out, "two rows share the key %s" % k
                out[k] = l
    return out


path = REPO / MD
raw = path.read_bytes().decode("utf-8")
assert "\r\n" in raw, "the matrix is not a CRLF file, so the newline guard would write the wrong bytes"
body = raw.replace("\r\n", "\n")
lines = body.split("\n")
starts = [i for i, l in enumerate(lines) if l.startswith("<<<<<<<")]
assert len(starts) == 1, ("this resolver knows one conflict block, the merge made %d" % len(starts))
c = starts[0]
sep = next(i for i in range(c, len(lines)) if lines[i].startswith("======="))
end = next(i for i in range(c, len(lines)) if lines[i].startswith(">>>>>>>"))
ours, theirs = keyed(lines[c + 1:sep]), keyed(lines[sep + 1:end])
assert set(ours) == set(KEYS), sorted(ours)
assert set(theirs) == set(KEYS[:2]), sorted(theirs)

base_rows, tip_rows = keyed(git("show", "%s:%s" % (BASE, MD)).split("\n")), keyed(git("show", "%s:%s" % (TIP, MD)).split("\n"))
for k in KEYS[:2]:
    assert ours[k] == base_rows[k], "our %s row is not the merge base's bytes, so this branch edited it after all" % k
    assert theirs[k] == tip_rows[k], "main's %s row is not at its tip bytes" % k
print("measured: both shared rows are ours==base@%s and theirs==tip, lengths %d->%d and %d->%d"
      % (BASE[:9], len(ours[KEYS[0]]), len(theirs[KEYS[0]]), len(ours[KEYS[1]]), len(theirs[KEYS[1]])))
print("measured: only this unit's own row is branch-only: %d chars, cited by no version of main"
      % len(ours[KEYS[2]]))

resolved = [theirs[KEYS[0]], theirs[KEYS[1]], ours[KEYS[2]]]
out = lines[:c] + resolved + lines[end + 1:]
text = "\n".join(out)
assert not any(m in text for m in ("<<<<<<<", "=======", ">>>>>>>")), "a marker survived"
after = keyed(text.split("\n"))
for k in KEYS[:2]:
    assert after[k] == tip_rows[k], "%s is not main's bytes after the write" % k
assert after[KEYS[2]] == ours[KEYS[2]], "this unit's row changed in the resolution"
assert sum(1 for l in text.split("\n") if l.startswith("| 2026-")) == \
    sum(1 for l in git("show", "%s:%s" % (TIP, MD)).split("\n") if l.startswith("| 2026-")) + 1, "row census"
path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
print("resolved: %d rows replaced by 3, section 2.1 date-led rows now %d (main's tip %d + this unit's 1)"
      % ((sep - c - 1) + (end - sep - 1), sum(1 for l in text.split("\n") if l.startswith("| 2026-")),
         sum(1 for l in git("show", "%s:%s" % (TIP, MD)).split("\n") if l.startswith("| 2026-"))))
sys.exit(0)
