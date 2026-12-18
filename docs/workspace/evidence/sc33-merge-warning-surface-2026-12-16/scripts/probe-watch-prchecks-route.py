"""Drive the watcher's pr-check route over planted tables, then show the pre-fix route going blind on the same input.

Why: `gh pr checks` exits non-zero when a check fails. The shipped watcher used to send that through the same retry
helper as a network flap, so a head carrying the account-wide Vercel reds never resolved — it printed
`prchecks unreadable or bound to another head` on every poll and died on its deadline. A fix asserted in prose is not a
fix, so this probe feeds the shipped functions planted tables and planted exit codes and names every state it judged, and
then rebuilds the old route in a temp copy of the same file and requires that it mis-reads the real head's table.

Usage: python probe-watch-prchecks-route.py --wt <checkout> [--out <transcript>]
Exit 0 only when every planted state is judged correctly AND the reverted route is convicted.
"""
import argparse
import importlib.util
import os
import re
import subprocess
import sys
import time

_real_time = time.time
CASE = [0]


def next_tag(base):
    CASE[0] += 1
    return "%s_%d" % (base, CASE[0])

BUNDLE = "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16"
REAL_TABLE = "\n".join([
    "Vercel – consttruction-pm-platform-public\tfail\t0\t\tDeployment failed.",
    "Vercel – consttruction-pm-platform-web\tfail\t0\t\tDeployment failed.",
    "Vercel – cubi-web-preview\tfail\t0\thttps://vercel.com/x?upgradeToPro=build-rate-limit\tDeployment rate limited — retry in 24 hours.",
    "test (3.11)\tpass\t12m56s\thttps://github.com/o/r/actions/runs/1/job/1\t",
    "test (3.12)\tpass\t12m43s\thttps://github.com/o/r/actions/runs/1/job/2\t",
    "test (3.13)\tpass\t16m4s\thttps://github.com/o/r/actions/runs/1/job/3\t",
    "typecheck (apps/client-sync)\tpass\t1m14s\thttps://github.com/o/r/actions/runs/2/job/4\t",
    "typecheck (apps/desktop)\tpass\t19s\thttps://github.com/o/r/actions/runs/2/job/5\t",
    "typecheck (apps/mobile)\tpass\t50s\thttps://github.com/o/r/actions/runs/2/job/6\t",
    "typecheck (apps/web)\tpass\t1m32s\thttps://github.com/o/r/actions/runs/2/job/7\t",
])

OUT = None


def emit(line=""):
    print(line, flush=True)
    if OUT:
        with open(OUT, "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")


def load(path, tag):
    spec = importlib.util.spec_from_file_location(tag, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[tag] = mod
    spec.loader.exec_module(mod)
    return mod


class FakeRun(object):
    def __init__(self, rc, stdout, stderr):
        self.returncode, self.stdout, self.stderr = rc, stdout, stderr


def fake_subprocess(mod, script):
    """Replace subprocess.run inside the module with a scripted sequence of (rc, stdout, stderr) answers."""
    seq = list(script)
    calls = []

    def run(argv, **kw):
        calls.append(list(argv))
        rc, so, se = seq[min(len(calls) - 1, len(seq) - 1)]
        return FakeRun(rc, so, se)

    mod.subprocess = type("S", (), {"run": staticmethod(run)})
    mod.time = type("T", (), {"sleep": staticmethod(lambda s: None), "time": _real_time})()
    return calls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wt", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    global OUT
    if a.out:
        OUT = a.out
        open(OUT, "w", encoding="utf-8", newline="\n").close()
    src_path = os.path.join(a.wt, BUNDLE, "scripts", "watch-ci.py")
    if not os.path.exists(src_path):
        raise SystemExit("ABORT no watcher at %s" % src_path)
    shipped = open(src_path, encoding="utf-8").read()
    for need in ("def read_pr_checks", "def tally_pr_checks"):
        if need not in shipped:
            raise SystemExit("ABORT the shipped watcher does not carry %s, so this probe would be testing nothing" % need)
    mod = load(src_path, "watch_ci_shipped")
    emit("== A. tally_pr_checks over planted tables")
    tally_cases = [
        ("live head table: 7 pass, 3 fail", REAL_TABLE, (7, 3, 0), 3),
        ("every row passes", REAL_TABLE.replace("\tfail\t", "\tpass\t"), (10, 0, 0), 0),
        ("all pending", REAL_TABLE.replace("\tpass\t", "\tpending\t").replace("\tfail\t", "\trunning\t"), (0, 0, 10), 0),
        ("empty table", "", (0, 0, 0), 0),
        # The control the old substring route would fail: a bucket that is pass but whose link and description both
        # contain the word "fail". Counting by substring would convict it twice.
        ("word fail only inside a link and a description",
         "web-preview-deploy\tpass\t9s\thttps://example.com/deployment-failure-log\tSee failure notes", (1, 0, 0), 0),
        ("row with no bucket column at all", "malformed-row", (0, 0, 0), 0),
        ("unknown bucket is neither pass nor fail nor pending", "odd\tqueued\t3s\t\t", (0, 0, 0), 0),
    ]
    misjudged = 0
    for label, table, want, want_reds in tally_cases:
        got = mod.tally_pr_checks([l for l in table.split("\n") if l.strip()])
        counts, reds = got[:3], got[3]
        ok = tuple(counts) == want and len(reds) == want_reds
        if not ok:
            misjudged += 1
        emit("  %-52s want pass/fail/pend=%s reds=%d | got %s reds=%d -> %s"
             % (label, want, want_reds, counts, len(reds), "ok" if ok else "MISJUDGED"))
    emit("== B. read_pr_checks over planted exit codes")
    read_cases = [
        ("rc=1 with a failing table (the live case)", [(1, REAL_TABLE, "")], 10, "rc=1 with rows"),
        ("rc=0 with a clean table", [(0, REAL_TABLE, "")], 10, "rc=0"),
        ("rc=1 with no rows and a graphql error", [(1, "", "GraphQL: Could not resolve")], 0, "no rows after"),
        ("first read empty, second read answers", [(1, "", "timeout"), (0, REAL_TABLE, "")], 10, "rc=0"),
        ("every read empty", [(0, "", ""), (0, "", ""), (0, "", "")], 0, "no rows after"),
    ]
    for label, script, want_rows, want_note in read_cases:
        m = load(src_path, next_tag("watch_ci_case"))
        calls = fake_subprocess(m, script)
        rows, rc, note = m.read_pr_checks("o/r", 1, tries=len(script) + 1)
        ok = len(rows) == want_rows and want_note in note
        if not ok:
            misjudged += 1
        emit("  %-52s want rows=%d note contains %r | got rows=%d note=%r -> %s"
             % (label, want_rows, want_note, len(rows), note[:70], "ok" if ok else "MISJUDGED"))
        if label.startswith("every read empty"):
            emit("      retried %d time(s), so a genuine transport failure still gets its chances" % len(calls))
        if label.startswith("rc=1 with a failing table"):
            emit("      gh was called %d time(s): a failing table is not retried, because a retry re-reads the same failures"
                 % len(calls))
    emit("== C. the reverted route against the live head table")
    # Rebuild the pre-fix shape: route the same call through the retry helper, which turns rc=1 into ok=False.
    tmp = os.path.join(os.environ.get("TEMP", "."), "watch-ci-mutant-prchecks.py")
    mutant = shipped.replace(
        "            rows, prc, rcnote = read_pr_checks(a.repo, a.pr)\n",
        "            okc0, checks0 = gh(\"pr\", \"checks\", a.pr, \"--repo\", a.repo)\n"
        "            rows = [l for l in checks0.splitlines() if l.strip()] if okc0 else []\n"
        "            okc = bool(rows)\n", 1)
    if mutant == shipped:
        raise SystemExit("ABORT could not splice the pre-fix route back in, so section C would prove nothing")
    open(tmp, "w", encoding="utf-8", newline="\n").write(mutant)
    mm = load(tmp, "watch_ci_mutant")
    fake_subprocess(mm, [(1, REAL_TABLE, "some checks failed")])
    m_ok, m_text = mm.gh("pr", "checks", "1", "--repo", "o/r")  # the pre-fix route: the retry helper
    m_rows = [l for l in m_text.splitlines() if l.strip()] if m_ok else []
    emit("  the retry helper returns ok=%s for a table whose rows are present but whose exit code is 1" % m_ok)
    emit("  pre-fix route would then have parsed %d row(s) out of a 10-row table" % len(m_rows))
    if m_ok:
        emit("  CONTROL NOT CONVICTED: the retry helper accepted the failing table, so the old route was not blind")
        misjudged += 1
    else:
        emit("  convicted: the old route turns a real 10-row table into no rows, which is what printed `unreadable`")
    sm = load(src_path, "watch_ci_shipped_again")
    fake_subprocess(sm, [(1, REAL_TABLE, "")])
    srows, src_, snote = sm.read_pr_checks("o/r", 1, tries=1)
    emit("  shipped read on the same answer: rows=%d note=%r" % (len(srows), snote[:60]))
    if len(srows) != len(REAL_TABLE.split("\n")):
        emit("  MISJUDGED: the shipped route lost rows on a table the mutant lost entirely")
        misjudged += 1
    states = len(tally_cases) + len(read_cases) + 1
    emit("states %d | misjudged %d" % (states, misjudged))
    emit("VERDICT: %s" % ("PRCHECKS ROUTE JUDGES EVERY PLANTED STATE" if misjudged == 0
                          else "PRCHECKS ROUTE MISJUDGED %d STATE(S)" % misjudged))
    return 0 if misjudged == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
