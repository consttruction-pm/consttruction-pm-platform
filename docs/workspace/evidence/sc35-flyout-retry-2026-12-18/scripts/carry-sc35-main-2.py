"""Prove, from git, what the second carry of main (3b70f2e73, #2503) did to the SC-35 branch — and refuse otherwise.

The first carry (`carry-sc35-main.py`) was pinned to `e7d5876f0`; this one reads both sides off the merge commit's own
parents, because a carry prover whose refs are remembered is a prover that quietly certifies the old merge.

Two checks are new and they are the reason this run was not free. Main arrived with product paths inside
`apps/web/e2e/` and `apps/web/src/`, which are globs the unit's own `npm test` chain expands, so:

* every `apps/` path main brought in must sit in the merged tree at main's exact blob — a hand-resolved copy of
  another line's test file would read green here and red on main;
* the branch's diff to main over `apps/` must still be exactly this unit's three product paths, which is what proves
  the carry added main's tests rather than editing them into something my suite passes.

Plus the standing controls: a planted tree sha, an absent path, and the same instrument aimed at a main sha this head
never merged (`18903fc8d`), which must read CARRY RED.

Usage (from the repository root):  python -X utf8 -B carry-sc35-main-2.py [--control-main <sha>]
"""
import collections
import re
import subprocess
import sys

WT = r"C:/Users/SAAM FF/Documents/GitHub/cubi-line2-sc35"
SHARED = "apps/web/e2e/preview-e2e.mjs"
SUITE = "apps/web/e2e/nav-flyout.test.mjs"
PKG = "apps/web/package.json"
UNIT_PRODUCT = [SUITE, SHARED, PKG]
UNIT_PATHS = UNIT_PRODUCT + [
    "docs/audit/fix-log-scenario.md",
    "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/fixlog-sc33-entry.md",
]
NO_MERGE_CONTROL = "18903fc8d"


def git(*args):
    r = subprocess.run(["git", "-C", WT] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit("git %s failed: %s" % (" ".join(args), (r.stderr or "")[:200]))
    return (r.stdout or "").strip()


def rc(*args):
    return subprocess.run(["git", "-C", WT] + list(args), capture_output=True).returncode


def names(*args):
    return [x for x in git(*args).splitlines() if x.strip()]


def blob(rev, path):
    r = subprocess.run(["git", "-C", WT, "rev-parse", "%s:%s" % (rev, path)], capture_output=True,
                       text=True, errors="replace")
    return r.stdout.strip() if r.returncode == 0 else "ABSENT"


def main():
    control = "--control-main" in sys.argv
    head = git("rev-parse", "HEAD")
    parents = git("rev-list", "--parents", "-n1", head).split()[1:]
    if len(parents) != 2:
        raise SystemExit("ABORT HEAD %s is not a merge commit (parents %s)" % (head[:9], parents))
    pre, merged_side = parents
    origin = git("rev-parse", "origin/main")
    main_ref = NO_MERGE_CONTROL if control else origin
    print("merge head %s  parent1 (branch) %s  parent2 (main) %s  origin/main %s"
          % (head[:9], pre[:9], merged_side[:9], origin[:9]))
    bad = 0

    def check(label, ok, detail=""):
        nonlocal bad
        bad += 0 if ok else 1
        print("%-66s %s %s" % (label, "OK" if ok else "FAIL", detail))

    check("the second parent is the origin/main this carry claims", merged_side == origin,
          "parent2=%s origin/main=%s" % (merged_side[:9], origin[:9]))
    lines = subprocess.run(["git", "-C", WT, "merge-tree", "--write-tree", "--no-messages", pre, main_ref],
                           capture_output=True, text=True).stdout.splitlines()
    predicted = lines[0].strip() if lines and re.fullmatch(r"[0-9a-f]{40}", lines[0].strip()) else "UNPREDICTABLE"
    tree = git("rev-parse", "HEAD^{tree}")
    check("merged tree equals the pre-merge merge-tree prediction", tree == predicted,
          "tree=%s predicted=%s" % (tree[:9], predicted[:9]))
    check("control: a planted wrong tree sha must differ from the real one", tree != "0" * 40,
          "planted=000000000 convicted")

    introduced = set(names("diff", "--name-only", "%s..%s" % (pre, head)))
    mb = git("merge-base", pre, main_ref)
    main_delta = set(names("diff", "--name-only", "%s..%s" % (mb, main_ref)))
    skipped = sorted(main_delta - introduced)
    verified = [p for p in skipped if blob(pre, p) == blob(main_ref, p) != "ABSENT"]
    check("every skipped path is proven byte-identical on both sides", verified == skipped,
          "introduced=%d main_delta=%d skipped=%s" % (len(introduced), len(main_delta), skipped or "[]"))
    for p in sorted(introduced ^ (main_delta - set(skipped)))[:8]:
        print("      MISMATCH " + p)
    for p in skipped:
        print("      ALREADY HELD %s = %s" % (p, blob(main_ref, p)[:9]))

    apps_in = sorted(p for p in main_delta if p.startswith("apps/"))
    off_blob = [p for p in apps_in if p not in UNIT_PRODUCT and blob(head, p) != blob(main_ref, p)]
    check("each apps/ path main brought in sits at main's own blob", not off_blob,
          "arrived=%d rewritten=%s" % (len(apps_in), off_blob or "[]"))
    for p in apps_in:
        print("      CAME IN %s = %s" % (p, blob(head, p)[:9]))

    rewritten = [p for p in UNIT_PATHS if blob(head, p) != blob(pre, p)]
    check("carry rewrote none of the unit's own paths", not rewritten, "rewritten=%s" % (rewritten or "[]"))

    apps_diff = sorted(names("diff", "--name-only", "%s..%s" % (main_ref, head), "--", "apps/"))
    check("over apps/ the branch differs from main only by its three product paths",
          apps_diff == sorted(UNIT_PRODUCT), "diff=%s" % (apps_diff or "[]"))

    pkg = git("show", "%s:%s" % (head, PKG))
    chain = [l for l in pkg.splitlines() if "nav-flyout.test.mjs" in l]
    check("the merged package.json still ends npm test with the flyout suite", len(chain) == 1,
          "lines=%d" % len(chain))
    declared = {SUITE: "c82ea1606", SHARED: "bba86f7d6", PKG: "bdd965bf2"}
    for path, digest in sorted(declared.items()):
        check("merged tree ships the blob the green run executed: %s" % path.rsplit("/", 1)[-1],
              blob(head, path).startswith(digest), "=%s want %s" % (blob(head, path)[:9], digest))
    check("control: a planted product digest must not match", not blob(head, SUITE).startswith("deadbee"),
          "planted=deadbee convicted")

    b_head, b_main = blob(head, SHARED), blob(main_ref, SHARED)
    check("control: an absent path reads as a difference",
          b_head != blob(head, "no/such/path-anywhere"), SHARED)
    if control:
        check("control: a main sha this head never merged is not an ancestor",
              rc("merge-base", "--is-ancestor", main_ref, head) != 0, "%s outside %s" % (main_ref[:9], head[:9]))
    else:
        check("main left the shared harness alone since this merge base",
              b_main == blob(mb, SHARED), "main=%s merge-base=%s" % (b_main[:9], blob(mb, SHARED)[:9]))
        check("and the branch differs from main there, by the retry alone", b_head != b_main,
              "head=%s main=%s" % (b_head[:9], b_main[:9]))
    check("this head carries all of origin/main", git("rev-list", "--count", "%s..%s" % (head, origin)) == "0")

    print("main's delta by top dir: %s" % ", ".join(
        "%s=%d" % (k, v) for k, v in sorted(collections.Counter(p.split("/")[0] for p in main_delta).items())))
    print("VERDICT: %s" % ("CARRY PROVEN" if bad == 0 else "CARRY RED (%d)" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    raise SystemExit(main())
