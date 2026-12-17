"""SC-33 — CI census on a pushed head, written from the API responses rather than from a bucket.

Why an instrument: the sentence "the legs have no steps" has to be re-measurable on every head this branch lands on,
and the two API shapes disagree in a way that is easy to misreport. `GET /commits/{sha}/check-runs` shows eight failed
check-runs whose `details_url` points at a job id that `GET /actions/runs/{run}/jobs/{id}` answers 404 for — those ids
are check-run ids, not job ids. The step count only exists on the run's job list, and that list is reachable by run id.
So this reads the run objects, then each run's jobs, then prints the counts; the census is the number of jobs with
`steps == 0`, not an inference from how fast they failed.
"""
import json
import pathlib
import re
import subprocess
import sys
import time

REPO = "consttruction-pm/consttruction-pm-platform"

# Steps that belong to the runner preparing an environment. A job whose *only* failed step is one of these never read a
# file of the branch, so its red is not a verdict about the code. `Run test suite` is deliberately absent: that step is
# where a real product red appears, and a step that merely mentions "test" in its name (installing dependencies) is
# decided by the set, not by substring matching.
PRE_TEST_STEPS = {"Set up job", "Initialize containers", "Checkout", "Set up Python", "Node.js",
                  "Install package and test dependencies", "Stop containers", "Complete job"}


def classify_reds(job_rows):
    """[(job name, [failed step names], pre_test_only)] for every failed job, judged by step name and step order.

    `pre_test_only` is True only when every failed step is a preparation step *and* no step at or after the first
    `Run test suite` failed. A job that failed both in preparation and in the suite is a code red, because the suite ran.
    """
    out = []
    for j in job_rows:
        if j.get("conclusion") != "failure":
            continue
        steps = j.get("steps") or []
        failed = [s.get("name") for s in steps if s.get("conclusion") == "failure"]
        if not failed:
            # A failed job whose step list shows no failed step: the runner died outside the step list, so the census
            # cannot say which kind of red this is. Naming it unknown is the only honest option.
            out.append((j.get("name"), [], None))
            continue
        suite = [s.get("name") for s in steps if s.get("name") in ("Run test suite", "Run tests", "pytest")]
        ran_suite = bool(suite) and any((s.get("conclusion") or "") in ("failure", "success")
                                         for s in steps if s.get("name") in suite)
        pre_only = all(f in PRE_TEST_STEPS for f in failed) and not ran_suite
        out.append((j.get("name"), failed, pre_only))
    return out


def api(path, tries=3):
    """One gh read, retried. A TLS handshake timeout on this host is routine, and a census that gave up on the first
    flap would report `rc=1` for a reason that has nothing to do with the branch."""
    last = None
    for n in range(tries):
        r = subprocess.run(["gh", "api", path, "--jq", "."], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=240)
        if r.returncode:
            last = r.stderr.strip().splitlines()[:1]
        else:
            try:
                return json.loads(r.stdout), None
            except ValueError as e:
                last = [str(e)]
        if n + 1 < tries:
            time.sleep(5)
    return None, last


def main():
    sha = sys.argv[1]
    out = pathlib.Path(sys.argv[2])
    # This tool's second argument is an output path, and the stage hint used to call it `<token>`. A record named after
    # a live credential is both a secret on disk and a file nobody would stage, so the tool refuses the shape instead of
    # writing it.
    if re.search(r"^(gh[pousr]_[A-Za-z0-9_]{20,}|.*token.*)$", out.name, re.I):
        raise SystemExit("ABORT %r looks like a credential, not an output path: usage is "
                         "ci-census-sc33.py <sha> <out.txt> [pr]" % out.name)
    pr = sys.argv[3] if len(sys.argv) > 3 else None
    # The header names the unit this record is evidence for. It hard-coded "SC-33", so the census taken for PR #2480 read
    # like another line's measurement — a record whose first word is wrong is a record a reader has to distrust entirely.
    # refresh-2487-body.py searches for "SC-33 CI census on the pushed head", which is why that stays the default.
    label = sys.argv[sys.argv.index("--label") + 1] if "--label" in sys.argv else "SC-33"
    lines = ["%s CI census on the pushed head %s, %s." % (label, sha,
               time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), ""]
    if pr:
        r = subprocess.run(["gh", "pr", "checks", pr, "--repo", REPO], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        lines.append("== gh pr checks %s (name / bucket / duration)" % pr)
        lines += ["  " + l for l in (r.stdout or "").strip().splitlines()]
        lines.append("")
    cr, err = api("repos/%s/commits/%s/check-runs" % (REPO, sha))
    errors = []
    runs = {}
    if cr:
        lines.append("== %d check-runs on this head" % len(cr.get("check_runs", [])))
        for c in cr.get("check_runs", []):
            det = c.get("details_url") or ""
            m = re.search(r"/runs/(\d+)/", det)
            rid = m.group(1) if m else ""
            runs.setdefault(rid, []).append(c["name"])
            lines.append("  %-26s %s/%s started=%s completed=%s details_run=%s"
                         % (c["name"], c["status"], c.get("conclusion"), c.get("started_at"),
                            c.get("completed_at"), rid or "?"))
        lines.append("")
    else:
        lines.append("check-runs unreadable: %s" % err)
        errors.append("check-runs")
    zero = nonzero = 0
    all_jobs = []
    lines.append("== steps per job, read from each run's job list (not from the check-run id, which 404s)")
    for rid in sorted(r for r in runs if r):
        jobs, jerr = api("repos/%s/actions/runs/%s/jobs" % (REPO, rid))
        if jobs is None:
            lines.append("  run %s -> unreadable %s" % (rid, jerr))
            errors.append("jobs of run %s" % rid)
            continue
        run_meta, _ = api("repos/%s/actions/runs/%s" % (REPO, rid))
        rname = (run_meta or {}).get("name", "?")
        for j in jobs.get("jobs", []):
            all_jobs.append(j)
            n = len(j.get("steps") or [])
            if n == 0:
                zero += 1
            else:
                nonzero += 1
            lines.append("  run %s (%s) | %-26s | steps=%d | %s | started=%s completed=%s"
                         % (rid, rname, j["name"], n, j.get("conclusion"), j.get("started_at"), j.get("completed_at")))
    lines.append("")
    # The closing sentences are derived from the two counts, not copied from an earlier record. A parked note used to end
    # with "a job with no steps ran no command of this branch" on a head where zero jobs had no steps, which read as a
    # justified infrastructure bucket for a shape this head never showed.
    reds = classify_reds(all_jobs)
    pre_only = [r for r in reds if r[2] is True]
    reached = [r for r in reds if r[2] is not True]
    if not zero and not nonzero:
        # An empty census is not a mixed census. Reading zero jobs (all check-runs 404, or a head with no Actions run at
        # all) used to fall through to "both shapes appear on this head", which is a sentence about rows that do not exist.
        errors.append("no job rows were read")
        lines.append("== so: 0 jobs with zero steps, 0 with steps — no job rows were read at all, so nothing below is a "
                     "measurement of this head.")
    else:
        lines.append("== so: %d jobs with zero steps, %d with steps." % (zero, nonzero))
        if nonzero and not zero and reds and not reached:
            # "Every job has steps, so a red is about the code" was written before the step *names* were read. A job that
            # fails while the runner pulls its service container has steps and never executes a command of this branch,
            # so the blanket sentence would have Excused nothing and Condemned the head for a registry limit.
            lines.append("   Every job of this workflow has steps, so Actions started commands for this head — but every red")
            lines.append("   died in a runner-preparation step that precedes the test suite, which is an environment failure")
            lines.append("   and not a verdict about this branch's code. The step names are listed in the attribution below.")
        elif nonzero and not zero:
            lines.append("   Every job of this workflow has steps, so Actions executed commands for this head; a red in one of")
            lines.append("   them is a verdict about the code, and no leg's result here can be excused as infrastructure.")
        elif zero and not nonzero:
            lines.append("   Not one job got a step, so the workflow failed before it could run a command of this branch, which")
            lines.append("   is why that bucket is infrastructure rather than a verdict about the code.")
        else:
            lines.append("   Both shapes appear on this head, so a job with zero steps is infrastructure and a job with steps is")
            lines.append("   a real verdict; each check has to be read against its own row above.")
    if reds:
        lines.append("")
        lines.append("== red attribution: which step of each failed job actually failed")
        for name, failed, p_only in reds:
            if p_only is None:
                tag = "the job's own step list shows no failed step, so this census cannot classify the red"
            elif p_only:
                tag = "preparation only; no step at or after the suite failed, so no file of this branch was tested"
            else:
                tag = "the suite itself is among the failed steps, so this is a verdict about the code"
            lines.append("  %-28s failed step(s) %s :: %s" % (name, ", ".join(failed) or "(none listed)", tag))
        unknown = [r for r in reds if r[2] is None]
        lines.append("  classification: %d red job(s) preparation-only, %d red job(s) that reached the suite, %d that the "
                     "step list leaves unclassifiable. Only the first bucket excuses anything, and an unclassifiable red "
                     "sits with the code reds rather than with the environment."
                     % (len(pre_only), len([r for r in reds if r[2] is False]), len(unknown)))
    lines.append("   The instrument is committed in this bundle as `scripts/ci-census.py`, so the next head reads it the")
    lines.append("   same way and prints its own counts rather than this run's wording.")
    lines.append("")
    st, serr = api("repos/%s/commits/%s/status" % (REPO, sha))
    lines.append("== commit statuses (a separate API from check-runs; the Vercel refusal appears only here)")
    if st:
        for s in st.get("statuses", []):
            lines.append("  %s: %s — %s" % (s.get("context"), s.get("state"), s.get("description")))
        if not st.get("statuses"):
            lines.append("  (no statuses)")
    else:
        lines.append("  unreadable: %s" % serr)
        errors.append("commit statuses")
    # rc is the readability of this record, not a judgement about the branch: 0 only when every API read above answered.
    # It used to be a hardcoded 0 in a dead ternary, so a record written after three 404s still looked like a clean census.
    rc = 1 if errors else 0
    if errors:
        lines.append("")
        lines.append("== unreadable reads: %s, so this record cannot be cited as a complete census." % "; ".join(errors))
    verdict = "CENSUS rc=%d jobs_zero_steps=%d jobs_with_steps=%d" % (rc, zero, nonzero)
    lines.append("")
    lines.append("== %s" % verdict)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    raw = out.read_bytes()
    print("WROTE %s (%d B, CR %d, NUL %d)" % (out, len(raw), raw.count(b"\r"), raw.count(b"\0")))
    print(verdict)
    return rc


def selftest():
    """Judge planted job rows so the classifier cannot be quoted for states it never saw.

    The dangerous state is 7: `Install package and test dependencies` mentions the suite in its name, so a substring
    test would call it a code red and an environment failure would be blamed on the branch.
    """
    def job(name, steps, concl="failure"):
        return {"name": name, "conclusion": concl, "steps": [{"name": n, "conclusion": c} for n, c in steps]}

    suite = "Run test suite"
    cases = [
        ("preparation only (containers)", [job("test (3.11)", [("Initialize containers", "failure"), (suite, None)])], 1, 0),
        ("suite itself failed", [job("test (3.12)", [(suite, "failure")])], 0, 1),
        ("containers then suite", [job("t", [("Initialize containers", "failure"), (suite, "failure")])], 0, 1),
        ("no failed step listed", [job("t", [("Set up job", None)])], 0, 1),
        ("green jobs are not reds", [job("t", [(suite, "success")], "success")], 0, 0),
        ("checkout red", [job("t", [("Checkout", "failure")])], 1, 0),
        ("dependency install names the suite", [job("t", [("Install package and test dependencies", "failure")])], 1, 0),
        ("no steps at all", [{"name": "t", "conclusion": "failure", "steps": []}], 0, 1),
        ("mixed jobs", [job("a", [("Initialize containers", "failure")]), job("b", [(suite, "failure")]),
                        job("c", [(suite, "success")], "success")], 1, 1),
    ]
    bad = 0
    for label, rows, want_pre, want_reach in cases:
        reds = classify_reds(rows)
        got_pre = len([r for r in reds if r[2] is True])
        got_reach = len([r for r in reds if r[2] is not True])
        ok = (got_pre, got_reach) == (want_pre, want_reach)
        if not ok:
            bad += 1
        print("  %-38s pre %d reach %d (want %d/%d) %s"
              % (label, got_pre, got_reach, want_pre, want_reach, "ok" if ok else "MISJUDGED"))
    print("selftest states: %d, problems: %d" % (len(cases), bad))
    print("VERDICT: %s" % ("RED CLASSIFIER JUDGES EVERY PLANTED STATE" if not bad else "RED CLASSIFIER NEEDS REPAIR"))
    return 0 if not bad else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(main())
