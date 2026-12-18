"""Poll the GitHub-hosted matrix on the pushed SC-33 head until every run answers, then print the per-job verdicts.

Why a file and not a one-liner: the operator is told to wait for *all* checks on the new HEAD, and a shell loop typed
into a tool call dies at the background command cap mid-run and looks like a green. This watcher prints its own
deadline instead: if it runs out of time it says POLL_LIMIT and states that the runs may still be in flight, which is a
different claim from "done". Every number it prints comes from `gh` at that moment; nothing is inferred from the
previous run on an earlier sha.
"""
import datetime
import json
import subprocess
import sys
import time

REPO = "consttruction-pm/consttruction-pm-platform"
RUNS = {"ConstructionPM CI": "50134552296", "ConstructionPM Web CI": "50134552517", "Client Typecheck": "50134552454"}
HEAD = "d35871649"
LIMIT_S = int(sys.argv[1]) if len(sys.argv) > 1 else 1680
POLL_S = 60
PR = "2487"


def gh(*args):
    """gh with the retries this host needs; returns (ok, text)."""
    for attempt in range(4):
        run = subprocess.run(["gh"] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
        if run.returncode == 0:
            return True, (run.stdout or "").strip()
        time.sleep(6 + 4 * attempt)
    return False, ((run.stdout or "") + "\n" + (run.stderr or "")).strip()


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main():
    started = time.time()
    print("watch-ci %s head %s, polling every %ds for at most %ds." % (stamp(), HEAD, POLL_S, LIMIT_S), flush=True)
    print("runs: " + ", ".join("%s=%s" % (k, v) for k, v in RUNS.items()), flush=True)
    last = ""
    while time.time() - started < LIMIT_S:
        states, pending, detail = [], 0, []
        for name, rid in RUNS.items():
            ok, out = gh("run", "view", rid, "--repo", REPO, "--json", "status,conclusion,jobs")
            if not ok:
                pending += 1
                states.append("%s=unreadable" % name)
                continue
            try:
                data = json.loads(out)
            except ValueError:
                pending += 1
                states.append("%s=unparsable" % name)
                continue
            states.append("%s=%s/%s" % (name, data.get("status"), data.get("conclusion")))
            if data.get("status") != "completed":
                pending += 1
            for job in data.get("jobs") or []:
                if job.get("status") == "completed":
                    detail.append("    job %-32s %s" % (job.get("name"), job.get("conclusion")))
        okc, checks = gh("pr", "checks", PR, "--repo", REPO)
        tally = ""
        if okc:
            rows = [l for l in checks.splitlines() if l.strip()]
            pass_n = sum(1 for l in rows if "\tpass\t" in l or l.startswith("pass\t"))
            fail_n = sum(1 for l in rows if "\tfail\t" in l)
            pend_n = sum(1 for l in rows if "\tpending\t" in l or "\trunning\t" in l)
            tally = " | pr checks pass=%d fail=%d pending=%d total=%d" % (pass_n, fail_n, pend_n, len(rows))
        else:
            tally = " | pr checks unreadable"
            pending += 1
        line = "%s +%-4d %s%s" % (stamp(), int(time.time() - started), " ".join(states), tally)
        if line != last:
            print(line, flush=True)
            last = line
        if pending == 0:
            print("== per-job conclusions, read from the runs at head %s" % HEAD, flush=True)
            for d in sorted(set(detail)):
                print(d, flush=True)
            if okc:
                print("== gh pr checks %s" % PR, flush=True)
                print(checks, flush=True)
            print("VERDICT: CI WATCH COMPLETE ON %s" % HEAD, flush=True)
            return 0
        time.sleep(POLL_S)
    print("POLL_LIMIT reached after %ds — the runs may still be in flight; this is NOT a verdict." % int(time.time() - started),
          flush=True)
    return 3


if __name__ == "__main__":
    sys.exit(main())
