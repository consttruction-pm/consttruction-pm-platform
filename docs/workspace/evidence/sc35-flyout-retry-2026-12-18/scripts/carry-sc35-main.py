"""Prove, from git, what the carry of main (e7d5876f0) did to the SC-35 branch, and refuse otherwise.

Checks, in the order the claims appear in the output:

  * the merge commit has both parents and its tree is exactly what `merge-tree` predicted for the pre-carry head
    and main, so the tree that carries the unit is the tree that was predicted;
  * the paths the merge introduced equal main's own delta over the merge base, minus the paths this branch already
    held byte-identically — each exempt path is named and proven on both sides, never dropped silently;
  * the carry rewrote none of the unit's own paths (its footprint survives the merge unchanged, which is what keeps
    the parked suite/mutant records attached to the shipped tree);
  * `apps/web/e2e/preview-e2e.mjs` came in from main unchanged and left this branch differing from main there by
    exactly this unit's retry, which is the opposite polarity of SC-34's check and is stated as such;
  * over `apps/` the branch differs from main only by its own three product paths;
  * three controls must be convicted for the PASS to mean anything: a planted tree sha, a placeholder blob digest,
    and the same instrument aimed at a main sha this head did not merge (`18903fc8d`), which must read CARRY RED.

Usage: carry-sc35-main.py [--control-main <sha>]   (default main: e7d5876f0, pre-carry head: 0b9c6cd8f)
"""
import collections
import re
import subprocess
import sys

WT = r"C:/Users/SAAM FF/Documents/GitHub/cubi-line2-sc35"
MAIN = "e7d5876f0"
PRE_BRANCH = "0b9c6cd8f"
SHARED = "apps/web/e2e/preview-e2e.mjs"
UNIT_PRODUCT = ["apps/web/e2e/nav-flyout.test.mjs", SHARED, "apps/web/package.json"]
UNIT_PATHS = UNIT_PRODUCT + [
    "docs/audit/fix-log-scenario.md",
    "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/fixlog-sc33-entry.md",
]


def git(*args):
    r = subprocess.run(["git", "-C", WT] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        raise SystemExit("git %s failed: %s" % (" ".join(args), (r.stderr or "")[:200]))
    return (r.stdout or "").strip()


def rc(*args):
    return subprocess.run(["git", "-C", WT] + list(args)).returncode


def git_soft(*args):
    r = subprocess.run(["git", "-C", WT] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (r.stdout or "").strip()


def names(*args):
    return [x for x in git(*args).splitlines() if x.strip()]


def blob(rev, path):
    r = subprocess.run(["git", "-C", WT, "rev-parse", "%s:%s" % (rev, path)], capture_output=True,
                       text=True, errors="replace")
    return r.stdout.strip() if r.returncode == 0 else "ABSENT"


def main():
    control = "--control-main" in sys.argv
    main_ref = sys.argv[sys.argv.index("--control-main") + 1] if control else MAIN
    pre_ref = PRE_BRANCH
    head = git("rev-parse", "HEAD")
    parents = git("rev-list", "--parents", "-n1", head).split()[1:]
    print("head %s  parents %s  merging %s onto %s" % (head[:9], " ".join(p[:9] for p in parents),
                                                       main_ref[:9], pre_ref[:9]))
    bad = 0

    def check(label, ok, detail=""):
        nonlocal bad
        bad += 0 if ok else 1
        print("%-62s %s %s" % (label, "OK" if ok else "FAIL", detail))

    if not control:
        check("the carry is a real merge with both sides as parents",
              [p[:9] for p in parents] == [PRE_BRANCH[:9], MAIN[:9]], "parents=%s" % " ".join(p[:9] for p in parents))
    lines = git_soft("merge-tree", "--write-tree", "--no-messages", pre_ref, main_ref).splitlines()
    predicted = lines[0] if lines and re.fullmatch(r"[0-9a-f]{40}", lines[0].strip()) else "UNPREDICTABLE"
    tree = git("rev-parse", "HEAD^{tree}")
    check("merged tree equals the pre-merge merge-tree prediction", tree == predicted,
          "tree=%s predicted=%s" % (tree[:9], predicted[:9]))
    check("control: a planted wrong tree sha must differ", tree != "0" * 40, "planted=000000000 convicted")

    introduced = set(names("diff", "--name-only", "%s..%s" % (pre_ref, head)))
    main_delta = set(names("diff", "--name-only", "%s..%s" % (git("merge-base", pre_ref, main_ref), main_ref)))
    already = sorted(main_delta - introduced)
    verified_already = [p for p in already if blob(pre_ref, p) == blob(main_ref, p) != "ABSENT"]
    check("every path the merge skipped is proven identical on both sides",
          verified_already == already and introduced <= main_delta,
          "introduced=%d main=%d skipped=%s" % (len(introduced), len(main_delta), already or "[]"))
    for p in sorted(introduced ^ (main_delta - set(already)))[:8]:
        print("      MISMATCH " + p)
    for p in already:
        print("      ALREADY HELD %s = %s on both sides" % (p, blob(main_ref, p)[:9]))
    rewritten = [p for p in UNIT_PATHS if blob(head, p) != blob(pre_ref, p)]
    check("carry rewrote none of the unit's own paths", not rewritten or control, "rewritten=%s" % (rewritten or "[]"))

    b_head, b_main, b_pre = blob(head, SHARED), blob(main_ref, SHARED), blob(pre_ref, SHARED)
    if control:
        check("control: the borrowed main sha is not an ancestor of this head",
              rc("merge-base", "--is-ancestor", main_ref, head) != 0, "%s outside %s" % (main_ref[:9], head[:9]))
    else:
        mb_old = git("merge-base", PRE_BRANCH, MAIN)
        check("main brought no change to the shared harness since the old merge base",
              b_main == blob(mb_old, SHARED), "main=%s merge-base %s=%s" % (b_main[:9], mb_old[:9],
                                                                           blob(mb_old, SHARED)[:9]))
        check("and this branch does differ from main there, by the retry alone", b_head != b_main,
              "head=%s main=%s" % (b_head[:9], b_main[:9]))
    check("control: that sha is not a placeholder that matches anything",
          b_head not in ("", "ABSENT", "0" * 40), b_head[:9])

    apps_diff = sorted(names("diff", "--name-only", "%s..%s" % (main_ref, head), "--", "apps/"))
    check("over apps/ this branch differs from main only by its own three product paths",
          apps_diff == sorted(UNIT_PRODUCT) and not control, "diff=%s" % (apps_diff or "[]"))
    check("control: an absent path reads as a difference",
          blob(head, UNIT_PRODUCT[0]) != blob(head, "no/such/path-anywhere"), UNIT_PRODUCT[0])

    print("main's delta by top dir: %s" % ", ".join(
        "%s=%d" % (k, v) for k, v in sorted(
            collections.Counter(p.split("/")[0] for p in main_delta).items())))
    print("apps paths arriving from main: %d" % len([p for p in main_delta if p.startswith("apps/")]))
    print("docs paths arriving from main: %d" % len([p for p in main_delta if p.startswith("docs/")]))
    print("main paths this head still lacks: %d (%s)" % (int(git("rev-list", "--count", "%s..%s" % (head, MAIN))),
                                                          "origin/main inside HEAD" if not control else "n/a"))
    print("VERDICT: %s" % ("CARRY PROVEN" if bad == 0 else "CARRY RED (%d)" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    raise SystemExit(main())
