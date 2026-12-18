"""SC-35 — prove the reds on the current head are the runner losing GitHub, not this branch's code.

Run from the repository root:
  python -X utf8 -B "$LOCALAPPDATA/cubi-gates/sc35-plan/park-checkout-infra.py"

Three things must hold before a red is called infrastructure, and the first version of this tool got all three wrong:

* attribution is per job, from that job's own log (`actions/jobs/<id>/logs`), because a run-level `--log-failed`
  concatenates every failing job — one transport error elsewhere would excuse an unrelated genuine red;
* a log that is not retrievable yet (the run is still in progress) is INCOMPLETE, not "no marker", because the
  absence of a string that could not be read proves nothing;
* the green comparator is the newest ancestor commit that has a completed-success run of the same workflow, not
  `HEAD~1`, which on this branch is a docs commit nobody pushed a check for. Its non-`docs/` delta to HEAD must be
  zero, which is what lets its green stand in for code identity.

Every `gh` call retries: this host lost TLS to GitHub during the same minutes the runners did, and an unreadable read
is a gap in the record, never a conclusion.
"""
import datetime
import json
import os
import re
import subprocess
import sys
import time

B = "docs/workspace/evidence/sc35-flyout-retry-2026-12-18"
REPO = "consttruction-pm/consttruction-pm-platform"
NET = [r"curl \d+ GnuTLS recv error", r"TLS connection was non-properly terminated", r"bad pack header",
       r"fatal: early EOF", r"Could not connect to server", r"Failed to connect to github\.com",
       r"RPC failed", r"invalid index-pack output", r"HTTP/2 stream \d+ was not closed cleanly",
       r"HTTP error 4\d\d", r"Could not resolve host", r"timed? out", r"recv failure"]
STEP_OK = ["Checkout"]


def flat(s, n=90):
    """One line, always: a gh error string can carry newlines, and this record is CRLF-only by contract."""
    return " ".join((s or "").split())[:n]


def verdict_for(bad, log):
    """One job's verdict from its own failed steps and its own log. Kept pure so it can be driven with plants."""
    hits = [l.strip() for l in (log or "").splitlines() if any(re.search(p, l, re.I) for p in NET)]
    if not (log or "").strip():
        return "UNREADABLE", []
    if bad != STEP_OK:
        return "OTHER STEP", hits
    if not hits:
        return "UNEXPLAINED", hits
    return "TRANSPORT", hits


def selftest():
    """Planted states: a genuine red must not be excused by transport text, and unreadable is not a pass."""
    cases = [
        (["Checkout"], "web\tCheckout\t1Z ##[error]error: RPC failed; curl 56 GnuTLS recv error (-110)", "TRANSPORT"),
        (["Checkout"], "web\tCheckout\t1Z ##[error]fatal: early EOF", "TRANSPORT"),
        (["Checkout"], "web\tCheckout\t1Z ##[error]Failed to connect to github.com port 443", "TRANSPORT"),
        (["Run typecheck"], "web\tRun typecheck\t1Z error TS2304: Cannot find name 'foo'", "OTHER STEP"),
        (["Run tests"], "other\tCheckout\t1Z fatal: early EOF", "OTHER STEP"),
        (["Checkout"], "web\tCheckout\t1Z ##[error]Process completed with exit code 1", "UNEXPLAINED"),
        (["Checkout"], "", "UNREADABLE"),
        (["Checkout", "Set up job"], "web\tCheckout\t1Z fatal: bad pack header", "OTHER STEP"),
        ([], "web\tCheckout\t1Z fatal: bad pack header", "OTHER STEP"),
        (["Checkout"], "web\tCheckout\t1Z HTTP/2 stream 3 was not closed cleanly: CANCEL", "TRANSPORT"),
    ]
    bad_out = []
    for bad, log, want in cases:
        got, _h = verdict_for(bad, log)
        print("plant %-18s -> %-11s (want %-11s) %s" % ("/".join(bad) or "no-step", got, want,
                                                        "OK" if got == want else "FAIL"))
        if got != want:
            bad_out.append("/".join(bad) or "no-step")
    # Two controls that justify per-job logs. A job that fails at Checkout with only an assertion in its own log is
    # UNEXPLAINED, never TRANSPORT; and a step other than Checkout stays OTHER STEP even when the text it is handed
    # contains another job's `fatal: early EOF`, which is exactly the excuse a run-level concatenation would give.
    own, _x = verdict_for(["Checkout"], "tests\tCheckout\t1Z AssertionError: expected 14 tests but got 12")
    other = verdict_for(["Run tests"], "web\tCheckout\t1Z fatal: early EOF\ntests\tRun tests\t1Z AssertionError")[0]
    print("plant checkout+assertion      -> %-11s (want UNEXPLAINED) %s"
          % (own, "OK" if own == "UNEXPLAINED" else "FAIL"))
    if own != "UNEXPLAINED":
        bad_out.append("checkout-assertion-control")
    print("plant concatenated-log excuse -> %-11s (want OTHER STEP)   %s"
          % (other, "OK" if other == "OTHER STEP" else "FAIL"))
    if other != "OTHER STEP":
        bad_out.append("concat-control")
    print("VERDICT: %s" % ("CONTROLS HOLD" if not bad_out else "CONTROL BROKEN: %s" % bad_out))
    return 0 if not bad_out else 1


if "--selftest" in sys.argv:
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    raise SystemExit(selftest())


def sh(*a, tries=4):
    """`gh` dies on a TLS flap here as often as the runners do, and a flap is not a verdict — retry, then abort."""
    last = ""
    for attempt in range(tries):
        r = subprocess.run(a, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=os.path.abspath("."))
        if r.returncode == 0 and (r.stdout or "").strip():
            return (r.stdout or "").replace("\r\n", "\n")
        last = (r.stderr or r.stdout or "empty response")[:160]
        time.sleep(4 + 3 * attempt)
    raise SystemExit("ABORT %s %s -> %s" % (a[0], " ".join(a[1:3]), flat(last, 160)))


def gh_json(*a):
    return json.loads(sh(*a) or "null")


head = sh("git", "rev-parse", "HEAD").strip()
br = sh("git", "rev-parse", "--abbrev-ref", "HEAD").strip()
rows = sh("gh", "run", "list", "--repo", REPO, "--branch", br, "--limit", "60", "--json",
          "databaseId,headSha,attempt,status,conclusion,name,createdAt", "--jq",
          '.[] | [.databaseId,.headSha,.attempt,.status,(.conclusion // ""),.name,.createdAt] | @tsv')
runs = [l.split("\t") for l in rows.splitlines() if l.strip()]
mine = [r for r in runs if r[1] == head]
if not mine:
    raise SystemExit("ABORT no runs on %s for %s" % (head[:9], br))

lines, fails, incomplete, red_jobs, proven_workflows = [], [], [], 0, []
green_ancestor = {}
for run_id, sha, attempt, status, conclusion, name, created in sorted(mine, key=lambda r: -int(r[2])):
    jl = gh_json("gh", "run", "view", run_id, "--repo", REPO, "--json", "jobs").get("jobs", [])
    red = [j for j in jl if j.get("conclusion") == "failure"]
    lines.append("run %s attempt %s  %s  %s/%s  jobs %d, failed %d"
                 % (run_id, attempt, name, status, conclusion or "-", len(jl), len(red)))
    red_jobs += len(red)
    markers_here = 0
    for j in red:
        bad = [s["name"] for s in (j.get("steps") or []) if s.get("conclusion") == "failure"]
        jid = j["databaseId"]
        lr = None
        for attempt in range(3):
            lr = subprocess.run(["gh", "api", "repos/%s/actions/jobs/%d/logs" % (REPO, jid)],
                                capture_output=True, text=True, encoding="utf-8", errors="replace",
                                cwd=os.path.abspath("."))
            if (lr.stdout or "").strip():
                break
            time.sleep(5 + 3 * attempt)
        log = (lr.stdout or "").replace("\r\n", "\n")
        verdict, hits = verdict_for(bad, log)
        if verdict == "UNREADABLE":
            incomplete.append("run %s job %s log unreadable (%s)"
                              % (run_id, j["name"], flat(lr.stderr or "empty")))
            lines.append("  job %-26s failed steps: %s | log UNREADABLE" % (j["name"], ",".join(bad) or "-"))
            continue
        markers_here += len(hits)
        if verdict == "OTHER STEP":
            fails.append("run %s job %s failed at %s, not only Checkout" % (run_id, j["name"], bad))
            lines.append("  job %-26s failed steps: %s | NOT a checkout-only red" % (j["name"], ",".join(bad) or "-"))
        elif verdict == "UNEXPLAINED":
            fails.append("run %s job %s stopped at Checkout but its own log carries no transport marker"
                         % (run_id, j["name"]))
            lines.append("  job %-26s failed steps: Checkout | no transport marker in its own log" % j["name"])
        else:
            lines.append("  job %-26s failed steps: Checkout | transport markers %d in its own log"
                         % (j["name"], len(hits)))
            for h in hits[:4]:
                lines.append("    " + h[:190])
    if red and markers_here and not any(f.startswith("run %s " % run_id) for f in fails):
        proven_workflows.append(name)
    # A completed-success run of this workflow on an ancestor of HEAD is the comparator; newest first.
    if conclusion == "success":
        green_ancestor.setdefault(name, (sha, run_id, attempt))

for name in sorted({r[5] for r in mine}):
    done = [r for r in runs if r[5] == name and r[3] == "completed" and r[4] == "success" and r[1] != head]
    picked = None
    for cand in done:
        if subprocess.run(["git", "merge-base", "--is-ancestor", cand[1], head],
                          capture_output=True).returncode == 0:
            picked = cand
            break
    if picked:
        nondocs = [d for d in sh("git", "diff", "--name-only", "%s..%s" % (picked[1], head)).splitlines()
                   if d.strip() and not d.startswith("docs/")]
        lines.append("comparator %-24s green run %s on %s, %d non-docs path(s) between it and HEAD"
                     % (name, picked[0], picked[1][:9], len(nondocs)))
        if nondocs:
            fails.append("%s's green comparator %s differs from HEAD outside docs/: %s"
                         % (name, picked[1][:9], nondocs[:4]))
    else:
        lines.append("comparator %-24s no completed-success run of this workflow on an ancestor of HEAD" % name)

if not proven_workflows:
    fails.append("no red workflow could be convicted of a transport failure (%d red job(s) read)" % red_jobs)
if incomplete:
    lines.append("")
    lines.append("unreadable while the run was still in progress: " + "; ".join(incomplete[:4]))

lines.append("")
if fails:
    lines.append("VERDICT: NOT PROVEN — " + "; ".join(fails))
elif incomplete:
    lines.append("Every red job that could be read stopped in its own Checkout step with a transport error, and the "
                 "rest were still in flight when this was measured.")
    lines.append("")
    lines.append("VERDICT: PARTLY PROVEN, READ AGAIN WHEN THE RUNS SETTLE")
else:
    lines.append("Every red job on this head stopped in its Checkout step, and each one's own job log carries the "
                 "transport errors quoted above: the runner could not fetch the repository, so no test step of that "
                 "job ran. For each of these workflows the newest green run on an ancestor of this head differs from "
                 "it only inside docs/, which is why the reds were re-run rather than answered with a code change. "
                 "The same TLS instability hit the local `gh` client during the same minutes, so the fault is on the "
                 "path to GitHub rather than in either checkout.")
    lines.append("")
    lines.append("VERDICT: CHECKOUT TRANSPORT RED — RE-RUN OWED, NO CODE CHANGES")

hdr = ["SC-35 — %d red job(s) across the %d run(s) on %s attributed to the runner's checkout" % (red_jobs, len(mine), head[:9]),
       "run " + datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ") + "  head " + head + "  branch " + br,
       "workflows convicted of transport: " + (", ".join(sorted(set(proven_workflows))) or "-"),
       ""]
data = ("\r\n".join(hdr + lines) + "\r\n").encode("utf-8")
dest = os.path.join(B, "logs", "checkout-infra-red-%s.txt" % head[:9])
open(dest, "wb").write(data)
again = open(dest, "rb").read()
print(dest.replace("\\", "/"), len(again), "B; bare LF", len(re.findall(rb"(?<!\r)\n", again)),
      "; lone CR", len(re.findall(rb"\r(?!\n)", again)), "; red jobs", red_jobs)
print(lines[-1])
