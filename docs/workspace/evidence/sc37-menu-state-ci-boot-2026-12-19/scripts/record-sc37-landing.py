"""SC-37's landing record for PR #2584, written by re-running the shared prover.

The instrument that decides what a squash actually landed is not copied here: it lives in
`docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/prove-sc35-squash-landing.py` and takes `--unit`, so
SC-35, SC-36 and SC-37 certify their landings through one file rather than three that can drift apart. What this
recorder adds is the refusal layer around it - the prover's own verdict lines have to be printed at line starts
(a PASS string quoted inside a sentence is somebody describing a proof, not a proof), the certified squash has to
sit on main's first-parent chain, the PR's mergeCommit has to be that commit, and the worktree has to be clean.

Usage:
  py -3 -X utf8 -B record-sc37-landing.py --selftest
  py -3 -X utf8 -B record-sc37-landing.py --root <checkout> --squash <sha> [--parent <sha>] [--branch <ref-or-sha>]
  Add --dry to print the record instead of writing logs/landing-squash-<sha9>.txt.

Exit 0 only when the record was written from a prover run that carried its controls.
"""
import argparse
import datetime
import pathlib
import re
import subprocess
import sys
import time

NL = chr(10)
UNIT = "docs/workspace/evidence/sc37-menu-state-ci-boot-2026-12-19"
PROVER = "docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/prove-sc35-squash-landing.py"
REPO = "consttruction-pm/consttruction-pm-platform"
PR = "2584"
BRANCH = "line2/sc37-menu-state-ci-boot-2026-12-19"
NEED = ("VERDICT: SC37 LANDING PROOF PASS (real)", "VERDICT: CONTROLS HOLD")


def sh(*args, **kw):
    cwd = kw.pop("cwd", None)
    p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd)
    if p.returncode != 0 and not kw.get("allow_fail"):
        raise SystemExit("ABORT %s -> %s" % (" ".join(args[:3]), (p.stderr or p.stdout).strip()[:200]))
    return (p.stdout or "").strip()


def sh_retry(*args, **kw):
    """Ask `gh`, which on this host answers a TCP timeout now and then, and keep the tries separate from the answer.

    A flap is not evidence about the PR: an empty answer after the retries is returned as ``""`` so the judge
    refuses the record, while a real ``OPEN`` is returned as itself. Only a transport failure is retried; a
    successful call that answers nothing (a PR that does not exist) is returned after the first try.
    """
    tries = kw.pop("tries", 4)
    cwd = kw.pop("cwd", None)
    for n in range(tries):
        p = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=cwd)
        out = (p.stdout or "").strip()
        transport = "api.github.com" in (p.stderr or "") or "dial tcp" in (p.stderr or "")
        if p.returncode == 0 or not transport:
            return out, n + 1
        if n + 1 < tries:
            time.sleep(5)
    return "", tries


def holds_line(text, marker):
    """A verdict the tool printed, not a verdict the transcript mentions.

    The prover prints `VERDICT: ... REFUSES` for a control and then, at the end, `VERDICT: CONTROLS HOLD`; a
    substring test on the pass line would read a run that never passed as one that did if the word appeared in
    a header or a quoted command."""
    return any(l.strip().startswith(marker) for l in text.splitlines())


def first_parent_contains(commit, ref):
    out = subprocess.run(["git", "rev-list", "--first-parent", ref], capture_output=True,
                         text=True, errors="replace").stdout
    return commit in out.split()


def judge(parents, parent, on_main, live_main, squash, tracked_n, pr_rows, prov, gated, pr=PR):
    """Pure so --selftest can plant it. Every argument is a measurement the caller took from git or gh."""
    problems = []
    if parents != [parent]:
        problems.append("the landed commit has parents %s, not the single pinned pre-merge main %s"
                        % ([p[:9] for p in parents], parent[:9]))
    if not on_main and live_main != squash:
        problems.append("the squash %s is neither on origin/main's first-parent chain nor main itself, so it did "
                        "not land where the record would say it did" % squash[:9])
    if tracked_n:
        problems.append("%d tracked modification(s) in the worktree, so the record would not be about a "
                        "committed tree" % tracked_n)
    if not pr_rows or pr_rows[0] != "MERGED":
        problems.append("PR %s reads %s, not MERGED" % (pr, pr_rows[0] if pr_rows else "(no answer)"))
    elif len(pr_rows) > 2 and pr_rows[2] and pr_rows[2] != squash[:9]:
        problems.append("the PR's mergeCommit.oid %s is not the squash %s being certified"
                        % (pr_rows[2], squash[:9]))
    for n in NEED:
        if not holds_line(prov, n):
            problems.append("the prover did not print %r at a line start" % n)
    if re.search(r"CONTROLS (RED|FAIL)", prov):
        problems.append("the prover's controls were not all convicted, so its pass line proves nothing")
    if "landed 0 path" in prov:
        problems.append("the prover reports zero landed paths, which is a diff that measured nothing")
    if not re.search(r"landed \d+ path\(s\)", prov):
        problems.append("the prover printed no parseable landed-path count, so the record would have to invent one")
    if not re.search(r"merge-tree prediction \w{12,40}", prov):
        problems.append("the prover printed no merge-tree prediction, which is the one comparison this record makes")
    if gated and gated[:9] not in prov:
        problems.append("the prover never names the gated head %s, so the blob comparison it printed is not "
                        "about this branch's tip" % gated[:9])
    return problems


PROVER_OK = NL.join([
    "gated branch tip ......... %s (measured, not assumed)",
    "  1. merge-tree prediction 9e23db5c212c vs squash tree 9e23db5c212c -> equal True",
    "  2. landed 23 paths vs branch delta 23 -> landed-not-branch 0, branch-not-landed 0",
    "landed 23 path(s): 21 under the unit, 0 outside it",
    "worktree after the run: 0 tracked modification(s)",
    "VERDICT: SC37 LANDING PROOF PASS (real)",
    "VERDICT: CONTROLS HOLD (each planted state was convicted by the check that should catch it)",
])
GATED_OK = "3" * 40


def selftest():
    """Every landing state the recorder must distinguish, planted. Two of them exist because of a mistake this line
    already made once: main advancing above a squash is legitimate (it must release), while a PASS word quoted in
    prose is not a proof (it must be convicted). The printed tally is the measure of how many states are judged, so
    this sentence never counts them itself."""
    s, p = "s" * 40, "p" * 40
    cases = [
        ("the real shape: squash on main, main has advanced above it",
         dict(parents=[p], parent=p, on_main=True, live_main="m" * 40, squash=s, tracked_n=0,
              pr_rows=["MERGED", "2026-12-19T19:02:49Z", s[:9]], prov=PROVER_OK % GATED_OK,
              gated=GATED_OK), True),
        ("main is the squash itself, nothing landed on top",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]], prov=PROVER_OK % GATED_OK, gated=GATED_OK), True),
        ("squash absent from main's first-parent chain",
         dict(parents=[p], parent=p, on_main=False, live_main="m" * 40, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]], prov=PROVER_OK % GATED_OK, gated=GATED_OK), False),
        ("a merge commit with two parents, so not the recorded squash",
         dict(parents=[p, "x" * 40], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]], prov=PROVER_OK % GATED_OK, gated=GATED_OK), False),
        ("PR still OPEN",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["OPEN", "", ""], prov=PROVER_OK % GATED_OK, gated=GATED_OK), False),
        ("PR answers nothing at all, which is what a gh flap looks like",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0, pr_rows=[],
              prov=PROVER_OK % GATED_OK, gated=GATED_OK), False),
        ("the PR merged a different commit than the squash being certified",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", "d" * 9], prov=PROVER_OK % GATED_OK, gated=GATED_OK), False),
        ("tracked edits in the worktree",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=2,
              pr_rows=["MERGED", "", s[:9]], prov=PROVER_OK % GATED_OK, gated=GATED_OK), False),
        ("the pass word appears only inside a sentence",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]],
              prov="the log mentions VERDICT: SC37 LANDING PROOF PASS (real) once, and nothing else",
              gated=GATED_OK), False),
        ("the prover convicted a control on the way",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]],
              prov=PROVER_OK % GATED_OK + NL + "control C: VERDICT: CONTROLS RED", gated=GATED_OK), False),
        ("the prover never names the gated head",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]], prov=PROVER_OK % ("9" * 40), gated=GATED_OK), False),
        ("the prover measured no landed paths",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]], prov=PROVER_OK.replace("landed 23", "landed 0") % GATED_OK,
              gated=GATED_OK), False),
        ("the prover printed no landed-path line at all, which is the shape that used to crash the writer",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]],
              prov=PROVER_OK.replace("  2. landed 23 paths vs branch delta 23", "  2. paths vs branch delta")
              .replace("landed 23 path(s): 21 under the unit, 0 outside it", "") % GATED_OK,
              gated=GATED_OK), False),
        ("the prover printed no merge-tree prediction, so there is nothing to certify",
         dict(parents=[p], parent=p, on_main=True, live_main=s, squash=s, tracked_n=0,
              pr_rows=["MERGED", "", s[:9]],
              prov=PROVER_OK.replace("  1. merge-tree prediction 9e23db5c212c vs squash tree 9e23db5c212c",
                                     "  1. tree comparison unavailable") % GATED_OK,
              gated=GATED_OK), False),
    ]
    bad = 0
    for name, kw, want in cases:
        got = not judge(**kw)
        if got != want:
            bad += 1
            print("BAD %s -> released=%s (want %s) %s" % (name, got, want, (judge(**kw) or [""])[:1][0][:76]))
        else:
            print("OK  %s -> released=%s%s" % (name, got, "" if want else " (refused)"))
    # The line-start rule has to discriminate against its own fixture, or the two release states above are the
    # fixture agreeing with itself.
    buried = "prose that says VERDICT: CONTROLS HOLD"
    if holds_line(buried, "VERDICT: CONTROLS HOLD"):
        bad += 1
        print("BAD holds_line accepts a verdict inside a sentence")
    else:
        print("OK  holds_line reads only a verdict printed at a line start")
    print("selftest: %d states judged, %d misjudged" % (len(cases) + 1, bad))
    print("VERDICT: SC37 LANDING RECORDER SELFTEST PASS" if not bad else
          "VERDICT: SC37 LANDING RECORDER SELFTEST RED (%d)" % bad)
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", help="the checkout git and gh are asked in; --selftest needs none, so the judge can be "
                                   "run on a machine where no landing has happened yet")
    ap.add_argument("--squash", help="the landed squash on main")
    ap.add_argument("--parent", help="the pre-merge main commit; measured from the squash when omitted")
    ap.add_argument("--branch", help="the gated tip; origin/<branch> when omitted, or that ref's name when the "
                                     "remote branch was deleted after the merge and the sha is all that is left")
    ap.add_argument("--selftest", action="store_true", help="judge planted landing states, touch nothing")
    ap.add_argument("--pr", default=PR, help="the PR whose squash is certified; %s is this unit's own, and the "
                                             "follow-up docs PR is recorded through the same instrument" % PR)
    ap.add_argument("--dry", action="store_true", help="print the record instead of writing it")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.root:
        print("ABORT --root is required for a real record: the prover measures a checkout")
        return 2
    root = a.root
    if not a.squash:
        print("ABORT --squash is required: the record certifies one landed commit")
        return 2
    squash = sh("git", "rev-parse", a.squash, cwd=root)
    parents = sh("git", "rev-list", "--parents", "-n", "1", squash, cwd=root).split()[1:]
    parent = a.parent or (parents[0] if parents else "")
    live_main = sh("git", "rev-parse", "origin/main", cwd=root)
    on_main = first_parent_contains(squash, "origin/main")
    gated = sh("git", "rev-parse", a.branch or "origin/%s" % BRANCH, cwd=root)
    prov = sh("py", "-3", "-X", "utf8", "-B", PROVER, "--root", root, "--squash", squash, "--parent", parent,
              "--branch", gated, "--unit", UNIT, "--control-mismatch", "--control-rewritten",
              "--control-dropped", cwd=root, allow_fail=True)
    state = sh("git", "status", "--porcelain", cwd=root)
    tracked_n = len([l for l in state.splitlines() if l.strip() and not l.startswith("??")])
    pr_ans, pr_tries = sh_retry("gh", "pr", "view", a.pr, "--repo", REPO, "--json", "state,mergedAt,mergeCommit",
                                "--jq", '[(.state),(.mergedAt // ""),((.mergeCommit.oid // "")[0:9])] | @tsv',
                                cwd=root)
    if pr_tries > 1:
        print("gh pr view answered after %d tries" % pr_tries)
    pr_rows = pr_ans.split(chr(9)) if pr_ans else []
    problems = judge(parents, parent, on_main, live_main, squash, tracked_n, pr_rows, prov, gated, pr=a.pr)
    if problems:
        print(prov[-1200:])
        for x in problems:
            print("PROBLEM %s" % x)
        print("VERDICT: SC37 LANDING RECORD NOT WRITTEN")
        return 1
    landed = re.search(r"landed (\d+) path\(s\)", prov)
    outside = re.search(r"(\d+) outside it", prov)
    pred = re.search(r"merge-tree prediction (\w{12,40})", prov)
    checks, checks_tries = sh_retry("gh", "pr", "checks", a.pr, "--repo", REPO, "--json", "name,bucket",
                                    "--jq", r'[.[] | "\(.name)=\(.bucket)"] | join(", ")', cwd=root)
    out_dir = pathlib.Path(root) / UNIT / "logs"
    lines = [
        "SC-37 - the landing record for PR %s, squash %s on main." % (a.pr, squash[:9]),
        "Written %s by scripts/record-sc37-landing.py, which runs the shared prover"
        % datetime.date(2026, 12, 19).isoformat(),
        "(docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/prove-sc35-squash-landing.py) with --unit",
        "set to this folder and refuses unless its verdict lines land at line starts.",
        "",
        "  squash ............................... %s" % squash,
        "  its single parent (pre-merge main) ... %s" % parent,
        "  the gated branch tip ................. %s" % gated[:9],
        "  merge-tree prediction ................ %s" % (pred.group(1) if pred else "(not printed)"),
        "  landed paths, and paths outside them . %s, %s" % (landed.group(1) if landed else "(not printed)",
                                                            outside.group(1) if outside else "(not printed)"),
        "  origin/main now ...................... %s" % live_main[:9],
        "  check buckets at landing ............. %s" % (checks or "(gh answered nothing)"),
        "",
        "== the prover's own transcript, verbatim (controls planted, so a release is earned) ==",
    ]
    lines += ["  " + l for l in prov.rstrip().splitlines()]
    lines += [
        "",
        "The three controls are planted states, not descriptions: a mismatched tree, one rewritten blob, and one",
        "dropped landed path. Each has to be refused by the check that would catch it, and the recorder here also",
        "refuses a transcript in which a verdict word only appears inside a sentence.",
        "",
        "VERDICT: SC-37 LANDING RECORD WRITTEN FROM THE PROVER",
    ]
    text = NL.join(lines) + NL
    if a.dry:
        print(text)
        print("VERDICT: SC37 LANDING RECORD DRY RUN, GATES MET")
        return 0
    dst = out_dir / ("landing-squash-%s.txt" % squash[:9])
    if dst.exists():
        print("ABORT %s already exists; a landing record is written once per squash" % dst.name)
        return 3
    dst.write_text(text, encoding="utf-8", newline="")
    back = dst.read_text(encoding="utf-8")
    if back != text or not holds_line(back, NEED[0]):
        print("ABORT the file on disk is not the text written")
        return 4
    print("wrote %s (%d B)" % (dst.relative_to(pathlib.Path(root)), len(dst.read_bytes())))
    print("VERDICT: SC-37 LANDING RECORD WRITTEN FROM THE PROVER")
    return 0


if __name__ == "__main__":
    sys.exit(main())
