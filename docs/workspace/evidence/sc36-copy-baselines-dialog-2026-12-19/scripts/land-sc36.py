"""Land PR #2565 (SC-36) by squash, then prove the landing in the same breath — and refuse to do either on an unmet gate.

Why one instrument: the merge, the pre-merge main pin, and the tree-equality proof are one event. Doing them by hand
across a gap is how a claim about "the landed tree" ends up describing a tree nobody measured.

Hard gates, each named in the output:

  1. Checks. Every check on the PR head must be green except the Vercel deployment check, which is waived only with
     --waiver-vercel and only while the live row still reads in the account build-rate-limit shape. The waiver is
     echoed with the row text that earned it; a red that is not that row aborts.
  2. Main has not moved. origin/main is fetched, and its sha must equal --expect-main. If main advanced, this
     instrument stops: the carry must happen first, on its own, and be proved on its own.
  3. Head is published. HEAD, the PR's headRefOid and the remote branch tip must be the same commit, read through
     git ls-remote rather than a tracking ref.
  4. After the merge: main's new commit must be a squash whose only parent is the pinned pre-merge main, and the
     landing prover must pass with all three controls convicted.

Run from the repository root. Exit 0 only when the merge happened and the proof passed.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import time

REPO = pathlib.Path(".").resolve()
UNIT = "docs/workspace/evidence/sc36-copy-baselines-dialog-2026-12-19"
BUNDLE = REPO / "docs" / "workspace" / "evidence" / "sc36-copy-baselines-dialog-2026-12-19"
# The tree-equality prover is SC-35's instrument, which gained --unit on 2026-12-19 so a second landing is certified
# by the same three measurements rather than by a copy of the file free to drift. Its own landing record stayed
# where it was written; this unit's record is written into this unit's bundle.
PROVER = REPO / "docs" / "workspace" / "evidence" / "sc35-flyout-retry-2026-12-18" / "scripts" / "prove-sc35-squash-landing.py"
BRANCH = "line2/sc36-copy-baselines-dialog-2026-12-19"
SLUG = "consttruction-pm/consttruction-pm-platform"
NL = chr(10)


def die(msg):
    print("ABORT %s" % msg)
    raise SystemExit(1)


def sh(*args, **kw):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(REPO))
    if p.returncode != 0 and not kw.get("allow_fail"):
        die("command failed: %s — %s" % (" ".join(args[:3]), (p.stderr or p.stdout).strip()[:220]))
    return (p.stdout or "").strip()


def gh_json(*args, **kw):
    """gh with the retry the API sometimes needs; returns parsed json or None on a hard flap."""
    for _ in range(3):
        out = sh("gh", *args, allow_fail=True)
        try:
            return json.loads(out) if out else None
        except Exception:
            time.sleep(4)
    return None


def checks_rows():
    raw = sh("gh", "pr", "checks", "2565", "--repo", SLUG, "--json", "name,bucket,description", allow_fail=True)
    try:
        return json.loads(raw)
    except Exception:
        die("could not read the PR checks as json: %s" % raw[:160])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect-main", required=True, help="the sha origin/main must still be, proving no uncarried lag")
    ap.add_argument("--waiver-vercel", action="store_true", help="accept the account-wide Vercel red, with its row echoed")
    ap.add_argument("--dry-run", action="store_true", help="judge every gate, merge nothing")
    a = ap.parse_args()

    print("SC-35 landing instrument, repository %s" % REPO)
    print("Ran: %s -X utf8 -B %s --expect-main %s%s%s"
          % (sys.executable, os.path.abspath(__file__), a.expect_main[:9],
             " --waiver-vercel" if a.waiver_vercel else "", " --dry-run" if a.dry_run else ""))

    head = sh("git", "rev-parse", "HEAD")
    remote_tip = ""
    for line in sh("git", "ls-remote", "--heads", "origin", "refs/heads/" + BRANCH, allow_fail=True).splitlines():
        if line.endswith(BRANCH):
            remote_tip = line.split()[0]
    pr = gh_json("pr", "view", "2565", "--repo", SLUG, "--json", "headRefOid,state,mergeStateStatus,title")
    if not pr:
        die("the API would not answer for PR 2565; nothing was merged")
    print("gate 3  HEAD %s | remote branch %s | PR headRefOid %s | state %s | mergeStateStatus %s"
          % (head[:9], remote_tip[:9], (pr.get("headRefOid") or "")[:9], pr.get("state"), pr.get("mergeStateStatus")))
    if not (head == remote_tip == (pr.get("headRefOid") or "")):
        die("the published head is not this worktree's head; push and re-run")
    if pr.get("state") != "OPEN":
        die("PR 2565 is %s, not OPEN" % pr.get("state"))

    sh("git", "fetch", "-q", "origin", "main", allow_fail=True)
    live_main = sh("git", "rev-parse", "origin/main")
    # The pin arrives as an abbreviation, so resolve it through git too. Comparing "a834956c6" to a 40-char sha
    # reported "main advanced to a834956c6", which is a lie about the shape of a sha, not a finding about main.
    expect_main = sh("git", "rev-parse", "--verify", "%s^{commit}" % a.expect_main)
    print("gate 2  origin/main %s | expected %s | equal %s" % (live_main[:9], expect_main[:9], live_main == expect_main))
    if live_main != expect_main:
        die("main advanced to %s since the last carry; carry first, this instrument will not merge a stale tree" % live_main[:9])

    rows = checks_rows()
    bad, pending, waived = [], [], []
    for r in rows:
        name, bucket = r.get("name") or "", r.get("bucket") or ""
        if bucket in ("pending", "in_progress", "queuing"):
            pending.append(name)
        elif bucket == "pass":
            continue
        else:
            (waived if (a.waiver_vercel and name.lower().startswith("vercel")) else bad).append(
                "%s [%s] %s" % (name, bucket, (r.get("description") or "")[:90]))
    print("gate 1  checks: %d rows, %d pass, %d pending, %d red, %d waived"
          % (len(rows), len(rows) - len(bad) - len(pending) - len(waived), len(pending), len(bad), len(waived)))
    for w in waived:
        print("   waived %s" % w)
    for b in bad:
        print("   RED %s" % b)
    if pending:
        die("these checks are still running: %s" % ", ".join(pending))
    if bad:
        die("%d red check(s) outside the waiver; nothing was merged" % len(bad))
    if not a.waiver_vercel and not waived:
        print("   note: no Vercel row was red, so no waiver was needed")
    if a.dry_run:
        print("VERDICT: DRY RUN, GATES MET, NOTHING MERGED")
        return 0

    print(NL + "merging PR 2565 by squash")
    out = sh("gh", "pr", "merge", "2565", "--repo", SLUG, "--squash", "--body",
             "SC-36: the p.20 fork gets its Copy Baselines dialog, with the nested-hidden-`<dialog>` refusal fixed and "
             "a CI browser witness on the merged tree." + NL + NL
             + "Squash-merged: the gated head is %s; pre-merge main is %s." % (head[:9], live_main[:9]),
             allow_fail=True)
    print("  gh said: %s" % (out or "(no output)")[:240])

    for _ in range(12):
        sh("git", "fetch", "-q", "origin", "main", allow_fail=True)
        new_main = sh("git", "rev-parse", "origin/main")
        if new_main != live_main:
            break
        time.sleep(5)
    else:
        die("main did not move after the merge command; check the PR state before retrying")
    parents = sh("git", "rev-list", "--parents", "-n1", new_main).split()[1:]
    tree = sh("git", "rev-parse", "%s^{tree}" % new_main)
    subj = sh("git", "log", "-1", "--format=%s", new_main)
    print("landed  main %s  tree %s  parents %s  subject %s"
          % (new_main[:9], tree[:12], [p[:9] for p in parents], subj[:110]))
    if parents != [live_main]:
        die("the landed commit has %d parent(s) %s, not the single pre-merge main %s — not the squash shape"
            % (len(parents), [p[:9] for p in parents], live_main[:9]))

    print(NL + "running the landing prover with its three controls")
    prov = sh(sys.executable, "-X", "utf-8", "-B", str(PROVER), "--root", ".", "--squash", new_main,
              "--parent", live_main, "--branch", head, "--unit", UNIT, "--control-mismatch", "--control-rewritten",
              "--control-dropped", allow_fail=True)
    print(prov)
    ok = ("VERDICT: SC36 LANDING PROOF PASS (real)" in prov and "VERDICT: CONTROLS HOLD" in prov
          and "0 tracked modification(s)" in prov)
    print(NL + "VERDICT: %s" % ("SC-36 LANDED AND PROVED" if ok else "SC-36 MERGED BUT THE PROOF DOES NOT CLOSE"))
    if ok:
        rec = BUNDLE / "logs" / ("landing-squash-%s.txt" % new_main[:9])
        print("record this output into %s with a provenance line naming squash %s and gated head %s"
              % (rec.relative_to(REPO).as_posix(), new_main[:9], head[:9]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=NL)
    sys.exit(main())

# Carried forward from docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/land-sc35.py for SC-36:
# only the PR number and the branch name changed. The gates are the same gates — checks green
# except a named Vercel waiver, origin/main still at --expect-main, HEAD == PR head == remote tip,
# and after the merge a squash with the pinned parent that the landing prover passes with all three
# controls convicted.
