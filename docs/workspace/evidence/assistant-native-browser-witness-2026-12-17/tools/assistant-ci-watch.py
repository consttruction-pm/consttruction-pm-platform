"""Poll the assistant-witness pull request's CI on its exact head until every Actions check-run completes.

Prints one line per poll with progress and ETA, and a final rollup grouped by head sha so the
transcript cannot be confused with another head's numbers (the branch was force-free, but main moves).
Exit 0 when no check-run is still queued/in_progress and none of the Actions legs is red; exit 1 on a
red Actions leg; exit 2 if the deadline passes with something still pending. The two Vercel deployment
statuses are reported but do not decide the exit code: they are commit statuses, not check-runs, and
this repository's branch is unprotected.
"""
import json
import subprocess
import sys
import time

REPO = "consttruction-pm/consttruction-pm-platform"
PR = int(sys.argv[1]) if len(sys.argv) > 1 else 2513
DEADLINE = int(sys.argv[2]) if len(sys.argv) > 2 else 660
POLL = 40


def api(path):
    r = subprocess.run(["gh", "api", path, "--jq", "."], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        return None


start = time.time()
last = ""
while True:
    pr = api("repos/%s/pulls/%d" % (REPO, PR))
    if pr is None:
        print("poll failed: cannot read the pull request")
    else:
        head = pr["head"]["sha"]
        runs = api("repos/%s/commits/%s/check-runs?per_page=100" % (REPO, head)) or {}
        items = runs.get("check_runs", [])
        acts = [c for c in items if not c["name"].startswith("Vercel")]
        verc = [c for c in items if c["name"].startswith("Vercel")]
        st = api("repos/%s/commits/%s/status" % (REPO, head)) or {}
        statuses = st.get("statuses", [])
        done = [c for c in acts if c["status"] != "in_progress" and c["conclusion"] not in (None, "")]
        red = [c["name"] for c in acts if (c.get("conclusion") or "").lower() == "failure"]
        line = ("t=%4ds head=%s actions=%d/%d_done pending=%d red=%d | vercel_status=%s | %s"
                % (time.time() - start, head[:11], len(done), len(acts), len(acts) - len(done),
                   len(red), ",".join("%s:%s" % (s["context"].replace("Vercel - ", ""), s["state"])
                                      for s in statuses) or "none",
                   ",".join(sorted({c["name"] for c in acts if c["status"] == "in_progress"})
                            or ["-"])))
        if line != last:
            print(line, flush=True)
            last = line
        if acts and len(done) == len(acts):
            print("")
            print("FINAL head=%s" % head)
            for c in sorted(acts, key=lambda x: x["name"]):
                print("  %-34s %-10s %s" % (c["name"], c["conclusion"],
                                            (c.get("html_url") or "")[-60:]))
            for c in verc:
                print("  %-34s %-10s (check-run, informational)" % (c["name"], c["conclusion"]))
            for s in statuses:
                print("  %-40s %-8s %s" % (s["context"], s["state"],
                                           (s.get("description") or "")[:60]))
            print("ACTIONS=%s elapsed=%ds" % ("RED" if red else "GREEN", time.time() - start))
            raise SystemExit(1 if red else 0)
    if time.time() - start > DEADLINE:
        print("WATCH=DEADLINE elapsed=%ds still pending (re-run to continue watching)"
              % (time.time() - start), flush=True)
        raise SystemExit(2)
    time.sleep(POLL)
