"""Prove the tree that landed still contains the exact surface run 52250994738 booted.

Carried from `docs/workspace/evidence/adm004p-global-activity-codes-2026-12-26/prove_walked_surface.py` with the
two things it pins to itself replaced - the witnessed head and the unit's own path names - and its judging legs
left alone. ADM-004q did not write a second harness: it extended ADM-004p's `adm004p-global-activity-codes-v26.mjs`
from six scenarios to nine and re-walked it, so the read set below is the same set of paths that instrument boots
and imports, and the head it pins is the one that walk stamped.

`prove_landing.py` answers "is the landed tree the gated tree". This answers the narrower question a witness row
depends on: did anything inside the harness's read set move after the browser ran? The read set is what the walk
boots and imports - `src/construction_pm`, `apps/web/src`, the harness itself, the shared e2e modules it imports,
and the workflow that runs it. If any of those differ between the witnessed head (WITNESSED_HEAD below, the sha
the artifact stamps in both `gitHead` and `testedCodeSha`) and the compared rev, the certificate is void and the
walk has to be re-dispatched on the combined tree.

The booked claim this instrument exists to keep honest is in D-741 and in section 2.1's row for ADM-004q: main
landed 371ce8b8d (#2885), 38e754924 (#2886), ac69e2149 (#2888) and ef4d11c9b (#2889) after the first walk, and
`git diff --name-only 8a541ad60 8f1cd1fbd -- src apps/web` names nothing - run 52230245371 was proved to have
booted the same bundle as the merged tree, over the whole read set and not just those two paths. What that reading
could not cover is the branch's own later edit: 8ff510ead moved 15 comment lines across 8 paths inside this file's
read set, because main's #2888 published `### D-740` for HS-034 while this unit's booking was uncommitted and its
references had to shift to D-741. A comment line is still a byte the walk imports, so the 8a541ad60 certificate
stopped describing the tree that lands, the witness was re-dispatched on 8ff510ead as run 52250994738, and
WITNESSED_HEAD below is that head. The instrument did its job on both sides: it is what said the merge was free,
and it is what said the renumber was not. Main then landed once more, 843c636be (#2890), a 38-line landing
paragraph on D-740's own row; this file run against the merge that carries it (bd80a0905) reports one differing
path - that same register - and no read-set path, which is why the booked run was kept rather than dispatched a
third time.

Prints, for each scope, the paths that differ between the two revs, and refuses on a nonzero count anywhere in
the read set. Docs, tests, the help corpus and other lines' harnesses are outside it by precedent (ADM-004n,
ADM-004o and ADM-004p all landed on that reading), so they are reported but not refused.

Usage: py -3 -I prove_walked_surface_q.py [rev-to-compare-against]   (default: origin/main)
Exit: 0 = the walked surface landed byte-for-byte; 1 = it moved, re-dispatch before booking anything on it.

Where to point it, because a REFUSE from this tool has two very different meanings. Run against an un-landed
main it must refuse: the branch's own product work sits inside the read set, so a main that has not taken the
squash differs from the witnessed head in `src/construction_pm` and `apps/web/src` by design. The two readings
that matter are `HEAD`, which asks whether anything merged into the branch moved the walked surface (for #2882 the
main commits do not: the four merged before the renumber brought 26 paths and none of them is in the read set, and
the fifth brought one path - this register), and the default
`origin/main` after the squash, which asks whether the landed tree still carries what the browser booted.
"""
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = r"D:/CUBI/Documents/GitHub/cubi-line1-pub001"
WITNESSED_HEAD = "8ff510eadd9efbd327c1ab6a562ae7943766e559"   # run 52250994738's own gitHead/testedCodeSha
# That head is this branch's merge of main's ef4d11c9b (8f1cd1fbd) plus the D-740 -> D-741 comment renumber. The
# head before it, 8a541ad60, carried a certificate of its own (run 52230245371, 9 scenarios, green) which stayed
# valid against the merge and was voided by the renumber; it is kept in this directory's notes as the reason the
# re-dispatch was measured rather than assumed. The earlier dispatch on the same harness, run 52215418973, is the
# aborted one (verdict RED, 4 pass / 5 fail) and books no certificate.
READ_SET = [
    "src/construction_pm",
    "apps/web/src",
    "apps/web/e2e/adm004p-global-activity-codes-v26.mjs",
    "apps/web/e2e/preview-e2e.mjs",
    "apps/web/e2e/witness-boot.mjs",
    ".github/workflows/line5-browser-witness.yml",
]


def git(*a):
    return subprocess.run(["git", *a], cwd=REPO, capture_output=True,
                          encoding="utf-8", errors="replace").stdout


def main():
    other = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
    other_sha = git("rev-parse", other).strip()
    print("comparing the witnessed head %s against %s (%s)" % (WITNESSED_HEAD[:9], other, other_sha[:9]))
    whole = [p for p in git("diff", "--name-only", WITNESSED_HEAD, other_sha).replace("\r\n", "\n").split("\n") if p]
    print("all differing paths between the two revs: %d" % len(whole))
    moved, outside = [], []
    for p in whole:
        (moved if any(p == r or p.startswith(r + "/") for r in READ_SET) else outside).append(p)
    for r in READ_SET:
        hits = [p for p in moved if p == r or p.startswith(r + "/")]
        print("  read set %-52s %s" % (r, "IDENTICAL" if not hits else "MOVED: " + ", ".join(hits[:6])))
    print("read-set paths that moved: %d" % len(moved))
    for p in moved[:20]:
        print("   !", p)
    print("moved outside the read set (reported, not refused): %d" % len(outside))
    for p in outside[:12]:
        print("   -", p)
    if moved:
        print("REFUSE: the walked surface is not the landed surface; re-dispatch the witness on the combined tree.")
        return 1
    print("PROVEN: every path the walk booted is byte-identical between %s and %s, so the booked certificate "
          "still describes the landed tree." % (WITNESSED_HEAD[:9], other_sha[:9]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
