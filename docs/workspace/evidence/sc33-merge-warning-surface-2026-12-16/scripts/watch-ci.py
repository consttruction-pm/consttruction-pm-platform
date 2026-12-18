"""Poll the GitHub-hosted checks on one exact head until every run answers, and refuse to describe another sha's green.

Why a file and not a one-liner: the operator is told to wait for *all* checks on the new HEAD, and a shell loop typed
into a tool call dies at the background command cap mid-run and looks like a green. This watcher prints its own deadline
instead: if it runs out of time it says POLL_LIMIT and states that the runs may still be in flight, which is a different
claim from "done".

Why it discovers the runs instead of taking them as arguments: the first version hardcoded the three run ids of the
previous head, so running it after a push would have reported `d35871649`'s matrix as the new head's verdict — the exact
mistake the unit's own rule forbids ("a sha's green is never credited to another sha"). Now every run is read from
`gh run list --commit <head>`, and each run is dropped unless its own `headSha` is the 40-character sha passed in.

Three sources are tallied, because this host's GitHub reachability flaps between the GraphQL and REST routes:
  - the workflow runs discovered for the exact sha (REST `gh run list/view`) — the primary answer;
  - the commit statuses (REST `gh api .../commits/<head>/status`) — the only route that sees the Vercel rows;
  - `gh pr checks <pr>` (GraphQL) — quoted whole only when the PR's own headRefOid equals the watched head.
The third route exits non-zero *because* a check failed, which is an answer and not a transport flap: `gh pr checks`
returns 1 whenever the table has a failing row. The first shipped version sent that through the same retry helper as a
network failure, so a head carrying the account-wide Vercel reds printed `prchecks unreadable or bound to another head`
forever, never resolved, and died on its own deadline without a verdict — blind precisely where a report is needed. Now
the table is read with the exit code kept beside the rows: rows with a non-zero code are parsed and the code is printed,
and only a non-zero code with *no* rows counts as unreadable. The two cases are distinguished by what arrived, not by
the code, because a retry of the same failing table would just reproduce the same 1.
A source that cannot be read after the retries keeps the loop *outstanding* rather than being counted as green; the
watcher completes only when every source it consulted answered. An answered non-success is counted as *bad*, not as
outstanding, so a red head is reported at the moment it answers instead of after the deadline — otherwise a product
failure would be indistinguishable from an environment that never answered. Exit codes: 0 every answer was success,
4 every answer arrived but some were not success, 2 the head could not be pinned to any run, 3 the deadline passed with
answers still missing. The PR head is read GraphQL-first with a REST `pulls/<pr>` fallback, so a GraphQL flap no longer
blinds the checks-table binding permanently.

Usage:
  python watch-ci.py --head <full-40-sha> [--pr 2487] [--limit 2400] [--poll 60] [--probe] [--out <transcript>]
`--probe` does one discovery pass and prints what it found, without waiting — so the interface is verified before a
long background run is started on it. `--out` mirrors every line into an LF transcript beside the log, so the record
survives independently of whoever captured stdout.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import time

REPO = "consttruction-pm/consttruction-pm-platform"
OUT = None


def emit(line=""):
    print(line, flush=True)
    if OUT:
        with open(OUT, "a", encoding="utf-8", newline="\n") as f:
            f.write(line + "\n")


def gh(*args, tries=4):
    """gh with the retries this host needs; returns (ok, text)."""
    run = None
    for attempt in range(tries):
        run = subprocess.run(["gh"] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
        if run.returncode == 0:
            return True, (run.stdout or "").strip()
        time.sleep(6 + 4 * attempt)
    return False, ((run.stdout or "") + "\n" + (run.stderr or "")).strip()


def read_pr_checks(repo, pr, tries=3):
    """Return (rows, rc, note). Rows arrive even when the exit code says a check failed, so the code is kept, not obeyed."""
    last = ""
    rc = None
    for attempt in range(tries):
        run = subprocess.run(["gh", "pr", "checks", str(pr), "--repo", repo],
                             capture_output=True, text=True, encoding="utf-8", errors="replace")
        rc = run.returncode
        rows = [l for l in (run.stdout or "").splitlines() if l.strip()]
        if rc == 0 and rows:
            return rows, rc, "rc=0"
        if rows:
            # A failing table is data. Retrying it would re-read the same failures and call that a fix.
            return rows, rc, "rc=%d with rows (gh pr checks exits non-zero on a failing check)" % rc
        last = (run.stderr or "").strip()
        time.sleep(6 + 4 * attempt)
    return [], rc, "no rows after %d reads: %s" % (tries, last[:160].replace("\n", " "))


def tally_pr_checks(rows):
    """Split a gh pr checks table into counts and red names. Tab-delimited fields only: a link that contains the word
    `failure` must not be counted as a failing row, so the bucket is read from its own column rather than searched."""
    pass_n = fail_n = pend_n = 0
    reds = []
    for l in rows:
        cols = l.split("\t")
        bucket = cols[1] if len(cols) > 1 else ""
        if bucket == "pass":
            pass_n += 1
        elif bucket == "fail":
            fail_n += 1
            reds.append(cols[0])
        elif bucket in ("pending", "running"):
            pend_n += 1
    return pass_n, fail_n, pend_n, reds


def stamp():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def discover(repo, head):
    """Runs for this exact sha. A run whose headSha is not the requested sha is dropped and named."""
    ok, out = gh("run", "list", "--repo", repo, "--commit", head,
                 "--json", "databaseId,headSha,name,workflowName,status,conclusion,url")
    if not ok:
        return None, "run list failed: " + out[:200].replace("\n", " ")
    try:
        rows = json.loads(out)
    except ValueError:
        return None, "run list returned unparsable json"
    mine, foreign = [], []
    for r in rows:
        (mine if r.get("headSha") == head else foreign).append(r)
    if foreign:
        emit("  dropped %d run(s) whose headSha is not %s: %s"
             % (len(foreign), head[:9], ", ".join("%s@%s" % (x.get("workflowName"), (x.get("headSha") or "")[:9])
                                                 for x in foreign[:6])))
    return mine, ""


def pr_head_oid(repo, pr):
    """The PR's current head sha, GraphQL first, REST on a flap. Returns (sha, route, why)."""
    ok, out = gh("pr", "view", pr, "--repo", repo, "--json", "headRefOid,state")
    if ok:
        try:
            sha = (json.loads(out).get("headRefOid") or "").lower()
            if sha:
                return sha, "graphql pr view", ""
        except ValueError:
            pass
    ok2, out2 = gh("api", "repos/%s/pulls/%s" % (repo, pr), "--jq", ".head.sha")
    if ok2 and len(out2.strip()) == 40:
        return out2.strip().lower(), "rest pulls/<pr>", "graphql route failed"
    return "", "unreadable", (out if not ok else "")[:120].replace("\n", " ")


def commit_statuses(repo, head):
    """Commit statuses for the exact sha — the route that carries the Vercel rows. Returns (rows, err)."""
    ok, out = gh("api", "repos/%s/commits/%s/status" % (repo, head),
                 "--jq", '{"total":.total_count,"statuses":[.statuses[]|{context:.context,state:.state}]}')
    if not ok:
        return None, out[:160].replace("\n", " ")
    try:
        data = json.loads(out)
    except ValueError:
        return None, "status api returned unparsable json"
    return data.get("statuses") or [], ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--head", required=True)
    ap.add_argument("--pr", default="2487")
    ap.add_argument("--limit", type=int, default=2400)
    ap.add_argument("--poll", type=int, default=60)
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--out", help="mirror every line into this LF transcript")
    a = ap.parse_args()
    global OUT
    if a.out:
        OUT = os.path.abspath(a.out)
        if os.path.isfile(OUT):
            os.remove(OUT)
    if len(a.head) != 40 or any(c not in "0123456789abcdef" for c in a.head):
        emit("ABORT --head must be a full 40-char sha; a short one cannot be pinned to a run's headSha")
        return 2
    started = time.time()
    emit("watch-ci %s repo %s pr #%s head %s, polling every %ds for at most %ds."
         % (stamp(), a.repo, a.pr, a.head[:9], a.poll, a.limit))
    emit("Ran: %s -X utf8 %s --head %s --pr %s --limit %d --poll %d --out %s"
         % (sys.executable, os.path.abspath(__file__), a.head, a.pr, a.limit, a.poll, OUT or "-"))
    runs, why = discover(a.repo, a.head)
    if runs is None:
        emit("ABORT could not enumerate the runs for %s: %s" % (a.head[:9], why))
        return 2
    if not runs:
        emit("ABORT no run on GitHub carries headSha %s yet — the watcher cannot report a verdict for a head "
             "that has no runs" % a.head[:9])
        return 2
    pr_head, route, why2 = pr_head_oid(a.repo, a.pr)
    emit("== runs discovered for this sha: %s"
         % ", ".join("%s=%s" % (r.get("workflowName") or r.get("name"), r.get("databaseId")) for r in runs))
    emit("== pr #%s head sha %s via %s | %s%s"
         % (a.pr, pr_head[:9] or "?", route,
            "matches the watched head" if pr_head == a.head.lower()
            else "DOES NOT MATCH — the checks table would describe another head",
            "" if not why2 else " (graphql route failed, rest answered: %s)" % why2))
    if a.probe:
        for r in runs:
            emit("  probe: %-30s run %s %s/%s" % (r.get("workflowName"), r.get("databaseId"), r.get("status"),
                                                  r.get("conclusion")))
        sts, serr = commit_statuses(a.repo, a.head)
        if sts is None:
            emit("  probe: statuses unreadable: %s" % serr)
        else:
            emit("  probe: statuses %s" % ", ".join("%s=%s" % (s.get("context"), s.get("state")) for s in sts) or "  probe: statuses none")
        emit("VERDICT: PROBE ONLY — no waiting done")
        return 0
    names = {int(r["databaseId"]): (r.get("workflowName") or r.get("name") or "?") for r in runs}
    last = ""
    checks = ""
    okc = False
    while time.time() - started < a.limit:
        # "outstanding" means no answer yet; "bad" means an answer that is not success. Merging them would make a red
        # loop until the deadline and then read POLL_LIMIT, which is the environment/product conflation this unit's
        # other instruments were rewritten to avoid. The watcher stops as soon as every source has answered, and the
        # exit code carries whether those answers were green.
        states, outstanding, bad, detail = [], 0, [], []
        for rid, wname in sorted(names.items()):
            ok, out = gh("run", "view", str(rid), "--repo", a.repo, "--json", "status,conclusion,headSha,jobs")
            if not ok:
                outstanding += 1
                states.append("%s=unreadable" % wname)
                continue
            try:
                data = json.loads(out)
            except ValueError:
                outstanding += 1
                states.append("%s=unparsable" % wname)
                continue
            if (data.get("headSha") or "").lower() != a.head.lower():
                outstanding += 1
                states.append("%s=wrong-head(%s)" % (wname, (data.get("headSha") or "")[:9]))
                continue
            concl = (data.get("conclusion") or "").lower()
            states.append("%s=%s/%s" % (wname, data.get("status"), data.get("conclusion")))
            if data.get("status") != "completed":
                outstanding += 1
            elif concl not in ("success", "skipped"):
                bad.append("run %s (%s) concluded %s" % (wname, rid, data.get("conclusion")))
            for job in data.get("jobs") or []:
                if job.get("status") == "completed":
                    detail.append("    job %-32s %s" % (job.get("name"), job.get("conclusion")))
        sts, serr = commit_statuses(a.repo, a.head)
        if sts is None:
            outstanding += 1
            states.append("statuses=unreadable")
        else:
            st_line = ",".join("%s=%s" % (s.get("context"), s.get("state")) for s in sts) or "none"
            states.append("statuses[%d]=%s" % (len(sts), st_line))
            for s in sts:
                stt = (s.get("state") or "").lower()
                if stt in ("pending", ""):
                    outstanding += 1
                elif stt not in ("success", "skipped"):
                    bad.append("commit status %s is %s" % (s.get("context"), s.get("state")))
        rows = []
        okc = False
        rcnote = "not read"
        if pr_head == a.head.lower():
            rows, prc, rcnote = read_pr_checks(a.repo, a.pr)
            okc = bool(rows)
            states.append("prchecks[%s] %s" % (rcnote, "rows=%d" % len(rows) if rows else "unreadable"))
        if okc:
            pass_n, fail_n, pend_n, reds = tally_pr_checks(rows)
            states.append("prchecks pass=%d fail=%d pending=%d total=%d" % (pass_n, fail_n, pend_n, len(rows)))
            outstanding += pend_n
            for n in reds:
                bad.append("pr check %s" % n)
        else:
            outstanding += 1
            states.append("prchecks unreadable or bound to another head (%s)" % rcnote)
        checks = "\n".join(rows)
        line = "%s +%-5d %s" % (stamp(), int(time.time() - started), " ".join(states))
        if line != last:
            emit(line)
            last = line
        if outstanding == 0:
            emit("== per-job conclusions, read from the runs whose headSha is %s" % a.head[:9])
            for d in sorted(set(detail)):
                emit(d)
            emit("== commit statuses for %s (the route that carries the Vercel rows)" % a.head[:9])
            for s in sts:
                emit("    %-34s %s" % (s.get("context"), s.get("state")))
            if okc:
                emit("== gh pr checks %s (headRefOid == the watched head): %d rows" % (a.pr, len(rows)))
                emit(checks)
            if bad:
                emit("== non-success answers on %s" % a.head[:9])
                for b in sorted(set(bad)):
                    emit("    RED %s" % b)
                emit("VERDICT: CI WATCH COMPLETE ON %s WITH %d NON-SUCCESS ANSWER(S) — not a green head"
                     % (a.head[:9], len(set(bad))))
                return 4
            emit("VERDICT: CI WATCH COMPLETE ON %s — every discovered run, commit status and pr check answered success"
                 % a.head[:9])
            return 0
        time.sleep(a.poll)
    emit("POLL_LIMIT reached after %ds — the runs may still be in flight; this is NOT a verdict."
         % int(time.time() - started))
    return 3


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
