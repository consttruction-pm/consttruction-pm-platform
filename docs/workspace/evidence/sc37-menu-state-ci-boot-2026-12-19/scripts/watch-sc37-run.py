"""Poll SC-37's Actions witness run until it finishes, then park its gate lines and fetch its artifact.

Writes only into the scratch folder. Prints one line per state change so a stalled poll is visible, and keeps the
run's own words: the gate lines are the log's lines, selected by the markers the workflow prints, never retyped.

  py -3 -X utf8 -B watch-sc37-run.py <run id> <expect sha9> [ceiling_s]
"""
import json
import os
import pathlib
import subprocess
import sys
import time

REPO = "consttruction-pm/consttruction-pm-platform"
RUN = sys.argv[1]
EXPECT = sys.argv[2]
CEILING_S = int(sys.argv[3]) if len(sys.argv) > 3 else 1200
HERE = pathlib.Path(os.path.dirname(os.path.abspath(__file__)))
MARKERS = ("WITNESS_QUEUED", "NO_HARNESS_REQUESTED", "HARNESS_NOT_ON_TARGET", "CUBI_TESTED_CODE_SHA",
           "harness_exit", "verdict=", "VERDICT", "WITNESS_ACCEPTABLE", "E2E FAILED", "status passed",
           "status failed", "Error: ", "artifacts=")


def sh(*args):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr


last = None
t0 = time.time()
status = ""
while time.time() - t0 < CEILING_S:
    rc, out, err = sh("gh", "run", "view", RUN, "--repo", REPO, "--json", "status,conclusion,jobs")
    if rc != 0:
        print("POLL gh failed: %s" % err.strip()[:160], flush=True)
    else:
        d = json.loads(out or "{}")
        jobs = [(j["name"][:46], j["status"], j["conclusion"], len(j.get("steps") or [])) for j in d.get("jobs", [])]
        sig = json.dumps([d.get("status"), d.get("conclusion"), jobs])
        if sig != last:
            print("RUN %s %s" % (d.get("status"), d.get("conclusion")), flush=True)
            for j in jobs:
                print("  JOB %s | %s | %s | %d steps" % j, flush=True)
            last = sig
        status = d.get("status") or ""
        if status == "completed":
            break
    time.sleep(20)

if status != "completed":
    print("WATCH_LIMIT reached after %ds; the run may still be executing" % (time.time() - t0), flush=True)
    raise SystemExit(3)

rc, log, err = sh("gh", "run", "view", RUN, "--repo", REPO, "--log")
if rc != 0 or not log.strip():
    print("LOG_FETCH gh run view --log rc=%d stderr=%s" % (rc, err.strip()[:160]), flush=True)
    raise SystemExit(4)
(HERE / ("run-%s-full.log" % RUN)).write_text(log, encoding="utf-8", newline="")
lines = [l for l in log.splitlines() if any(m in l for m in MARKERS)]
(HERE / ("run-%s-gates.txt" % RUN)).write_text(
    "SC-37 witness run %s, gate lines selected from gh run view --log by the markers the workflow prints." % RUN
    + chr(10) + "Full transcript kept beside this file as run-%s-full.log (%d B)." % (RUN, len(log.encode("utf-8")))
    + chr(10) + chr(10) + chr(10).join(lines) + chr(10), encoding="utf-8", newline="")
print("GATE_LINES %d of %d log lines, parked in run-%s-gates.txt" % (len(lines), len(log.splitlines()), RUN),
      flush=True)
for l in lines[-14:]:
    print("  " + l[-150:], flush=True)

rc, arts, err = sh("gh", "run", "view", RUN, "--repo", REPO, "--json", "artifacts", "--jq",
                   "[.artifacts[] | {name, sizeInBytes}]")
print("ARTIFACTS %s" % (arts or err.strip()[:160]), flush=True)
dest = HERE / ("artifact-%s" % RUN)
dest.mkdir(exist_ok=True)
rc2, out2, err2 = sh("gh", "run", "download", RUN, "--repo", REPO, "--name",
                     "projects-scenario-menu-state-e2e.mjs-witness-ci-%s" % RUN, "-D", str(dest))
if rc2 != 0:
    print("DOWNLOAD refused: %s" % (err2 or out2).strip()[:200], flush=True)
    print("   list the names above and retry with the exact one; nothing here deletes anything", flush=True)
else:
    files = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
    print("DOWNLOADED %d files into %s" % (len(files), dest.name), flush=True)
    for f in files[:6]:
        print("  " + f, flush=True)
print("VERDICT_PENDING: judge the folder with docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs --expect=%s"
      % EXPECT, flush=True)
raise SystemExit(0)
