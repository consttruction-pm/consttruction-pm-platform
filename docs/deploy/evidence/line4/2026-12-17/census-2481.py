# -*- coding: utf-8 -*-
"""Line-4 census for #2481's head: every check-run completed, none but success/skipped.

The gate for this line has always been the check-run census, never a Vercel commit status, and never a
`conclusion` read in isolation: during the account outage jobs reported failure with zero steps, and the
distinguishing measurement was whether steps executed. So this instrument records, per check-run, the
status, conclusion, the annotations (payment sentence yes/no) and, where the check is an Actions job, how
many steps completed.

Reads retry, because this host's TLS to github.com flakes and a dropped read otherwise shows up as an
empty census - which is the vacuous-green direction this line has been bitten by twice.

Usage: py -3 census-2481.py [sha]
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

SLUG = "consttruction-pm/consttruction-pm-platform"
BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
REPO = r"C:/Users/SAAM FF/AppData/Local/cubi-l4-step53"
PAY = "recent account payments have failed"


def gh(*a, tries=4):
    last = ""
    for i in range(tries):
        p = subprocess.run(["gh", "api"] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
        if p.returncode == 0:
            return json.loads(p.stdout.decode("utf-8", "replace")), ""
        last = p.stderr.decode("utf-8", "replace")[-180:]
        time.sleep(8)
    return None, last


sha = sys.argv[1] if len(sys.argv) > 1 else subprocess.run(
    ["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True).stdout.decode().strip()
rec = {"instrument": "census-2481", "sha": sha,
       "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "errors": []}

data, err = gh("repos/%s/commits/%s/check-runs" % (SLUG, sha), "-X", "GET", "-f", "per_page=50")
if data is None:
    rec["errors"].append("check-runs: %s" % err)
    print(json.dumps(rec, indent=1)); sys.exit(2)
runs = data.get("check_runs", [])
rows = []
for x in runs:
    row = {"name": x["name"], "status": x["status"], "conclusion": x.get("conclusion"),
           "started": x.get("started_at"), "completed": x.get("completed_at"),
           "app": (x.get("app") or {}).get("name"), "url": x.get("html_url", "")[:110]}
    ann, aerr = gh("repos/%s/check-runs/%s/annotations" % (SLUG, x["id"]))
    if ann is None:
        rec["errors"].append("annotations %s: %s" % (x["name"], aerr))
        row["annotations"] = None
    else:
        row["annotations"] = len(ann)
        row["payment_note"] = any(PAY in (a.get("message") or "") for a in ann)
        row["annotation_sample"] = [(a.get("level"), (a.get("message") or "")[:90]) for a in ann][:2]
    jid = None
    if row["app"] == "GitHub Actions":
        # GitHub writes the job link as `/runs/<run>/job/<id>` - singular - and for an Actions check-run
        # the check-run id *is* the job id. The earlier reader looked for `/jobs/` and so never fired,
        # which reported every step count as "-" and made "steps executed" unreadable rather than false.
        det = x.get("details_url") or ""
        ext, _ = gh("repos/%s/check-runs/%s" % (SLUG, x["id"]))
        det = det or (ext or {}).get("details_url") or ""
        m = re.search(r"/job(?:s)?/(\d+)", det)
        jid = m.group(1) if m else str(x["id"])
        row["job_id_in_url"] = bool(m)
        row["job_id_is_check_run_id"] = jid == str(x["id"])
        run = re.search(r"/runs/(\d+)", det)
        row["run_id"] = run.group(1) if run else None
        jobs, jerr = gh("repos/%s/actions/jobs/%s" % (SLUG, jid))
        if jobs is None:
            rec["errors"].append("job %s: %s" % (jid, jerr))
        else:
            st = jobs.get("steps") or []
            row["steps_declared"] = len(st)
            row["steps_completed"] = sum(1 for s in st if s.get("completed_at"))
            row["steps_success"] = sum(1 for s in st if s.get("conclusion") == "success")
            row["job_url"] = jobs.get("html_url", "")[:110]
            row["job_started"], row["job_completed"] = jobs.get("started_at"), jobs.get("completed_at")
            try:
                row["job_seconds"] = int((time.mktime(time.strptime(
                    jobs["completed_at"], "%Y-%m-%dT%H:%M:%SZ")) - time.mktime(time.strptime(
                    jobs["started_at"], "%Y-%m-%dT%H:%M:%SZ"))))
            except (KeyError, ValueError, TypeError):
                row["job_seconds"] = None
    rows.append(row)

rec["check_runs"] = rows
rec["total"] = len(rows)
rec["in_progress"] = [r["name"] for r in rows if r["status"] != "completed"]
rec["not_success_or_skipped"] = [r["name"] for r in rows
                                 if r["status"] == "completed"
                                 and r["conclusion"] not in ("success", "skipped")]
rec["payment_rows"] = [r["name"] for r in rows if r.get("payment_note")]
act = [r for r in rows if r.get("app") == "GitHub Actions"]


def steps_of(rs):
    return sum(r.get("steps_completed") or 0 for r in rs if r.get("app") == "GitHub Actions")


rec["steps_executed"] = steps_of(rows)
rec["steps_declared_total"] = sum(r.get("steps_declared") or 0 for r in act)
rec["rows_with_step_counts"] = sum(1 for r in act if r.get("steps_declared"))
rec["job_id_equals_check_run_id"] = all(r.get("job_id_is_check_run_id") for r in act if r.get("job_id_in_url"))
rec["controls"] = {
    # "steps executed" is only a measurement if the same reader can report zero. Two synthetic rows - one
    # with declared-but-incomplete steps, one with none - must aggregate to what the outage looked like,
    # and the parser must accept the URL form GitHub actually writes (`/job/`, singular).
    "step_reader_reports_zero_for_a_zero_step_job": steps_of(
        [{"app": "GitHub Actions", "steps_completed": 0, "steps_declared": 9}]) == 0
        and steps_of([{"app": "GitHub Actions", "steps_completed": 4, "steps_declared": 9}]) == 4
        and steps_of(rows) > 0,
    "url_parser_accepts_the_singular_form": re.search(r"/job(?:s)?/(\d+)", "x/actions/runs/9/job/12")
                                          .group(1) == "12" and re.search(r"/job(?:s)?/(\d+)",
                                                                          "x/runs/9/jobs/13").group(1) == "13",
    "url_parser_rejects_a_vercel_link": re.search(r"/job(?:s)?/(\d+)", "https://vercel.com/github") is None,
    "annotation_reader_notices_the_payment_sentence": PAY in "recent account payments have failed" and
                                                     PAY not in "nothing unusual here",
}
rec["all_completed"] = not rec["in_progress"] and len(rows) > 0
rec["census_all_completed"] = rec["all_completed"]
rec["census_no_red"] = rec["all_completed"] and not rec["not_success_or_skipped"]
art = BASE / ("census-2481-%s-%d.json" % (sha[:9], int(time.time())))
art.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
for r in rows:
    print("%-24s %-10s %-9s steps %s/%s pay=%s ann=%s" % (
        r["name"][:24], r["status"], str(r["conclusion"]), r.get("steps_completed", "-"),
        r.get("steps_declared", "-"), r.get("payment_note"), r.get("annotations")))
print("total", rec["total"], "in_progress", rec["in_progress"], "red", rec["not_success_or_skipped"],
      "errors", len(rec["errors"]))
print("steps", rec["steps_executed"], "/", rec["steps_declared_total"], "in",
      rec["rows_with_step_counts"], "of", len(act), "Actions rows",
      "| controls", json.dumps(rec["controls"]))
print("census_all_completed", rec["census_all_completed"], "census_no_red", rec["census_no_red"])
print("WROTE", art)
sys.exit(0 if rec["census_no_red"] else 1)
