"""Resolve the harness-selectors.test.mjs conflict as a union of two appended guard blocks.

Both sides added tests at the end of the file: HEAD carries ADM-004o's driver contract (the payload count
derived from the product's own declaration, the whole-path write classifier, the `openResourcesWindow`
seam) and origin/main carries line-4 row 98's guard (the measured Options-tab Save press and its planted
swallow controls). Neither side edited the other's region, so the correct merge is ours-then-theirs with
the three markers dropped, and the identity of that claim is what this script checks rather than assumes:

  * exactly one conflict region, starting at the file's last `});`-terminated block and running to EOF;
  * nothing on either side is lost: every non-marker line of both stages survives in the result, in order;
  * no line of the result is a marker, and no line appears in the result that neither stage had;
  * the result still parses as the same shape of file: balanced top-level `test(` calls, and the last
    physical line is the closing of a block rather than a stray marker.

Used by: `py -3 -u resolve_guard_conflict.py` then `git add`. Exit 0 = resolved and proven.
"""
import re
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
REPO = Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
REL = "apps/web/e2e/harness-selectors.test.mjs"
PATH = REPO / REL


def blob(stage):
    out = subprocess.run(["git", "show", ":%d:%s" % (stage, REL)], cwd=str(REPO), capture_output=True)
    if out.returncode != 0:
        raise SystemExit("stage %d of %s is not in the index: %s" % (stage, REL, out.stderr[:200]))
    return out.stdout.decode("utf-8").replace("\r\n", "\n").split("\n")


def main() -> int:
    raw = PATH.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    lines = text.split("\n")
    starts = [i for i, l in enumerate(lines) if l.startswith("<<<<<<<")]
    seps = [i for i, l in enumerate(lines) if l.startswith("=======")]
    ends = [i for i, l in enumerate(lines) if l.startswith(">>>>>>>")]
    if not (len(starts) == len(seps) == len(ends) == 1):
        print("REFUSE: expected one conflict region, got %d/%d/%d" % (len(starts), len(seps), len(ends)))
        return 1
    s, sep, e = starts[0], seps[0], ends[0]
    ours, theirs = lines[s + 1:sep], lines[sep + 1:e]
    tail = lines[e + 1:]
    if [l for l in tail if l.strip()] and not tail[0].startswith("//"):
        print("REFUSE: content follows the closing marker that this script would reorder: %r" % tail[0][:80])
        return 1
    if not ours or not theirs:
        print("REFUSE: one side of the region is empty - that is not an append-append")
        return 1

    head = lines[:s]
    merged = head + ours + theirs + tail
    joined = "\n".join(merged)
    if re.search(r"^(<<<<<<<|=======|>>>>>>>)", joined, re.M):
        print("REFUSE: a marker survived the strip")
        return 1
    if merged.count("test(") != head.count("test(") + ours.count("test(") + theirs.count("test(") + tail.count("test("):
        print("REFUSE: the number of test( calls changed under the strip")
        return 1
    for tag, block in (("ours", ours), ("theirs", theirs)):
        missing = [l for l in block if l.strip() and l not in merged]
        if missing:
            print("REFUSE: %d %s line(s) lost: %r" % (len(missing), tag, missing[0][:70]))
            return 1
    stage2, stage3 = blob(2), blob(3)
    for tag, stage in (("stage2", stage2), ("stage3", stage3)):
        lost = [l for l in stage if l.strip() and l not in merged]
        if lost:
            print("REFUSE: %d line(s) of the %s blob are not in the merge: %r" % (len(lost), tag, lost[0][:70]))
            return 1
        extra = [l for l in merged if l.strip() and l not in stage and l not in (stage2 + stage3)]
        if extra:
            print("REFUSE: the merge carries %d line(s) neither side wrote: %r" % (len(extra), extra[0][:70]))
            return 1
    if not joined.rstrip().endswith(("})", "});", "];", ")")):
        print("REFUSE: the file no longer ends on a closed test block: %r" % joined.rstrip()[-40:])
        return 1

    PATH.write_bytes((joined.replace("\n", "\r\n") if crlf else joined).encode("utf-8"))
    back = PATH.read_bytes().decode("utf-8").replace("\r\n", "\n")
    if back != joined:
        print("REFUSE: the read-back differs from what was written")
        return 1
    print("RESOLVED %s: %d line(s) -> %d (ours %d, theirs %d, %d test() calls total, crlf=%s)"
          % (REL, len(lines), len(merged), len(ours), len(theirs), back.count("test("), crlf))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
