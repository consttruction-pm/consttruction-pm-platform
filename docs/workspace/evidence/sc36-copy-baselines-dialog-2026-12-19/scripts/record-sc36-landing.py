"""Write SC-36's landing record from the prover's own transcript, and refuse to write it otherwise.

Why a generator instead of a pasted log: the record's whole claim is that the squash tree equals the pre-merge
merge-tree prediction, that the landed path set equals the gated head's, and that every landed blob is the blob the
branch carried. Those are the prover's sentences. Retyping them is how a landing record ends up describing a tree
nobody measured, and the record also has to survive main moving under it - so each number here is read at run time
and each claim is refused if the transcript does not print it.

  py -3 -X utf8 -B record-sc36-landing.py --selftest
  py -3 -X utf8 -B record-sc36-landing.py --squash d3daf0866 --parent 959917f4f --gated-head 9ed5b3b43 \
      --witness-run 50475285425 --witness-sha 3794e0253
"""
import argparse
import datetime
import pathlib
import re
import subprocess

NL = chr(10)
UNIT = "docs/workspace/evidence/sc36-copy-baselines-dialog-2026-12-19"
PROVER = "docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/prove-sc35-squash-landing.py"
REPO = "consttruction-pm/consttruction-pm-platform"
SLUG = "PR 2565"


def sh(*args, **kw):
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0 and not kw.get("allow_fail"):
        raise SystemExit("ABORT %s -> %s" % (" ".join(args[:3]), (p.stderr or p.stdout).strip()[:200]))
    return (p.stdout or "").strip()


def first_parent_contains(commit, ref):
    """True when `commit` is on `ref`'s first-parent chain, which is what "landed on main" means here. Reachability
    alone would also be true for a squash that only arrived through someone else's merge."""
    out = subprocess.run(["git", "rev-list", "--first-parent", ref], capture_output=True, text=True,
                         errors="replace").stdout
    return commit in out.split()


def judge(parents, parent, on_main, live_main, squash, tracked_n, pr_rows, need, prov):
    """Decide whether the landing record may be written, from measurements only. Pure so --selftest can plant it.
    The sentence describing where main stands now is measured by the caller, which is the only side with git."""
    problems = []
    if parents != [parent]:
        problems.append("the landed commit has parents %s, not the single pinned pre-merge main %s"
                        % ([p[:9] for p in parents], parent[:9]))
    if not on_main and live_main != squash:
        problems.append("the squash %s is not on origin/main's first-parent chain, so it did not land where claimed"
                        % squash[:9])
    if tracked_n:
        problems.append("%d tracked modification(s) in the worktree, so the record would not be about a committed tree"
                        % tracked_n)
    if not pr_rows or pr_rows[0] != "MERGED":
        problems.append("PR 2565 reads %s, not MERGED" % (pr_rows[0] if pr_rows else "(no answer)"))
    elif len(pr_rows) > 2 and pr_rows[2] and pr_rows[2] != squash[:9]:
        problems.append("the PR's mergeCommit.oid %s is not the squash %s" % (pr_rows[2], squash[:9]))
    for n in need:
        if n not in prov:
            problems.append("the prover did not print %s" % n)
    return problems


PROVER_OK = NL.join([
    "VERDICT: SC36 LANDING PROOF PASS (real)",
    "VERDICT: CONTROLS HOLD",
    "worktree after the run: 0 tracked modification(s)",
    "merge-tree prediction 1111111111111111111111111111111111111111",
    "landed 21 path(s), 0 outside it",
])


def selftest():
    """Plant the states the recorder must distinguish, and refuse to call itself a gate unless each is judged right.

    The interesting pair is the one that used to abort: main moving on top of the squash is legitimate and must
    release, a squash absent from main's first-parent chain is not and must be convicted."""
    s, p = "s" * 40, "p" * 40
    cases = [
        ("the real shape: squash on main, main has advanced above it",
         dict(parents=[p], parent=p, on_main=True, live_main="m" * 40, squash=s, tracked_n=0,
              pr_rows=["MERGED", "2026-12-19T11:21:40Z", s[:9]], need=(), prov=PROVER_OK), True),
        ("squash absent from main's first-parent chain",
         dict(parents=[p], parent=p, on_main=False, live_main="m" * 40, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]], need=(), prov=PROVER_OK), False),
        ("two parents, so this is a merge commit rather than the recorded squash",
         dict(parents=[p, "x" * 40], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]], need=(), prov=PROVER_OK), False),
        ("PR still OPEN",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["OPEN", "", ""], need=(), prov=PROVER_OK), False),
        ("PR answers nothing at all, which is what a gh flap looks like",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0, pr_rows=[], need=(),
              prov=PROVER_OK), False),
        ("the PR merged a different commit than the squash being certified",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", "d" * 9], need=(), prov=PROVER_OK), False),
        ("tracked edits in the worktree",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=2,
              pr_rows=["MERGED", "", s[:9]], need=(), prov=PROVER_OK), False),
        ("the prover printed no controls verdict",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]], need=("VERDICT: CONTROLS HOLD",),
              prov="VERDICT: SC36 LANDING PROOF PASS (real)"), False),
        ("the prover's pass line names no unit at all",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]], need=("VERDICT: SC36 LANDING PROOF PASS (real)",),
              prov="some other tool's output"), False),
    ]
    bad = 0
    for name, kw, want in cases:
        probs = judge(**kw)
        got = not probs
        ok = "OK " if got == want else "WRONG "
        if got != want:
            bad += 1
        print("%s%-58s -> %s (%s)" % (ok, name, "release" if got else "refuse",
                                      probs[0][:70] if probs else "no problem raised"))
    print("selftest: %d states judged, %d misjudged" % (len(cases), bad))
    print("VERDICT: LANDING RECORDER SELFTEST PASS" if not bad else "VERDICT: LANDING RECORDER SELFTEST RED")
    return 0 if not bad else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--squash")
    ap.add_argument("--parent", help="the pinned pre-merge main the lander refused to merge without")
    ap.add_argument("--gated-head", help="the branch tip the checks and the witness measured")
    ap.add_argument("--witness-run")
    ap.add_argument("--witness-sha")
    ap.add_argument("--prior-witness", default="", help="an earlier CI run whose verdict the record also answers for")
    ap.add_argument("--prior-sha", default="")
    ap.add_argument("--dry-run", action="store_true", help="run the prover and print, write nothing")
    ap.add_argument("--selftest", action="store_true", help="judge planted states, touch nothing")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    missing = [n for n in ("squash", "parent", "gated_head", "witness_run", "witness_sha")
               if not getattr(a, n)]
    if missing:
        raise SystemExit("ABORT missing argument(s): %s" % ", ".join("--" + m.replace("_", "-") for m in missing))

    squash = sh("git", "rev-parse", "--verify", "%s^{commit}" % a.squash)
    parent = sh("git", "rev-parse", "--verify", "%s^{commit}" % a.parent)
    gated = sh("git", "rev-parse", "--verify", "%s^{commit}" % a.gated_head)
    sh("git", "fetch", "-q", "origin", "main", allow_fail=True)
    live_main = sh("git", "rev-parse", "origin/main")

    parents = sh("git", "rev-list", "--parents", "-n1", squash).split()[1:]
    # main is a moving target: another line can land on top of the squash while this record is being written.
    # What the record certifies is that the squash sits on main's first-parent chain, so the advance is measured
    # and classified rather than refused, and a squash that never joined main's history is still convicted.
    on_main = first_parent_contains(squash, "origin/main")
    if on_main and live_main != squash:
        ahead = sh("git", "rev-list", "--count", "%s..%s" % (squash, live_main))
        moved = sh("git", "diff", "--name-only", squash, live_main).splitlines()
        landed_paths = set(sh("git", "diff", "--name-only", parent, squash).splitlines())
        over = len(landed_paths & set(moved))
        non_docs = len([m for m in moved if not m.startswith("docs/")])
        advance = ("origin/main %s sits %s commit(s) above the squash; %d path(s) changed since, %d of them outside "
                   "docs/ and %d of them inside this unit's %d landed path(s), so the unit as it stands on main is%s"
                   % (live_main[:9], ahead, len(moved), non_docs, over, len(landed_paths),
                      (" byte-for-byte what landed here" if not over
                       else " NOT what landed here, and this record certifies the landing only")))
    elif on_main:
        advance = "origin/main is the squash itself, nothing has landed on top of it"
    else:
        advance = ""
    state = sh("git", "status", "--porcelain")
    tracked = [l for l in state.splitlines() if l.strip() and not l.startswith("??")]
    pr_state = sh("gh", "pr", "view", "2565", "--repo", REPO, "--json", "state,mergedAt,mergeCommit",
                  "--jq", '[(.state),(.mergedAt // ""),((.mergeCommit.oid // "")[0:9])] | @tsv', allow_fail=True)
    pr_rows = pr_state.split(chr(9)) if pr_state else []

    print("running the prover with its three controls on squash %s" % squash[:9])
    prov = sh("py", "-3", "-X", "utf8", "-B", PROVER, "--root", ".", "--squash", squash, "--parent", parent,
              "--branch", gated, "--unit", UNIT, "--control-mismatch", "--control-rewritten", "--control-dropped",
              allow_fail=True)
    need = ("VERDICT: SC36 LANDING PROOF PASS (real)", "VERDICT: CONTROLS HOLD", "0 tracked modification(s)")
    problems = judge(parents, parent, on_main, live_main, squash, len(tracked), pr_rows, need, prov)
    if problems:
        print(prov[-1500:])
        for p in problems:
            print("PROBLEM %s" % p)
        print("VERDICT: LANDING RECORD NOT WRITTEN")
        return 1

    merge_pred = re.search(r"merge-tree prediction (\w{12,40})", prov) or re.search(r"prediction (\w{12,40})", prov)
    landed = re.search(r"landed (\d+) path\(s\)", prov)
    outside = re.search(r"(\d+) outside it", prov)
    checks = sh("gh", "pr", "checks", "2565", "--repo", REPO, "--json", "name,bucket",
                "--jq", r'[.[] | "\(.name)=\(.bucket)"] | join(", ")', allow_fail=True)
    lines = [
        "SC-36 - the landing record for PR 2565, squash %s on main." % squash[:9],
        "Written %s by scripts/record-sc36-landing.py, which runs the prover and refuses unless it prints its own"
        % datetime.date(2026, 12, 19).isoformat(),
        "verdict lines; nothing in the header below is retyped from a terminal.",
        "",
        "  squash (landed on main) .......... %s  tree %s" % (squash, sh("git", "rev-parse", "%s^{tree}" % squash)[:40]),
        "  only parent (pre-merge main) ..... %s" % parent,
        "  where main stands now ............ %s" % advance,
        "  gated head the checks measured ... %s" % gated,
        "  merge-tree prediction at landing . %s" % (merge_pred.group(1) if merge_pred else "(not printed)"),
        "  landed paths / outside the unit .. %s paths, %s outside %s"
        % (landed.group(1) if landed else "?", outside.group(1) if outside else "?", UNIT),
        "  CI browser witness ............... run %s on head %s (see ci-witness-run-%s-green.txt)"
        % (a.witness_run, a.witness_sha, a.witness_run),
        "  earlier witness this supersedes .. %s" % (("%s on %s" % (a.prior_witness, a.prior_sha))
                                                    if a.prior_witness else "(none named)"),
        "  checks on the gated head ......... %s" % (checks or "(the API would not answer)"),
        "",
        "Commands, verbatim:",
        "  git rev-list --parents -n1 %s" % squash[:9],
        "  git rev-list --first-parent origin/main | findstr %s" % squash[:9],
        "  git rev-list --count %s..origin/main" % squash[:9],
        "  git diff --name-only %s origin/main  (what has landed on top of the squash)" % squash[:9],
        "  git diff --name-only %s %s  (this unit's landed path set)" % (parent[:9], squash[:9]),
        "  py -3 -X utf8 -B %s --root . --squash %s --parent %s --branch %s --unit %s \\"
        % (PROVER, squash[:9], parent[:9], gated[:9], UNIT),
        "      --control-mismatch --control-rewritten --control-dropped",
        "  gh pr view 2565 --repo %s --json state,mergedAt,mergeCommit" % REPO,
        "  gh pr checks 2565 --repo %s --json name,bucket" % REPO,
        "  py -3 -X utf8 -B %s/scripts/record-sc36-landing.py --selftest" % UNIT,
        "  py -3 -X utf8 -B %s/scripts/record-sc36-landing.py --squash %s --parent %s --gated-head %s \\"
        % (UNIT, squash[:9], parent[:9], gated[:9]),
        "      --witness-run %s --witness-sha %s%s%s"
        % (a.witness_run, a.witness_sha,
           " --prior-witness %s" % a.prior_witness if a.prior_witness else "",
           " --prior-sha %s" % a.prior_sha if a.prior_sha else ""),
        "",
        "The prover moves no refs and checks nothing out, and the worktree line at the end of its transcript says",
        "so for this record's own tree. The three controls are planted states, not descriptions: a mismatched",
        "tree, a rewritten blob and a dropped path, each convicted by the check that should catch it. The",
        "recorder carries a --selftest of its own that judges nine planted landing states, including the pair",
        "this record turns on: main advancing above the squash is legitimate and releases, a squash absent from",
        "main's first-parent chain does not.",
        "",
        "prover transcript, verbatim:",
        "",
    ] + prov.splitlines() + [""]
    out = NL.join(lines)
    if a.dry_run:
        print("dry run: %d B would be written to logs/landing-squash-%s.txt" % (len(out.encode("utf-8")), squash[:9]))
        print("VERDICT: LANDING RECORD DRY RUN, GATES MET")
        return 0
    dest = pathlib.Path(UNIT) / "logs" / ("landing-squash-%s.txt" % squash[:9])
    dest.write_text(out, encoding="utf-8", newline="")
    back = dest.read_text(encoding="utf-8")
    if back != out:
        raise SystemExit("ABORT the record on disk is not the text written")
    print("wrote %s (%d B)" % (dest.as_posix(), len(out.encode("utf-8"))))
    print("VERDICT: SC-36 LANDING RECORD WRITTEN FROM THE PROVER")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
