"""SC-33 — does carrying the *current* main move a census row, and does it touch either scenario unit?

main moved three more times after this branch was cut (TOOLS-003 #2485, its ledger row #2488, ADM-005 #2489). The PR
body quotes a census delta, so the claim has to be re-measured against the tip that will actually be carried, not
against the tip that happened to be current when the sentence was written.

Nothing is recomputed by hand: each tree is exported through `git archive` and read by the committed checker via
`census-on.py`. The control is built in — the branch's own base must reproduce the numbers already parked in
`main-delta-census` history (526 rows / 307 blind / 84 ANCHOR-AGREE). If the export method lost a file, the checker
either aborts on its own 20-file floor or the base row stops matching, and the verdict goes red.
"""
import collections
import datetime
import os
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile

ROOT = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
BASE = "fa6d97304"                      # the merge-base of both scenario branches and main
PREV_TIP = "2491fb788"                   # main when the sentence below was first measured
SC32 = "origin/line2/sc32-manual-deletion-record-list-2026-12-15"
SC33 = "origin/line2/sc33-merge-warning-surface-2026-12-16"
UNIT = "7326d33dd"                       # the SC-33 code commit
CENSUS = pathlib.Path(__file__).with_name("census-on.py")
EXPECT_BASE = {"rows": 526, "blind": 307, "anchor": 84, "files": 39}
SUBS = ("src/construction_pm", "tests", "apps/web/src", "apps/web/e2e", "docs/audit")
NAME_RE = re.compile(r"(scenario|e2e|reflection)", re.I)
failures = []


def git(*args):
    r = subprocess.run(["git", "-C", str(ROOT)] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), r.stderr.strip()[:200]))
    return r.stdout


def line(text, pat, label):
    m = re.search(pat, text)
    if not m:
        failures.append("%s: pattern %s not found" % (label, pat))
        return None
    return m


def export(rev, dest):
    """Extract only what the checker can read: SUBS files named scenario/e2e/reflection, the fix-log, the corpus."""
    paths = [p for p in git("ls-tree", "-r", "--name-only", rev).split("\n") if p]
    keep = []
    for p in paths:
        if p.startswith(SUBS) and NAME_RE.search(os.path.basename(p)):
            keep.append(p)
        elif p in ("docs/audit/fix-log-scenario.md", "docs/reference/help/engineering-v26/pages.txt"):
            keep.append(p)
    if not keep:
        raise SystemExit("export of %s found no in-scope file" % rev)
    dest.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(["git", "-C", str(ROOT), "archive", rev, "--"] + keep, capture_output=True)
    if proc.returncode != 0:
        raise SystemExit("git archive %s failed" % rev)
    import io
    with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as tf:
        try:
            tf.extractall(dest, filter="data")
        except TypeError:                       # the filter argument arrived with 3.12
            tf.extractall(dest)
    return len(keep)


def census(rev, label, workdir):
    n = export(rev, workdir / ("export-" + rev))
    r = subprocess.run([sys.executable, "-B", str(CENSUS), str(ROOT), str(workdir / ("export-" + rev)), label],
                       capture_output=True, text=True, encoding="utf-8")
    print("  export path count %d (checker files + the corpus page list)" % n)
    if r.returncode != 0:
        failures.append("census %s exited %d: %s" % (rev, r.returncode, r.stdout.strip()[-200:]))
    out = r.stdout
    print("  " + out.replace("\n", "\n  ").rstrip())
    m = line(out, r"rows (\d+) files (\d+) skipped (\d+) .*'ANCHOR-AGREE': (\d+).* blind (\d+)", rev)
    if not m:
        return None
    got = {"rows": int(m.group(1)), "files": int(m.group(2)), "anchor": int(m.group(4)), "blind": int(m.group(5))}
    if n != got["files"] + 1:
        failures.append("export %s kept %d paths but the checker read %d files (+1 corpus expected)"
                        % (rev, n, got["files"]))
    return got


def paths_between(a, b):
    return [p for p in git("diff", "--name-only", "%s..%s" % (a, b)).split("\n") if p]


def intersect(a, b):
    sa, sb = set(a), set(b)
    return sorted(sa & sb)


print("SC-33 main-delta census — run at %s" % datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
print("checker root: the branch's own checkout; every tree read through an export, never a shared worktree")
main_tip = git("rev-parse", "--short", "origin/main").strip()
print("main tip %s | %s base | previous measured tip %s" % (main_tip, BASE, PREV_TIP))

main_paths = paths_between(BASE, "origin/main")
unit_all = paths_between(UNIT + "^", SC33)
unit_code = [p for p in paths_between(UNIT + "^", UNIT) if not p.startswith("docs/")]
sc32_code = paths_between(git("merge-base", SC32, "origin/main").strip(), SC32)
sc32_code = [p for p in sc32_code if not p.startswith("docs/")]
print("\n== file overlap")
print("  main-side files since base: %d (non-docs %d)" % (len(main_paths), len([p for p in main_paths if not p.startswith("docs/")])))
print("  SC-33 unit files: %d total, %d non-docs | overlap with main delta: %d"
      % (len(unit_all), len(unit_code), len(intersect(main_paths, unit_code))))
print("  SC-32 branch non-docs: %d | overlap with main delta: %d"
      % (len(sc32_code), len(intersect(main_paths, sc32_code))))
for label, lst in (("SC-33", intersect(main_paths, unit_code)), ("SC-32", intersect(main_paths, sc32_code))):
    if lst:
        failures.append("%s overlaps main's delta in %s" % (label, lst))

print("\n== merge cleanliness against the tip that will be carried")
for br in (SC32, SC33):
    out = git("merge-tree", "--write-tree", "--name-only", br, "origin/main")
    rest = [x for x in out.split("\n")[1:] if x.strip()]
    print("  %-58s conflicted paths: %d %s" % (br, len(rest), rest[:6]))
    if rest:
        failures.append("%s x main is not conflict-free: %s" % (br, rest))

print("\n== census of each tree (the same checker, the same reader)")
workdir = pathlib.Path(tempfile.mkdtemp(prefix="sc33-main-delta-"))
results = {}
for rev, note in ((BASE, "the branches' own base"), (PREV_TIP, "main when the sentence was written"),
                  (main_tip, "main now")):
    print("  main %s (%s)" % (rev, note))
    results[rev] = census(rev, "main %s (%s)" % (rev, note), workdir)

for rev in (PREV_TIP, main_tip):
    if results.get(rev) != results.get(BASE):
        failures.append("census changed between %s and %s: %s vs %s" % (rev, BASE, results.get(BASE), results.get(rev)))
if results.get(BASE) != EXPECT_BASE:
    failures.append("the export control did not reproduce the parked base numbers: got %s expected %s"
                    % (results.get(BASE), EXPECT_BASE))
else:
    print("\n  control: base export reproduces the parked rows %d / blind %d / ANCHOR-AGREE %d over %d files"
          % (EXPECT_BASE["rows"], EXPECT_BASE["blind"], EXPECT_BASE["anchor"], EXPECT_BASE["files"]))

print("\nverdict failures: %d %s" % (len(failures), failures if failures else ""))
print("VERDICT: %s" % ("MAIN DELTA CENSUS PASS" if not failures else "MAIN DELTA CENSUS FAIL"))
sys.exit(1 if failures else 0)
