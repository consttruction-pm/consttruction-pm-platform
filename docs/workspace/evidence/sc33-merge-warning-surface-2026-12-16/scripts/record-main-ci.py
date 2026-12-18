"""Read what GitHub ran on a main commit, and separate a red this unit caused from a red main already had.

The squash of #2487 landed on main at 2026-12-17T20:44Z. Four of the five workflows that ran there answered success and
one answered failure, so the honest question is not "is main green" but "did the landing change anything". This recorder
answers that from two routes:

  - every workflow run whose headSha is the watched main commit, with its event and conclusion;
  - the recent history of the failing workflow on its own, so a red that predates the landing is named as pre-existing
    rather than inherited as damage.

A red is only attributed to this unit when the same workflow was succeeding on the commit the merge sat on top of. That
comparison is printed, not assumed, and if either side cannot be read the record says UNREADABLE and keeps the claim out.

Usage: python record-main-ci.py --repo <slug> --head <main-sha> --base <its-parent> [--workflow <name>] [--limit 8]
Exit 0 when every run for the head answered; 4 when one did not; 2 when the head could not be read at all.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import time

DEFAULT_REPO = "consttruction-pm/consttruction-pm-platform"
DEFAULT_WORKFLOW = "Deploy CUBI Web to GitHub Pages"


def gh(*args, tries=4):
    run = None
    for attempt in range(tries):
        run = subprocess.run(["gh"] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
        if run.returncode == 0:
            return True, (run.stdout or "").strip()
        time.sleep(6 + 4 * attempt)
    return False, ((run.stdout or "") + "\n" + (run.stderr or "")).strip()


def runs_for(repo, sha):
    ok, out = gh("run", "list", "--repo", repo, "--commit", sha,
                 "--json", "databaseId,headSha,workflowName,event,status,conclusion,createdAt")
    if not ok:
        return None, out[:200].replace("\n", " ")
    try:
        rows = json.loads(out)
    except ValueError:
        return None, "run list returned unparsable json"
    mine = [r for r in rows if r.get("headSha") == sha]
    return mine, ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--head", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--workflow", default=DEFAULT_WORKFLOW)
    ap.add_argument("--limit", type=int, default=8)
    a = ap.parse_args()
    if len(a.head) != 40 or len(a.base) != 40:
        print("ABORT both --head and --base must be full 40-char shas, so each row names the commit it measured")
        return 2
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print("SC-33: what GitHub ran on the merge commit, and whether the failing workflow predates the merge.")
    print("Head %s | read %s | repo %s | Python %s" % (a.head[:9], now, a.repo, sys.version.split()[0]))
    print("Ran: %s -X utf8 %s --head %s --base %s --workflow '%s' --limit %d"
          % (sys.executable, os.path.abspath(__file__), a.head, a.base, a.workflow, a.limit))
    print("")
    head_runs, err = runs_for(a.repo, a.head)
    if head_runs is None:
        print("ABORT could not read the runs for %s: %s" % (a.head[:9], err))
        return 2
    if not head_runs:
        print("ABORT no run carries headSha %s, so nothing can be claimed about it" % a.head[:9])
        return 2
    print("== runs whose headSha is %s (the merge commit)" % a.head[:9])
    unanswered, red = [], []
    for r in sorted(head_runs, key=lambda x: x.get("workflowName") or ""):
        print("  %-42s run %s %s event %-12s %s/%s"
              % (r.get("workflowName"), r.get("databaseId"), r.get("createdAt"), r.get("event"),
                 r.get("status"), r.get("conclusion")))
        if r.get("status") != "completed":
            unanswered.append(r.get("workflowName"))
        elif (r.get("conclusion") or "").lower() not in ("success", "skipped"):
            red.append(r.get("workflowName"))
    print("")
    print("== the same runs for %s (the commit the merge sat on top of)" % a.base[:9])
    base_runs, berr = runs_for(a.repo, a.base)
    if base_runs is None:
        print("  UNREADABLE %s — no attribution claim is made below" % berr)
    else:
        for r in sorted(base_runs, key=lambda x: x.get("workflowName") or ""):
            print("  %-42s run %s %s/%s"
                  % (r.get("workflowName"), r.get("databaseId"), r.get("status"), r.get("conclusion")))
    print("")
    print("== recent history of %s on main" % a.workflow)
    ok, out = gh("run", "list", "--repo", a.repo, "--workflow", a.workflow, "--limit", str(a.limit),
                 "--json", "databaseId,headSha,event,status,conclusion,createdAt")
    history = []
    if ok:
        try:
            history = json.loads(out)
        except ValueError:
            ok = False
    if not ok or not history:
        print("  UNREADABLE — no pre-existing claim is made")
    else:
        for r in history:
            print("  %s run %s %s head %s %s/%s"
                  % (r.get("createdAt"), r.get("databaseId"), r.get("event"), (r.get("headSha") or "")[:9],
                     r.get("status"), r.get("conclusion")))
        fails = sum(1 for r in history if (r.get("conclusion") or "").lower() == "failure")
        print("  of the last %d runs of this workflow, %d concluded failure" % (len(history), fails))
        if base_runs is not None:
            base_same = [r for r in base_runs if (r.get("workflowName") or "") == a.workflow]
            for r in base_same:
                same = (r.get("conclusion") or "").lower() == "failure"
                print("  attribution: this workflow was %s on %s, so the red on %s is %s"
                      % ("already failing" if same else "success", a.base[:9], a.head[:9],
                         "pre-existing on main, not introduced by the merge" if same
                         else "NEW to the merge commit and must be treated as this unit's"))
    print("")
    if unanswered:
        print("VERDICT: MAIN CI INCOMPLETE — still running: %s" % ", ".join(str(x) for x in unanswered))
        return 4
    if red:
        print("VERDICT: MAIN CI READ ON %s WITH %d NON-SUCCESS RUN(S): %s"
              % (a.head[:9], len(red), ", ".join(str(x) for x in red)))
        return 4
    print("VERDICT: MAIN CI READ ON %s — every discovered run answered success" % a.head[:9])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
