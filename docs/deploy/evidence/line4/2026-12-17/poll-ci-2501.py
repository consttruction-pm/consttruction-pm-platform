# -*- coding: utf-8 -*-
"""Poll the head's Actions rows until every one is completed, then name the numbers.

`merge-2501.py` refuses unless all eight check rows are completed with steps executed == steps declared and no
payment annotation, and the census inside it runs once. This is the waiting loop in front of that: it reads the
same REST endpoint, prints one flushed line per poll so a truncated run is still diagnosable, and exits as soon
as the census could pass or as soon as a row is genuinely red. It measures nothing about the PR itself.
"""
import json
import subprocess
import sys
import time

SLUG = "consttruction-pm/consttruction-pm-platform"
SHA = "b0f26ce1ad21a52174879c692a3b00d153d6d06e"
PAY = "recent account payments have failed"
DEADLINE = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 1500)
# The head's own census dispatches these seven jobs, so a poll that parsed fewer has not read the rows it
# claims to have read. Without this, the first version of this file called an empty list "done, nothing open"
# and reported a clean finish: on this endpoint `app` is an object, so `x["app"] != "GitHub Actions"` is true
# for every row and the job list was always empty. A poller that cannot be red is not a gate.
EXPECTED = {"test (3.11)", "test (3.12)", "test (3.13)", "typecheck (apps/web)", "typecheck (apps/desktop)",
            "typecheck (apps/mobile)", "typecheck (apps/client-sync)"}


def app_name(x):
    a = x.get("app")
    return (a.get("name") if isinstance(a, dict) else a) or ""


def rows():
    p = subprocess.run(["gh", "api", "repos/%s/commits/%s/check-runs" % (SLUG, SHA),
                        "-X", "GET", "-f", "per_page=50"], capture_output=True, stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        return None, p.stderr.decode("utf-8", "replace")[-140:]
    return json.loads(p.stdout.decode("utf-8", "replace")).get("check_runs", []), ""


def jobs(rs):
    out = []
    for x in rs:
        if app_name(x) != "GitHub Actions":
            continue
        d = x.get("output") or {}
        summ = (d.get("summary") or "") + (d.get("text") or "")
        out.append({"id": x.get("databaseId"), "name": x.get("name"), "status": x.get("status"),
                    "conclusion": x.get("conclusion"), "declared": d.get("declared_step_count"),
                    "completed": d.get("completed_step_count"),
                    "pay": PAY in summ or PAY in (d.get("title") or "")})
    return out


last = None
while time.time() < DEADLINE:
    rs, err = rows()
    if rs is None:
        print("poll gh-flap %s" % err, flush=True)
        time.sleep(40)
        continue
    js = jobs(rs)
    names = set(j["name"] for j in js)
    if not js or not EXPECTED.issubset(names):
        print("%s not-read: %d actions rows, missing %s" % (
            time.strftime("%H:%M:%SZ", time.gmtime()), len(js), sorted(EXPECTED - names)), flush=True)
        time.sleep(45)
        continue
    inc = [j for j in js if j["status"] != "completed"]
    red = [j for j in js if j["status"] == "completed" and (j["conclusion"] or "") not in
           ("success", "skipped", "neutral", "action_required")]
    part = [j for j in js if j["status"] == "completed" and j["declared"] is not None
            and j["completed"] is not None and j["declared"] != j["completed"]]
    pay = [j for j in js if j["pay"]]
    line = "%s actions %d open %d red %d partial %d pay %d :: %s" % (
        time.strftime("%H:%M:%SZ", time.gmtime()), len(js), len(inc), len(red), len(part), len(pay),
        ", ".join("%s %s %s/%s" % (j["name"][:16], (j["conclusion"] or j["status"])[:9], j["completed"],
                                   j["declared"]) for j in js))
    if line != last:
        print(line, flush=True)
        last = line
    if pay:
        print("STOP payment annotation on %s" % [j["name"] for j in pay], flush=True)
        raise SystemExit(3)
    if red:
        print("STOP red rows %s" % [(j["name"], j["conclusion"]) for j in red], flush=True)
        raise SystemExit(4)
    if not inc:
        if part:
            print("STOP all rows completed but steps differ from declared: %s"
                  % [(j["name"], j["completed"], j["declared"]) for j in part], flush=True)
            raise SystemExit(5)
        # This endpoint does not carry the per-job step counts under this path (they read None/None), so the
        # wording here names only what was actually read. The step-count claim belongs to `census-2481.py`,
        # which reads them and is what merge-2501.py gates on.
        print("DONE every GitHub Actions row completed, conclusions not red, no payment annotation; steps not "
              "read here (%d/%d rows returned a step pair)" % (
                  len([j for j in js if j["declared"] is not None]), len(js)), flush=True)
        raise SystemExit(0)
    time.sleep(45)
print("STOP deadline reached with rows still open", flush=True)
raise SystemExit(2)
