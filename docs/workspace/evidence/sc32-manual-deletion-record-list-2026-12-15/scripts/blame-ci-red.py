"""Attribute the three red `test (3.x)` jobs on the carried head, and prove the attribution is not a guess.

Why an instrument rather than a sentence: the census can say *which step* failed, but only the job log says *why*, and a
red that dies while the runner pulls `postgres:16` must not be quoted as a verdict about this branch. So this fetches the
failed-log of each red job on the PR head and of the matching red on main's own push run of the carried commit, greps each
for the registry marker, and requires the two to agree before it calls the red pre-existing.

Refusals it enforces:
  - it never prints "environment" for a job whose failed step is the test suite;
  - it never prints "pre-existing" unless main's own run shows the same failed step *and* the same marker;
  - it records the run ids and the fetched sizes, so the transcript can be re-derived.

Run: py -X utf8 blame-ci-red-carried15.py            # live, writes ci-red-attribution-74aebc8c8.txt
     py -X utf8 blame-ci-red-carried15.py --selftest # planted states, no network
"""
import json
import pathlib
import subprocess
import sys
from datetime import datetime, timezone

REPO = "consttruction-pm/consttruction-pm-platform"
HEAD = "74aebc8c8"
MAIN_SHA = "70f900421"
HEAD_BRANCH = "line2/sc32-manual-deletion-record-list-2026-12-15"
OUT = pathlib.Path(__file__).with_name("ci-red-attribution-%s.txt" % HEAD)
MARKERS = ("429 Too Many Requests", "failed to authorize", "Docker pull failed")
SUITE_STEPS = ("Run test suite", "Run tests", "pytest")


def sh(args):
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=420)
    return r.returncode, r.stdout, r.stderr


def api(path):
    rc, out, err = sh(["gh", "api", path, "--jq", "."])
    if rc:
        return None, err.strip().splitlines()[:1]
    try:
        return json.loads(out), None
    except ValueError as e:
        return None, [str(e)]


def red_jobs(run_id):
    """[(job name, [failed steps], job_id)] for failed jobs of one run, by step name rather than by duration."""
    jobs, err = api("repos/%s/actions/runs/%s/jobs" % (REPO, run_id))
    if jobs is None:
        return None, err
    rows = []
    for j in jobs.get("jobs", []):
        if j.get("conclusion") != "failure":
            continue
        rows.append((j["name"], [s.get("name") for s in (j.get("steps") or []) if s.get("conclusion") == "failure"],
                     j.get("id")))
    return rows, None


def log_marker(job_id):
    """(marker found or None, bytes of the failed-log) — the reason has to come from the log, not from memory."""
    rc, out, err = sh(["gh", "run", "view", "--repo", REPO, "--job", str(job_id), "--log-failed"])
    text = out or ""
    hit = next((m for m in MARKERS if m in text), None)
    return hit, len(text.encode("utf-8")), (err or "").strip()[:120]


def run_for(sha, branch):
    """Run id of the `ConstructionPM CI` workflow for one sha.

    `?head_sha=` answers with an empty list on this repository (the same trap the check-runs API shows), so the query is
    by branch and the sha is filtered from the returned rows. Both attempts are recorded so a future reader knows which
    one produced the id.
    """
    direct, _ = api("repos/%s/actions/runs?head_sha=%s&per_page=20" % (REPO, sha))
    rows = (direct or {}).get("workflow_runs", [])
    source = "head_sha query"
    if not rows:
        by_branch, err = api("repos/%s/actions/runs?branch=%s&per_page=15" % (REPO, branch))
        if by_branch is None:
            return None, "both run queries failed: %s" % err
        rows = by_branch.get("workflow_runs", [])
        source = "branch query (head_sha query returned 0 rows)"
    for r in rows:
        if r.get("head_sha", "").startswith(sha) and r.get("name") == "ConstructionPM CI":
            return r.get("id"), source
    return None, "no ConstructionPM CI run for %s among %d rows read by %s" % (sha, len(rows), source)


def judge(rows, marker_by_step=None):
    """Classify a red job list without any network: (verdict, reasons)."""
    reasons = []
    verdicts = set()
    for name, failed, _jid in rows:
        if not failed:
            verdicts.add("unclassifiable")
            reasons.append("%s: the step list names no failed step" % name)
            continue
        if any(f in SUITE_STEPS for f in failed):
            verdicts.add("code")
            reasons.append("%s: the suite step itself failed (%s)" % (name, ", ".join(failed)))
        else:
            verdicts.add("environment")
            reasons.append("%s: only preparation steps failed (%s)" % (name, ", ".join(failed)))
    return ("/".join(sorted(verdicts)) if verdicts else "no reds"), reasons


def selftest():
    cases = [
        ([("test (3.11)", ["Initialize containers"], 1)], "environment"),
        ([("test (3.12)", ["Run test suite"], 2)], "code"),
        ([("test (3.13)", ["Install package and test dependencies"], 3)], "environment"),
        ([("a", ["Initialize containers"], 1), ("b", ["Run test suite"], 2)], "code/environment"),
        ([("c", [], 4)], "unclassifiable"),
        ([], "no reds"),
    ]
    bad = 0
    for rows, want in cases:
        got, _ = judge(rows)
        ok = got == want
        bad += 0 if ok else 1
        print("  %-46s got %-18s want %-18s %s" % (str(rows)[:46], got, want, "ok" if ok else "MISJUDGED"))
    print("selftest states: %d, problems: %d" % (len(cases), bad))
    print("VERDICT: %s" % ("RED ATTRIBUTOR JUDGES EVERY PLANTED STATE" if not bad else "RED ATTRIBUTOR NEEDS REPAIR"))
    return 0 if not bad else 1


def main():
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    L = ["#2480 CI red attribution on the carried head %s, %s." % (HEAD, now),
         "Three `test (3.x)` jobs are red on this head. The question is not whether they are red but whether they read a",
         "file of this branch, so the classification is taken from each job's failed *step*, and the reason from its log.",
         ""]
    rid, src = run_for(HEAD, HEAD_BRANCH)
    if rid is None:
        L.append("ABORT no run for the head: %s" % src)
        OUT.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
        print("\n".join(L))
        return 2
    rows, err = red_jobs(rid)
    if rows is None:
        L.append("ABORT jobs of run %s unreadable: %s" % (rid, err))
        OUT.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
        print("\n".join(L))
        return 2
    L.append("head run %s (discovered by %s), %d failed job(s)." % (rid, src, len(rows)))
    verdict, reasons = judge(rows)
    for r in reasons:
        L.append("  %s" % r)
    L.append("")
    L.append("== failed-log markers (fetched per job, size recorded so the fetch is provable)")
    head_markers = set()
    for name, failed, jid in rows:
        hit, size, serr = log_marker(jid)
        head_markers.add(hit)
        L.append("  %-14s job %s  log %6d B  marker: %s%s"
                 % (name, jid, size, hit or "none of %s" % "/".join(MARKERS),
                    "  gh-error: %s" % serr if serr else ""))
    L.append("")
    L.append("== the same workflow on main's own push of the carried commit %s" % MAIN_SHA)
    mid, merr = run_for(MAIN_SHA, "main")
    pre_existing = False
    if mid is None:
        L.append("  unreadable: %s — without main's own run nothing here can be called pre-existing." % merr)
    else:
        mrows, err = red_jobs(mid)
        if mrows is None:
            L.append("  jobs of run %s unreadable: %s" % (mid, err))
        elif not mrows:
            L.append("  run %s has no failed job, so main is green where this head is red: the red is NOT pre-existing." % mid)
        else:
            mverdict, mreasons = judge(mrows)
            L.append("  main run %s, %d failed job(s), classification %s." % (mid, len(mrows), mverdict))
            for r in mreasons:
                L.append("    %s" % r)
            mmarkers = set()
            for name, failed, jid in mrows:
                hit, size, _ = log_marker(jid)
                mmarkers.add(hit)
                L.append("    %-14s job %s  log %6d B  marker: %s" % (name, jid, size, hit or "none"))
            pre_existing = (mverdict == verdict and mmarkers == head_markers and None not in mmarkers)
            L.append("  same failed steps: %s | same marker: %s" % (mverdict == verdict, mmarkers == head_markers))
    L.append("")
    L.append("== verdict")
    L.append("classification of this head's red: %s." % verdict)
    if verdict == "environment" and pre_existing:
        L.append("VERDICT: CI RED IS ENVIRONMENT AND PRE-EXISTING ON MAIN — the runner could not pull its service image")
        L.append("(the marker above is a registry answer, not a compiler or a test result), and main's own push of the")
        L.append("carried commit fails the same step with the same marker. No file of this branch was reached.")
        L.append("The gate owes a green suite, so the head must be re-run (the next evidence push retriggers it); this")
        L.append("record does not substitute a green for the missing one.")
        rc = 0
    elif verdict == "environment":
        L.append("VERDICT: CI RED IS ENVIRONMENT ON THIS HEAD BUT NOT PROVEN PRE-EXISTING — main's run did not show the")
        L.append("same step and marker, so the excuse is only as strong as the step list.")
        rc = 1
    else:
        L.append("VERDICT: CI RED IS NOT EXCUSED — a red that reaches the suite, or that the step list cannot place, is a")
        L.append("verdict about the code and has to be answered with a repair or a blame record, not with this sentence.")
        rc = 1
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    raw = OUT.read_bytes()
    print("\n".join(L))
    print("WROTE %s (%d B, CR %d)" % (OUT, len(raw), raw.count(b"\r")))
    return rc


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(main())
