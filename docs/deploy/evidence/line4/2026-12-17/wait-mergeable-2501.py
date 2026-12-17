# -*- coding: utf-8 -*-
"""Wait for GitHub to finish computing PR #2501's mergeability, then name the state.

`merge-2501.py` refused at 19:56:08Z on exactly one precondition: `pr_mergeable`, because the REST field read
`UNKNOWN` while every GitHub Actions row was already completed with 66/66 steps executed and no red. UNKNOWN
arrives right after the last check lands, while GitHub re-evaluates the merge base, and it is not evidence of
either direction - so the gate treats it as not-open, which is the correct side to err on. This waits for a
real value and refuses on the same head sha it started with; a moved head would make the gate's pins stale.

Exit 0 = MERGEABLE, 4 = DIRTY/BLOCKED/BEHIND, 2 = deadline.
"""
import json
import subprocess
import sys
import time

SLUG = "consttruction-pm/consttruction-pm-platform"
PR = "2501"
HEAD_FULL = "b0f26ce1ad21a52174879c692a3b00d153d6d06e"
DEADLINE = time.time() + float(sys.argv[1] if len(sys.argv) > 1 else 420)
BAD = {"dirty", "blocked", "behind", "draft", "unknown_placeholder"}  # REST mergeable_state is lowercase


def read():
    p = subprocess.run(["gh", "api", "repos/%s/pulls/%s" % (SLUG, PR)], capture_output=True,
                       stdin=subprocess.DEVNULL)
    if p.returncode != 0:
        return None, p.stderr.decode("utf-8", "replace")[-140:]
    d = json.loads(p.stdout.decode("utf-8", "replace"))
    return {"mergeable": d.get("mergeable"), "state": d.get("mergeable_state"),
            "merge_state": d.get("mergeStateStatus"), "head": (d.get("head") or {}).get("sha"),
            "base": (d.get("base") or {}).get("sha"), "draft": d.get("draft"), "pr_state": d.get("state")}, ""


last = None
while time.time() < DEADLINE:
    d, err = read()
    if d is None:
        print("%s gh-flap %s" % (time.strftime("%H:%M:%SZ", time.gmtime()), err), flush=True)
        time.sleep(20)
        continue
    if d["head"] != HEAD_FULL:
        print("STOP head moved off the pinned sha: %s vs %s" % (d["head"][:9], HEAD_FULL[:9]), flush=True)
        raise SystemExit(4)
    line = "%s mergeable=%s state=%s mergeState=%s draft=%s pr=%s base=%s" % (
        time.strftime("%H:%M:%SZ", time.gmtime()), d["mergeable"], d["state"], d["merge_state"],
        d["draft"], d["pr_state"], (d["base"] or "")[:9])
    if line != last:
        print(line, flush=True)
        last = line
    # The REST field is `mergeable_state` (lowercase); `mergeStateStatus` is GraphQL-only and never present in
    # this response, so the first version keyed its decision on a key that did not exist and waited out its
    # whole deadline on a PR whose first poll already read mergeable=True state=unstable. UNSTABLE is the state
    # #2497 merged from; blocked/dirty/behind are genuine refusals and stop the wait with the value printed.
    if d["mergeable"] is True and d["state"] in ("clean", "unstable"):
        print("READY mergeable true with mergeable_state %s" % d["state"], flush=True)
        raise SystemExit(0)
    if d["mergeable"] is False or d["state"] in BAD:
        print("REFUSED %s" % json.dumps(d), flush=True)
        raise SystemExit(4)
    time.sleep(20)
print("STOP deadline reached, mergeability still unresolved", flush=True)
raise SystemExit(2)
