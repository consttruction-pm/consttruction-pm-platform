"""Prove the tree that landed still contains the exact surface run 52060071694 booted.

`prove_landing.py` answers "is the landed tree the gated tree". This answers the narrower question a witness
row depends on: did anything inside the harness's read set move after the browser ran? The read set is what
the walk boots and imports - `src/construction_pm`, `apps/web/src`, the harness itself, the shared e2e modules
it imports, and the workflow that runs it. If any of those differ between the witnessed head (the WITNESSED_HEAD
constant below, the sha the artifact stamps in both `gitHead` and `testedCodeSha`) and landed main, the certificate is void and
the walk has to be re-dispatched on the combined tree - the rule section 2.1 applies, and the reason this pin trails 5
recorded green walks and moves again for run 52060071694.

Prints, for each of the five scopes, the paths that differ between the two revs, and refuses on a nonzero
count anywhere in the read set. Docs, tests, the help corpus and other lines' harnesses are outside it by
precedent (ADM-004n/ADM-004o both landed on that reading), so they are reported but not refused.

Usage: py -3 -u prove_walked_surface.py [rev-to-compare-against]   (default: origin/main)
Exit: 0 = the walked surface landed byte-for-byte; 1 = it moved, re-dispatch before booking anything on it.
"""
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

REPO = r"D:/CUBI/Documents/GitHub/cubi-line1-pub001"
WITNESSED_HEAD = "5e469303980f5ddd7a6c82ad9bdbf6e1cf98d9b5"   # run 52060071694's own gitHead/testedCodeSha
# Re-pinned from c238ea4435dc7e1e94aad973d25dfb876fd2d777 (run 51933002275) by rebook_merged_witness.py: main landed commits that edited none inside this read
# set, and this unit's own work edited `adm004p-global-activity-codes-v26.mjs`, `preview-e2e.mjs`, `workspace-code-dictionary.test.ts`, `workspace-code-dictionary.ts`, `workspace-desktop-shell.ts`, `workspace-project-website.test.ts` and 19 more in it, so the older certificate went stale against the tree this
# branch ships now and this dispatch booted the head that carries both. The note below is the previous re-pin,
# kept as history.
# Re-pinned from 6bc586e7ea0a6999d65361f0a3eeba4b8b054761 (run 51889147029) by rebook_merged_witness.py: main landed
# commits that edited files inside this read set while the gate was running, so that walk's certificate went stale
# against the landed tree and a fifth dispatch booted the merge commit instead.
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
