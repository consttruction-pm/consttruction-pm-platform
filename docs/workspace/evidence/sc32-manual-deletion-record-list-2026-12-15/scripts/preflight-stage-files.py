"""Pre-flight the staging tool's file list before a RAM window is spent, by reading the tool rather than copying it.

Why: `stage-2480-evidence.py` refuses when a source is missing or carries CRs, but it only reaches that check *after* it
has found a lane with seven green markers. On this host a window costs hours of queue, so discovering at staging time
that a head-bound record was never produced means the next attempt has to wait for another window. This reads the FILES
list straight out of the script's own source — a copy of the list would drift — substitutes the discovered head into the
head-bound names, and checks existence, size and newlines for each.

Run: py -X utf8 preflight-stage-files.py            # head read from the gate worktree
     py -X utf8 preflight-stage-files.py <head9>    # must agree with it, else the tool refuses
When the worktree sits on the bundle's own unpushed evidence commit, the head is that commit's parent: origin still
carries it, and it is the tree every head-bound record describes.
"""
import pathlib
import re
import subprocess
import sys

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
WT = LANE / "wt-2480"
SP = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
SRC = (LANE / "stage-2480-evidence.py").read_text(encoding="utf-8")

# A hard-coded default head ages the moment the branch is carried, and then this tool certifies the names for a tree
# staging will never pin while reporting the current records as MISSING. So the head is read from the same worktree
# `stage-2480-evidence.py` pins (head == worktree == origin), and an explicit argument has to agree with it.
EVIDENCE_SUBJECT = "sc32(evidence): commit the #2480 gate instruments"


def gg(*args):
    try:
        return subprocess.run(["git", "-C", str(WT)] + list(args), capture_output=True, text=True,
                              timeout=60).stdout.strip()
    except OSError:
        return ""


worktree = gg("rev-parse", "HEAD")
branch = (re.search(r'^BRANCH = "([^"]+)"', SRC, re.M) or [None, ""])[1]
origin = gg("rev-parse", "origin/%s" % branch) if branch else ""
parent = gg("rev-parse", "HEAD^") if worktree else ""
subject = gg("show", "-s", "--format=%s", "HEAD") if worktree else ""

# One state legitimately puts the worktree above the head the records are bound to: the bundle's own evidence commit, made
# by a previous run of the staging tool and not yet pushed. Then origin still carries the witnessed head, and the
# head-bound records describe that tree, so the preflight must certify those names and not a `%s` set for a commit whose
# evidence does not exist. The recognition is the same narrow test the staging tool applies.
witness = worktree
why = "worktree head"
if worktree and origin and parent == origin and subject.startswith(EVIDENCE_SUBJECT):
    witness, why = parent, "worktree head %s is the bundle's own evidence commit, so the records bind to its parent" % worktree[:9]

if len(sys.argv) > 1:
    head9 = sys.argv[1]
    if witness and not witness.startswith(head9):
        raise SystemExit("ABORT the requested head %s is not the head this bundle binds to (%s, from the %s); staging "
                         "pins head == worktree == origin, so this preflight would certify names it never checks"
                         % (head9, witness[:9], why))
elif witness:
    head9 = witness[:9]
else:
    raise SystemExit("ABORT no worktree head and no head argument: refusing to preflight against a remembered sha")

# Entries look like:  (MS / "name"),  (SP / ("name-%s" % head9)),  and the superseded-lane loop appends dynamically.
entries = re.findall(r'\((MS|SP) / \(?"([^"]+)"(?: % head9)?\)?', SRC)
if len(entries) < 20:
    raise SystemExit("ABORT only %d FILES entries parsed; the script's shape changed and this preflight is now blind"
                     % len(entries))

bad = []
print("pre-flight of %d staged sources, head %s" % (len(entries), head9))
print("head source: %s | worktree %s | origin/%s %s" % (why, worktree[:9] or "?", branch or "?", origin[:9] or "?"))
for side, name in entries:
    fn = name % head9 if "%s" in name else name
    if "LOG.name" in name or fn.startswith("%"):
        continue
    p = (LANE if side == "MS" else SP) / fn
    if p.name.startswith("gates-2480-carried"):   # the discovered lane, not a fixed file
        continue
    if not p.exists():
        print("  MISSING  %-44s (%s)" % (fn, side))
        bad.append(fn)
        continue
    n = p.stat().st_size
    cr = p.read_bytes().count(b"\r")
    note = ""
    if n == 0:
        note = "EMPTY"
        bad.append(fn)
    elif cr:
        note = "CR %d" % cr
        bad.append(fn)
    print("  %-12s %-44s %7d B %s" % ("ok" if not note else "PROBLEM", fn, n, note))

print("\nproblems: %d %s" % (len(bad), bad if bad else ""))
print("VERDICT: %s" % ("SOURCES READY FOR STAGING" if not bad else "STAGING WOULD REFUSE"))
sys.exit(0 if not bad else 1)
