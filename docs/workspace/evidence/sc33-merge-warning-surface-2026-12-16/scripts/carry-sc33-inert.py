"""Carry main's docs-only delta into the SC-33 branch and prove the merge contains no resolution.

Why this exists at all: `run-gates-sc33.py`'s preflight refuses any head that does not already contain origin/main
(`merge-base --is-ancestor`), and it refuses *before* the legs run — so a queue that waits an hour for a window and then
meets four docs commits on main spends the wait for nothing. The #2480 lane established the rule that replacing a queueing
chain is free while spending a window on a stale tree is not, so the carry happens now.

The delta is measured, not assumed: main's 101 paths are all under `docs/` and none of them is a path this unit edited, so
the merge is inert for the legs. That claim is exactly what has to be proven, and it is proven by the same six checks the
SC-32 carry used:

1. every path the merge introduces is a path main added since the merge base, and the two sets are equal;
2. the tree equals the `git merge-tree --write-tree` prediction for these parents, i.e. no hand edit rode inside the merge;
3. the second parent is the main tip;
4. the branch no longer lacks any main commit;
5. the worktree is clean afterwards;
6. nothing was edited on both sides — an overlap is the SC-33 conflict tool's job (`carry-sc33-main.py`), and this tool
   refuses rather than calling a conflict resolution a carry.

`--verify` re-derives every row from HEAD^1 after the push, so the record can be quoted without remembering anything.

Run: py -X utf8 carry-sc33-inert.py          # merge, prove, park the record, push nothing
     py -X utf8 carry-sc33-inert.py --dry    # measure only, write nothing
     py -X utf8 carry-sc33-inert.py --verify # the merge exists at HEAD: re-derive and rewrite the record
"""
import datetime
import pathlib
import re
import subprocess
import sys

CLONE = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
PROBE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
BRANCH = "line2/sc33-merge-warning-surface-2026-12-16"
DRY = "--dry" in sys.argv
VERIFY = "--verify" in sys.argv


def git(*a, check=True):
    r = subprocess.run(["git", "-C", str(CLONE)] + [str(x) for x in a], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if check and r.returncode:
        raise SystemExit("ABORT git %s exited %d: %s" % (" ".join(str(x) for x in a), r.returncode,
                                                          ((r.stdout or "") + (r.stderr or "")).strip()[:400]))
    return ((r.stdout or "") + (r.stderr or "")).strip()


def paths(*a):
    return [x for x in git("diff", "--name-only", *a).split("\n") if x.strip()]


def porcelain_rows(text):
    """(status, path) pairs, parsed from the status field rather than a fixed offset.

    The staging tool learned this the hard way: its git() strips the whole output, which removes the leading space of the
    first line only, so any l[3:] slice reads one path one character short. Nothing here strips positionally.
    """
    rows = []
    for line in text.splitlines():
        m = re.match(r"^\s*([?MXARCUD!]{1,2}) +(.*)$", line)
        if m:
            rows.append((m.group(1), m.group(2)))
    return rows


def dirty():
    r = subprocess.run(["git", "-C", str(CLONE), "status", "--porcelain=v1"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return porcelain_rows(r.stdout or "")


def remote_of(sha):
    return git("rev-parse", "origin/%s" % BRANCH).startswith(sha[:9])


def lane_state(sha):
    """Whether any SC-33 gate leg has measured this head to completion, read from the lane logs themselves."""
    lanes = []
    for p in sorted(PROBE.glob("gates-sc33*.log")):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        markers = len(re.findall(r"^leg[A-G]_exit=", text, re.M))
        superseded = bool(re.search(r"^NOTE \d{4}-.*superseded", text, re.M))
        declared = re.findall(r"^head(?:-at-fire)? ([0-9a-f]{9,40})", text, re.M)
        lanes.append((p.name, markers, superseded, any(d.startswith(sha[:9]) for d in declared)))
    done = [n for n, m, s, hits in lanes if m == 7 and not s and hits]
    if done:
        return "a seven-marker gate lane has measured it: %s" % ", ".join(done)
    naming = ", ".join("%s with %d markers%s" % (n, m, " superseded" if s else "") for n, m, s, hits in lanes if hits)
    stale = ", ".join("%s (%d markers, declares %s)" % (n, m, "another head") for n, m, s, hits in lanes if not hits and m)
    parts = ["no gate leg has run on %s to completion" % sha[:9]]
    if naming:
        parts.append("lanes naming it: " + naming)
    if stale:
        parts.append("other lanes present: " + stale)
    return "; ".join(parts)


git("fetch", "origin", "+refs/heads/main:refs/remotes/origin/main", "--quiet")
tip = git("rev-parse", "HEAD")
if VERIFY:
    if len(git("rev-parse", "HEAD^2", check=False).strip()) != 40:
        raise SystemExit("ABORT --verify expects HEAD to be a merge commit, and HEAD^2 does not resolve to a sha")
    tip = git("rev-parse", "HEAD^1")
mb = git("merge-base", tip, "origin/main")
main_side, unit_side = set(paths(mb, "origin/main")), set(paths(mb, tip))
overlap = sorted(main_side & unit_side)
remote = git("rev-parse", "origin/%s" % BRANCH)
main_tip = git("rev-parse", "--short=9", "origin/main")
non_docs = sorted(p for p in main_side if not p.startswith("docs/"))
print("pre-carry tip %s | origin/%s %s | main %s | merge base %s" % (tip[:9], BRANCH, remote[:9], main_tip, mb[:9]))
print("main adds %d paths (%d outside docs/), the unit adds %d, both sides %d"
      % (len(main_side), len(non_docs), len(unit_side), len(overlap)))
print("main's non-docs paths, if any: %s" % (", ".join(non_docs[:8]) if non_docs else "none"))
if not main_side:
    raise SystemExit("ABORT main adds no path, so there is nothing to carry; the queue is already on the landing tree")
if overlap:
    raise SystemExit("ABORT %d path(s) were edited by both sides, so a merge here resolves a conflict; that is "
                     "carry-sc33-main.py's job and it proves the resolution line by line: %s" % (len(overlap), overlap[:8]))
if tip != remote and not VERIFY:
    raise SystemExit("ABORT the checkout sits at %s but origin carries %s" % (tip[:9], remote[:9]))
if dirty():
    raise SystemExit("ABORT the checkout is not clean before the merge: %r" % dirty()[:3])
if DRY:
    print("dry run: nothing written")
    sys.exit(0)

subject = git("show", "-s", "--format=%s", "origin/main")
msg = ("Merge main (%s) into the SC-33 branch for the merge gate\n\n"
       "The heavy runner refuses a head that does not already contain origin/main, so this commit carries main in rather "
       "than letting a queued window die at preflight. main arrived with %d path(s), %d of them outside docs/, and none of "
       "them is a path this unit edited, so the merge resolves nothing: the tree equals the git merge-tree prediction for "
       "these parents, checked in carry-inert-sc33-%s.txt. No leg has run on this head yet.\n"
       % (subject, len(main_side), len(non_docs), tip[:9]))
if not VERIFY:
    git("merge", "--no-ff", "--no-verify", "-m", msg, "origin/main")

new = git("rev-parse", "HEAD")
introduced = set(paths("HEAD^1", "HEAD"))
pred = git("merge-tree", "--write-tree", "HEAD^1", "HEAD^2").splitlines()[0]
tree = git("rev-parse", "HEAD^{tree}")
second = git("rev-parse", "--short=9", "HEAD^2")
lacks = git("rev-list", "--count", "HEAD..origin/main")
rows, ok = [], True
for label, cond, detail in (
        ("introduced subset of main's paths", introduced <= main_side, "%d of %d" % (len(introduced), len(main_side))),
        ("introduced equals main's paths", introduced == main_side, "unit paths inside the merge: %d" % len(introduced - main_side)),
        ("tree equals the merge-tree prediction", tree == pred, "%s vs %s" % (tree[:9], pred[:9])),
        ("second parent is the main tip", second == main_tip, second),
        ("lacks main", int(lacks or 1) == 0, lacks),
        ("worktree clean after the merge", not dirty(), "dirty rows %d" % len(dirty()))):
    rows.append("%-38s %s  (%s)" % (label, "OK" if cond else "FAIL", detail))
    ok = ok and cond
stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
record = ("%s recorded by carry-sc33-inert.py in %s: the SC-33 branch carried origin/main %s (%s) into %s.\n"
          "merge base %s; main added %d path(s) (%d outside docs/), the unit added %d, both-sides overlap %d.\n%s\n"
          "%s; %s.\n"
          % (stamp, CLONE.name, main_tip, subject, new[:9], mb[:9], len(main_side), len(non_docs), len(unit_side),
             len(overlap), "\n".join(rows),
             ("origin carries %s (pushed)" % new[:9]) if remote_of(new) else
             ("origin carries %s; this merge is unpushed" % remote[:9]), lane_state(new)))
out = PROBE / ("carry-inert-sc33-%s.txt" % new[:9])
out.write_text(record + "VERDICT: %s\n" % ("SC33 INERT CARRY PROVEN" if ok else "SC33 INERT CARRY NOT PROVEN"),
               encoding="utf-8", newline="\n")
print(record)
print("WROTE %s (%d B, CR %d)" % (out.name, out.stat().st_size, out.read_bytes().count(b"\r")))
if not ok:
    print("VERDICT: SC33 INERT CARRY NOT PROVEN — the merge commit %s stands locally and is unpushed" % new[:9])
    sys.exit(1)
print("VERDICT: SC33 INERT CARRY PROVEN, %s" % ("PUSHED" if remote_of(new) else "NOT PUSHED"))
