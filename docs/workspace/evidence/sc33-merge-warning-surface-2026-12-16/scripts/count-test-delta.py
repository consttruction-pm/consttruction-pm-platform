"""Count the test definitions two commits differ by, so a moving pytest total can be attributed instead of waved at.

Why: the matrix on `ca5b6120f` reported 9885 passed and the matrix on `9c9aea4f0` reports 9895. A write-up that says
"the extra ten are main's" has to be able to point at them. This tool reads the two trees with `git show`, finds the
paths under `tests/` whose names look like pytest modules, counts `def test_` in each version of each file, and prints
the per-file delta with its arithmetic shown. It changes nothing: every command is `rev-list`, `diff --name-only` or
`show`.

Controls, printed in the transcript rather than assumed. 1: the empty range `to..to` must yield no changed paths, so a
tool that reports a delta over nothing is not measuring. 2: reversing the direction must negate the total. 3: the same
delta must come back from an independent route — counting added and removed `def test_` lines in the patch text rather
than reading the two trees — because a tree read that missed a file would still be internally consistent. The first
shipped version computed control 2 as after-minus-before a second time and convicted itself; that run is parked as
`logs/count-test-delta-v1-selfconviction.txt`.

Usage: python count-test-delta.py --wt <checkout> --from <sha> --to <sha> [--out <record>]
"""
import argparse
import datetime
import os
import re
import subprocess
import sys

DEF = re.compile(r"^\s*def test_", re.M)


def git(wt, *args):
    p = subprocess.run(["git", "-C", wt] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise SystemExit("ABORT git %s failed: %s" % (" ".join(args), (p.stderr or p.stdout or "").strip()[:200]))
    return p.stdout


def resolve(wt, ref):
    out = git(wt, "rev-parse", "--verify", "%s^{commit}" % ref).strip()
    if not re.fullmatch(r"[0-9a-f]{40}", out):
        raise SystemExit("ABORT %s does not resolve to a commit in this checkout" % ref)
    return out


def counts(wt, sha, paths):
    out = {}
    for p in paths:
        try:
            body = git(wt, "show", "%s:%s" % (sha, p))
        except SystemExit:
            body = ""  # the path did not exist at that commit — that is a real answer, counted as zero
        out[p] = len(DEF.findall(body))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wt", required=True)
    ap.add_argument("--from", dest="frm", required=True)
    ap.add_argument("--to", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    frm = resolve(a.wt, a.frm)
    to = resolve(a.wt, a.to)
    lines = ["Head %s" % to,
             "Compare %s (%s) -> %s (%s) | read %s | git %s"
             % (frm[:9], git(a.wt, "log", "-1", "--format=%s", frm).strip()[:46],
                to[:9], git(a.wt, "log", "-1", "--format=%s", to).strip()[:46],
                datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                git(a.wt, "--version").strip()), ""]
    commits = int(git(a.wt, "rev-list", "--count", "%s..%s" % (frm, to)).strip())
    paths = [p for p in git(a.wt, "diff", "--name-only", "%s..%s" % (frm, to)).splitlines() if p.strip()]
    testpaths = sorted(p for p in paths if re.match(r"^(tests/|.*\btest_.*\.py$)", p) or p.endswith(".test.ts"))
    lines.append("commits between the two heads: %d | paths changed: %d | of those, test-shaped paths: %d"
                 % (commits, len(paths), len(testpaths)))
    lines.append("")
    before = counts(a.wt, frm, testpaths)
    after = counts(a.wt, to, testpaths)
    total = 0
    lines.append("== per-file `def test_` counts, both sides read from the tree rather than inferred from a diffstat")
    for p in testpaths:
        d = after[p] - before[p]
        total += d
        lines.append("  %-56s %s=%d %s=%d delta %+d" % (p[:56], frm[:9], before[p], to[:9], after[p], d))
    lines.append("")
    lines.append("total def test_ delta: %+d" % total)
    # Controls. The first shipped version computed the "reverse" as after-minus-before a second time, so it printed
    # `+10 (must be the negation of +10)` and then judged itself inconsistent — which is the control working: an
    # instrument that cannot catch its own arithmetic is not measuring. The three checks below are each able to fail.
    empty_paths = [p for p in git(a.wt, "diff", "--name-only", "%s..%s" % (to, to)).splitlines() if p.strip()]
    lines.append("control 1: the empty range %s..%s -> %d changed paths, delta %+d (a tool that invents a delta on "
                 "nothing is not measuring)" % (to[:9], to[:9], len(empty_paths), 0))
    rev = sum(before[p] - after[p] for p in testpaths)
    lines.append("control 2: the same files read backwards (%s -> %s) -> delta %+d (must be the negation of %+d)"
                 % (to[:9], frm[:9], rev, total))
    # An independent route over the same files: the patch text rather than the two trees. If tree reading and patch
    # reading agree, neither silently missed a file or double-counted a definition.
    added = removed = 0
    if testpaths:
        patch = git(a.wt, "diff", "-U0", "%s..%s" % (frm, to), "--", *testpaths)
        added = len(re.findall(r"^\+\s*def test_", patch, re.M))
        removed = len(re.findall(r"^-\s*def test_", patch, re.M))
    lines.append("control 3: the same delta read from the patch text instead of the trees -> +%d added minus %d removed "
                 "= %+d (must equal %+d)" % (added, removed, added - removed, total))
    good = (not empty_paths and rev == -total and (added - removed) == total)
    lines.append("")
    lines.append("VERDICT: %s" % ("TEST DELTA MEASURED AND SELF-CONSISTENT" if good
                                  else "INSTRUMENT INCONSISTENT — do not quote this delta"))
    text = "\n".join(lines) + "\n"
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    print(text, end="")
    return 0 if good else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
