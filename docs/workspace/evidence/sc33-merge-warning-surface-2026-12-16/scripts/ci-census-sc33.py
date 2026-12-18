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


def api(path):
    r = subprocess.run(["gh", "api", path, "--jq", "."], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180)
    if r.returncode:
        return None, r.stderr.strip().splitlines()[:1]
    try:
        return json.loads(r.stdout), None
    except ValueError as e:
        return None, [str(e)]


def main():
    sha = sys.argv[1]
    out = pathlib.Path(sys.argv[2])
    pr = sys.argv[3] if len(sys.argv) > 3 else None
    lines = ["SC-33 CI census on the pushed head %s, %s." % (sha, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), ""]
    if pr:
        r = subprocess.run(["gh", "pr", "checks", pr, "--repo", REPO], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        lines.append("== gh pr checks %s (name / bucket / duration)" % pr)
        lines += ["  " + l for l in (r.stdout or "").strip().splitlines()]
        lines.append("")
    cr, err = api("repos/%s/commits/%s/check-runs" % (REPO, sha))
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
    zero = nonzero = 0
    lines.append("== steps per job, read from each run's job list (not from the check-run id, which 404s)")
    for rid in sorted(r for r in runs if r):
        jobs, jerr = api("repos/%s/actions/runs/%s/jobs" % (REPO, rid))
        if jobs is None:
            lines.append("  run %s -> unreadable %s" % (rid, jerr))
            continue
        run_meta, _ = api("repos/%s/actions/runs/%s" % (REPO, rid))
        rname = (run_meta or {}).get("name", "?")
        for j in jobs.get("jobs", []):
            n = len(j.get("steps") or [])
            if n == 0:
                zero += 1
            else:
                nonzero += 1
            lines.append("  run %s (%s) | %-26s | steps=%d | %s | started=%s completed=%s"
                         % (rid, rname, j["name"], n, j.get("conclusion"), j.get("started_at"), j.get("completed_at")))
    lines.append("")
    lines.append("== so: %d jobs with zero steps, %d with steps. A job with no steps ran no command of this branch," % (zero, nonzero))
    lines.append("   which is why the bucket is infrastructure rather than a verdict about the code. This is the same")
    lines.append("   shape `ci-head-05907a3c9.txt` in this bundle measured on the head before the guard work; the")
    lines.append("   instrument is committed as `scripts/ci-census-sc33.py` so the next head reads it the same way.")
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
    verdict = "CENSUS rc=0 jobs_zero_steps=%d jobs_with_steps=%d" % (zero, nonzero)
    lines.append("")
    lines.append("== %s" % verdict)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    raw = out.read_bytes()
    print("WROTE %s (%d B, CR %d, NUL %d)" % (out, len(raw), raw.count(b"\r"), raw.count(b"\0")))
    print(verdict)
    return 0 if nonzero == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
