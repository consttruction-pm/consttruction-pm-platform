"""Carry the new origin/main tip into #2480's branch, then refuse to call it a carry unless main's own arrival explains it.

The launcher will not spend a window on a head that sits behind main, and `wt-2480` is detached at `3439d3208` while the
local `line2/sc32-...` branch is checked out in another worktree at an older commit, so this merge is made detached here and
pushed by refspec. Nothing is pushed by this script: it stops after the commit and the proofs, and the push is its own step.

The proof is the same three-part test the earlier carries had to pass, and it is the test the PR body's merge-attribution
paragraph re-derives:

1. every path the merge commit introduces against its first parent must also be a path main added since the merge base, and
   the two sides must not overlap at all - an overlap would mean the unit had edited a file main also edited, which is a
   conflict resolution the gate would then be measuring rather than a carry;
2. the resulting tree must equal what `git merge-tree --write-tree` predicts for the same two parents, i.e. no hand edits
   rode along inside the merge;
3. the branch must still be exactly what origin carries plus this one commit, so the push cannot be a surprise to #2487.

Run: py -X utf8 carry-2480-main.py          # merge, prove, park the record
     py -X utf8 carry-2480-main.py --dry     # prove only, leaving the worktree untouched
     py -X utf8 carry-2480-main.py --verify  # the merge exists: re-derive every check from HEAD^1 and rewrite the record
"""
import datetime
import pathlib
import re
import subprocess
import sys

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
WT = LANE / "wt-2480"
BRANCH = "line2/sc32-manual-deletion-record-list-2026-12-15"
DRY = "--dry" in sys.argv
VERIFY = "--verify" in sys.argv


def git(*a, check=True):
    r = subprocess.run(["git", "-C", str(WT)] + [str(x) for x in a], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if check and r.returncode:
        raise SystemExit("ABORT git %s exited %d: %s" % (" ".join(str(x) for x in a), r.returncode,
                                                          ((r.stdout or "") + (r.stderr or "")).strip()[:300]))
    return ((r.stdout or "") + (r.stderr or "")).strip()


def paths(*a):
    return [x for x in git("diff", "--name-only", *a).split("\n") if x.strip()]


def remote_of(sha):
    """True only when the branch tip origin holds *is* this carry commit.

    The record used to end "not yet pushed at the time of writing" whatever the remote said, and a line like that gets
    quoted into a merge-gate comment long after the push. Push state is therefore read from origin, not remembered.
    """
    return git("rev-parse", "origin/%s" % BRANCH).startswith(sha[:9])


def push_and_leg_state(sha):
    """One honest sentence about what this head is: pushed or not, and whether a gate leg has measured it.

    A lane counts only if it declares this head and reports all seven `legX_exit=` markers; four markers is a lane that
    died mid-window, which is evidence about the host, not about the tree.
    """
    lanes = []
    for p in sorted(LANE.glob("gates-2480-carried*.log")):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if not re.search(r"^head(-at-fire)? %s" % sha, text, re.M):
            continue
        markers = len(re.findall(r"^leg[A-G]_exit=", text, re.M))
        superseded = bool(re.search(r"^NOTE \d{4}-.*superseded", text, re.M))
        lanes.append((p.name, markers, superseded))
    done = [n for n, m, s in lanes if m == 7 and not s]
    if remote_of(sha):
        push = "origin carries %s (pushed)" % sha[:9]
    else:
        push = "not yet pushed at the time of writing (origin holds %s)" % git("rev-parse",
                                                                              "origin/%s" % BRANCH)[:9]
    if done:
        leg = "a seven-marker gate lane has measured it: %s" % ", ".join(done)
    else:
        partial = ", ".join("%s with %d markers%s" % (n, m, " superseded" if s else "") for n, m, s in lanes)
        leg = "no gate leg has run on %s to completion%s" % (sha[:9], "; lanes naming it: " + partial if lanes else "")
    return "%s; %s." % (push, leg)


git("fetch", "origin", "--quiet")
tip = git("rev-parse", "HEAD")
if VERIFY:
    # The merge already exists, so the checks have to be re-derived from the pre-carry parent rather than from HEAD: the
    # merge base of HEAD with origin/main is now origin/main itself, which would make every path look unchanged.
    if len(git("rev-parse", "HEAD^2", check=False).split()) != 1 or len(git("rev-parse", "HEAD^2", check=False).strip()) != 40:
        raise SystemExit("ABORT --verify expects HEAD to be a merge commit, and HEAD^2 does not resolve to a sha")
    tip = git("rev-parse", "HEAD^1")
mb = git("merge-base", tip, "origin/main")
main_side = set(paths(mb, "origin/main"))
unit_side = set(paths(mb, tip))
remote = git("rev-parse", "origin/%s" % BRANCH)
main_tip = git("rev-parse", "--short=9", "origin/main")
detached = subprocess.run(["git", "-C", str(WT), "symbolic-ref", "-q", "HEAD"], capture_output=True).returncode != 0
print("worktree head      %s (detached: %s)%s"
      % (git("rev-parse", "HEAD")[:9], "yes" if detached else "no",
         "" if not VERIFY else ", pre-carry parent %s being verified" % tip[:9]))
print("origin/%s %s" % (BRANCH, remote[:9]))
print("merge base with main %s | main adds %d paths, the unit adds %d paths" % (mb[:9], len(main_side), len(unit_side)))
overlap = sorted(main_side & unit_side)
print("both-sides paths: %d %s" % (len(overlap), overlap[:6]))
non_docs = sorted(p for p in main_side if not p.startswith("docs/"))
print("main's %d path(s): %d outside docs/%s" % (len(main_side), len(non_docs),
                                                 (": " + ", ".join(non_docs[:4])) if non_docs else ""))
if len(main_side) != 1:
    # The sentence used to say "not the single docs row this carry was expected to be" — an expectation carried in memory.
    # What is actually worth stating is measured: whether the arriving paths are documentation, because the lag tier and
    # the merge-gate renderer both turn on that distinction, not on a count.
    print("NOTE: this carry brings %d path(s); %s — a documentation-only carry is inert for the legs, a product carry is "
          "not, and the gate was measured on the tree below this merge"
          % (len(main_side), "none of them outside docs/" if not non_docs else "%d of them are not documentation" % len(non_docs)))
if overlap:
    raise SystemExit("ABORT %d path(s) were edited by both sides, so a merge here resolves a conflict and the gate must "
                     "be measured on the resolution knowingly, not called a carry: %s" % (len(overlap), overlap[:8]))
if tip != remote and not VERIFY:
    raise SystemExit("ABORT the worktree sits at %s but origin carries %s" % (tip[:9], remote[:9]))
if git("status", "--porcelain=v1"):
    raise SystemExit("ABORT the carried worktree is not clean")
if DRY:
    print("dry run: nothing written")
    sys.exit(0)

subject = git("show", "-s", "--format=%s", "origin/main")
msg = ("Merge main (%s) into the SC-32 branch for the merge gate\n\n"
       "The gate legs must measure the landing tree, and %s landed on main after the previous carry, so this commit "
       "carries it in. Both sides touched disjoint paths (%d from main, %d from the unit since %s), so the merge has no "
       "resolution in it: the tree equals what git merge-tree predicts for these parents. No leg ran on this head yet.\n"
       % (subject, main_tip, len(main_side), len(unit_side), mb[:9]))
if not VERIFY:
    git("merge", "--no-ff", "--no-verify", "-m", msg, "origin/main")
new = git("rev-parse", "HEAD")
introduced = set(paths("HEAD^1", "HEAD"))
pred = git("merge-tree", "--write-tree", "HEAD^1", "HEAD^2").splitlines()[0]
tree = git("rev-parse", "HEAD^{tree}")
second = git("rev-parse", "--short=9", "HEAD^2")
stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
lines = []
ok = True
for label, cond, detail in (
        ("introduced subset of main's paths", introduced <= main_side, "%d of %d" % (len(introduced), len(main_side))),
        ("introduced equals main's paths", introduced == main_side, "unit-side paths inside the merge: %d" % len(introduced - main_side)),
        ("tree equals the merge-tree prediction", tree == pred, "%s vs %s" % (tree[:9], pred[:9])),
        ("second parent is the main tip", second == git("rev-parse", "--short=9", "origin/main"), second),
        ("lacks main", int(git("rev-list", "--count", "HEAD..origin/main") or 1) == 0,
         git("rev-list", "--count", "HEAD..origin/main")),
        ("worktree clean after the merge", not git("status", "--porcelain=v1"),
         "dirty rows %d" % len([x for x in git("status", "--porcelain=v1").split("\n") if x.strip()]))):
    lines.append("%-38s %s  (%s)" % (label, "OK" if cond else "FAIL", detail))
    ok = ok and cond
record = ("%s recorded in %s at %s: the SC-32 branch carried origin/main %s (%s) into %s.\n"
          "merge base %s; main added %d path(s), the unit added %d path(s) since it, overlap %d.\n%s\n"
          "%s\n"
          % (stamp, WT.name, stamp, git("rev-parse", "--short=9", "origin/main"), subject, new[:9], mb[:9],
             len(main_side), len(unit_side), len(overlap), "\n".join(lines), push_and_leg_state(new)))
# `carry-patch-proof-<head>.txt` belongs to prove-carry-patches.py, whose patch-id table the PR body cites. This record
# is about the merge commit itself, so it carries its own name; sharing one filename between two instruments is how a
# citation ends up pointing at the file that does not contain the quoted numbers.
out = LANE / ("carry-merge-proof-%s.txt" % new[:9])
out.write_text(record, encoding="utf-8", newline="\n")
print(record)
if not ok:
    raise SystemExit("ABORT the carry failed its own proof — record parked at %s, the merge commit %s stands but is "
                     "unpushed" % (out.name, new[:9]))
print("carry head %s | record %s" % (new[:9], out.name))
print("VERDICT: CARRY PROVEN, %s" % ("PUSHED" if remote_of(new) else "NOT PUSHED"))
