# -*- coding: utf-8 -*-
"""Poll PR #2526's head census until every GitHub Actions row is completed, then name the numbers.

The row-61 unit's own watcher, written as a clone of `poll-ci-row60.py` rather than a sed of it, so its identity
cannot be confused with the #2524 cycle it is modelled on. It keeps the lessons that file documents: on
`GET /commits/<sha>/check-runs` the `app` field is an object, so a naive comparison yields an empty job list and an
empty list would read as "nothing open, done"; and a row whose completed steps differ from its declared steps is not
green, it is unread. This refuses to conclude until all seven expected job names are present, and it prints its own
unit name on every line.

It measures nothing about the PR and grants nothing. `merge-row61.py` is the gate; this is only the waiting in front
of it, so that the gate reads a census of completed rows rather than a partial one.
"""
import json
import subprocess
import sys
import time

SLUG = "consttruction-pm/consttruction-pm-platform"
UNIT = "row61"
SHA = sys.argv[1] if len(sys.argv) > 1 else ""
if len(SHA) != 40:
    raise SystemExit("usage: poll-ci-row61.py <40-char head sha> [deadline_s]")
PAY = "recent account payments have failed"
DEADLINE = time.time() + float(sys.argv[2] if len(sys.argv) > 2 else 2400)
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
polls = 0
while time.time() < DEADLINE:
    polls += 1
    rs, err = rows()
    if rs is None:
        print("%s poll %d gh-flap %s" % (UNIT, polls, err), flush=True)
        time.sleep(40)
        continue
    js = jobs(rs)
    names = set(j["name"] for j in js)
    if not js or not EXPECTED.issubset(names):
        print("%s poll %d not-read: %d actions rows of %d, missing %s" % (
            UNIT, polls, len(js), len(rs), sorted(EXPECTED - names)), flush=True)
        time.sleep(45)
        continue
    inc = [j for j in js if j["status"] != "completed"]
    red = [j for j in js if j["status"] == "completed" and (j["conclusion"] or "") not in
           ("success", "skipped", "neutral", "action_required")]
    part = [j for j in js if j["status"] == "completed" and j["declared"] is not None
            and j["completed"] is not None and j["declared"] != j["completed"]]
    pay = [j for j in js if j["pay"]]
    line = "%s poll %d actions %d open %d red %d partial %d pay %d :: %s" % (
        UNIT, polls, len(js), len(inc), len(red), len(part), len(pay),
        ", ".join("%s %s %s/%s" % (j["name"][:16], (j["conclusion"] or j["status"])[:9], j["completed"],
                                   j["declared"]) for j in js))
    if line != last:
        print(line, flush=True)
        last = line
    if pay:
        print("%s STOP payment annotation on %s" % (UNIT, [j["name"] for j in pay]), flush=True)
        raise SystemExit(3)
    if red:
        print("%s STOP red rows %s" % (UNIT, [(j["name"], j["conclusion"]) for j in red]), flush=True)
        raise SystemExit(4)
    if not inc:
        if part:
            print("%s STOP all rows completed but steps differ from declared: %s" % (
                UNIT, [(j["name"], j["completed"], j["declared"]) for j in part]), flush=True)
            raise SystemExit(5)
        print("%s DONE every GitHub Actions row completed, conclusions not red, no payment annotation; steps "
              "not read here (%d/%d rows returned a step pair)" % (
                  UNIT, len([j for j in js if j["declared"] is not None]), len(js)), flush=True)
        raise SystemExit(0)
    time.sleep(45)
print("%s STOP deadline reached with rows still open after %d polls" % (UNIT, polls), flush=True)
raise SystemExit(2)
