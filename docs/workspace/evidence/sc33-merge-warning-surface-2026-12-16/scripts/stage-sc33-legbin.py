"""Stage the leg-binary repair into SC-33's own evidence folder: the four lane scripts, the probe, the recorders, and their transcripts.

Same contract the other staging tools on this line use, narrowed to what this change actually produced. A source that
carries carriage returns is refused rather than normalised, because a committed blob must read the same on a Linux runner
as here; an existing target whose bytes differ is reported and the run stops, because silently replacing committed evidence
destroys the record of what was measured the first time; every target must live inside this unit's folder; each copy is
read back and compared to its source.

`--add` puts them in git's index, `--commit` writes the commit, `--push` publishes it under an explicit refspec. The three
steps are separate on purpose: this host's rule is that a commit and a push never share one command, and a lane that can
stop between them is a lane whose commit can be inspected before it is visible.

Run: py -X utf8 stage-sc33-legbin.py [--add] [--commit] [--push]
"""
import pathlib
import subprocess
import sys

WT = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
SP = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
REL = pathlib.PurePosixPath("docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16")
UNIT = WT / REL
BRANCH = "line2/sc33-merge-warning-surface-2026-12-16"
DO_COMMIT = "--commit" in sys.argv
DO_ADD = "--add" in sys.argv or DO_COMMIT

FILES = [
    (SP / "run-gates-sc33.py", "scripts/run-gates-sc33.py"),
    (SP / "smoke-sc33-runner-2.py", "scripts/smoke-sc33-runner-2.py"),
    (SP / "prove-leg-binaries-sc33.py", "scripts/prove-leg-binaries-sc33.py"),
    (SP / "record-legbin-instruments-sc33.py", "scripts/record-legbin-instruments-sc33.py"),
    (SP / "test-record-controls-sc33.py", "scripts/test-record-controls-sc33.py"),
    (SP / "record-controls-sc33.py", "scripts/record-controls-sc33.py"),
    # The tool that makes this commit is committed with its output, the way the other lane scripts are: a reader who
    # wants to know how a record got into the unit must be able to re-run the thing that put it there, and a staging tool
    # that exists only on one machine is not evidence of anything.
    (SP / "stage-sc33-legbin.py", "scripts/stage-sc33-legbin.py"),
    (SP / "leg-binaries-sc33-probe.txt", "logs/leg-binaries-sc33-probe.txt"),
    (SP / "instrument-legbin-probe.txt", "logs/instrument-legbin-probe.txt"),
    (SP / "instrument-legbin-smoke.txt", "logs/instrument-legbin-smoke.txt"),
    (SP / "instrument-record-controls.txt", "logs/instrument-record-controls.txt"),
]
# The rule is about records, not about files. A measurement that is already committed is immutable: replacing it silently
# destroys the evidence of what was measured the first time. Two scripts are the subject of this change, so an update to
# them is the point of the commit — but it is declared here by name, printed with both sizes, and a differing path that is
# not on this list still refuses. Loosening a guard is legitimate only when the guard's own text says what it now allows.
UPDATED = {"scripts/run-gates-sc33.py", "scripts/smoke-sc33-runner-2.py"}

fails = []


def git(*a):
    r = subprocess.run(["git", "-C", str(WT)] + list(a), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (r.stdout or "").strip(), r.returncode


cur, _ = git("rev-parse", "HEAD")
remote, _ = git("rev-parse", "origin/%s" % BRANCH)
dirty_before = [l for l in git("status", "--porcelain")[0].splitlines() if l.strip()]
print("worktree head %s, origin/%s %s, %d modified path(s) before staging" % (cur[:9], BRANCH, remote[:9], len(dirty_before)))

DO_PUSH_ONLY = ("--push" in sys.argv) and not DO_ADD
if DO_PUSH_ONLY:
    # A commit and a push are separate steps on this host, which means the push step has to be able to run on a tip that
    # is already committed. Its guard is therefore the opposite of the staging guard: origin is *expected* to lag, and what
    # has to hold is that it lags by ancestry (a fast-forward) and that the commit being published contains exactly the
    # bytes this folder holds. Without the byte check, --push could publish a tip built from a different tree than the one
    # the transcripts were measured from.
    pbad = []
    if dirty_before:
        pbad.append("the worktree is not clean: %s" % dirty_before[:3])
    if subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", remote, cur]).returncode != 0:
        pbad.append("origin/%s %s is not an ancestor of HEAD %s, so this push is not a fast-forward" % (BRANCH, remote[:9], cur[:9]))
    for src, tgt in FILES:
        shown = subprocess.run(["git", "-C", str(WT), "show", "HEAD:%s" % (REL / pathlib.PurePosixPath(tgt))],
                               capture_output=True).stdout
        if shown != src.read_bytes():
            pbad.append("%s in HEAD differs from the local source, so the commit does not carry this measurement" % tgt)
    if pbad:
        print("ABORT (nothing pushed)")
        for b in pbad:
            print("  ! %s" % b)
        sys.exit(1)
    print("pre-push: clean tree, origin is an ancestor, all %d committed blobs byte-identical to their sources" % len(FILES))
    p, rc = git("push", "origin", "HEAD:refs/heads/%s" % BRANCH)
    print("push rc=%d %s" % (rc, (p or "")[-200:]))
    if rc:
        sys.exit(1)
    after, _ = git("rev-parse", "origin/%s" % BRANCH)
    anc = subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", cur, after]).returncode == 0
    print("origin/%s now %s | committed tip %s is its ancestor: %s" % (BRANCH, after[:9], cur[:9], anc))
    if after != cur or not anc:
        print("ABORT the push did not land the committed tip on the branch")
        sys.exit(1)
    print("VERDICT: LEG-BINARY REPAIR PUSHED")
    sys.exit(0)

if subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", remote, cur]).returncode != 0:
    # Equality with origin is the wrong demand: a lane may hold more than one evidence commit and publish them together,
    # and the first version of this guard refused exactly that ordinary state. What must hold is that HEAD contains
    # everything origin carries, so nothing published is being dropped — divergence, not distance, is the danger.
    fails.append("origin/%s %s is not inside HEAD %s; reconcile the divergence before staging more evidence" % (BRANCH, remote[:9], cur[:9]))
elif cur != remote:
    print("HEAD is %d commit(s) ahead of origin/%s (unpushed local work, which this tool's --push step publishes)"
          % (int(subprocess.run(["git", "-C", str(WT), "rev-list", "--count", "%s..%s" % (remote, cur)],
                                capture_output=True, text=True).stdout.strip() or "0"), BRANCH))
if dirty_before:
    # Not "report and continue": a pre-existing modification would be indistinguishable from this run's work in the
    # commit's path list, and a lane whose evidence commit contains an unattributed path cannot be cited.
    fails.append("the worktree already holds %d modified path(s) before staging: %s" % (len(dirty_before), dirty_before[:3]))

for src, tgt in FILES:
    if not src.is_file() or src.stat().st_size == 0:
        fails.append("%s is missing or empty — produce the record before staging it" % src.name)
        continue
    data = src.read_bytes()
    if data.count(b"\r"):
        fails.append("%s carries %d CRs; committed blobs must be LF" % (src.name, data.count(b"\r")))
    out = UNIT / pathlib.PurePath(tgt)
    if not str(tgt).startswith(("scripts/", "logs/")):
        fails.append("%s would land outside scripts/ or logs/" % tgt)
    if out.exists() and out.read_bytes() != data:
        if tgt in UPDATED:
            print("  UPDATE   %-44s committed %d B -> source %d B (declared: this change repairs the instrument)"
                  % (tgt, len(out.read_bytes()), len(data)))
            continue
        print("  DIFFERS  %-44s committed %d B vs source %d B" % (tgt, len(out.read_bytes()), len(data)))
        fails.append("%s already exists with different bytes; reconcile by hand, do not overwrite committed evidence" % tgt)

if fails:
    print("ABORT (nothing copied)")
    for f in fails:
        print("  ! %s" % f)
    sys.exit(1)

# Plan first, write second. The first version of this tool compared each target *after* copying it, so its "dry run"
# printed ten identical lines about files it had already written and then said nothing would be staged — a reader who
# trusted the word dry would have been shown a worktree they thought was untouched.
plan = []
for src, tgt in FILES:
    out = UNIT / pathlib.PurePath(tgt)
    data = src.read_bytes()
    state = "same already" if out.exists() and out.read_bytes() == data else (
        "would update" if out.exists() else "new")
    plan.append((tgt, len(data), state))
for tgt, n, state in plan:
    print("  %-12s %-44s %7d B" % (state, tgt, n))
print("planned %d files under %s" % (len(plan), REL))

if not DO_ADD:
    print("dry run: guards passed, nothing written; re-run with --add to copy and stage")
    sys.exit(0)

for src, tgt in FILES:
    out = UNIT / pathlib.PurePath(tgt)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(src.read_bytes())
back = [(t, (UNIT / pathlib.PurePath(t)).read_bytes() == s.read_bytes()) for s, t in FILES]
for t, ok in back:
    print("  %-9s %s" % ("identical" if ok else "MISMATCH", t))
if not all(ok for _t, ok in back):
    print("ABORT a copy did not round-trip byte-identically")
    sys.exit(1)
print("copied %d files, all round-trip byte-identical" % len(back))

a, rc = git("add", "--", *(str(REL / p) for _s, p in FILES))
if a:
    print("add stdout: %s" % a[:300])
if rc:
    print("ABORT git add rc %d" % rc)
    sys.exit(1)
st = git("status", "--porcelain")[0]
staged = [l[3:] for l in st.splitlines() if l[:2] in ("A ", "M ")]
untracked = [l[3:] for l in st.splitlines() if l.startswith("??")]
outside = [l for l in staged if not l.startswith(str(REL))]
print("staged %d, untracked %d" % (len(staged), len(untracked)))
if untracked or outside:
    print("ABORT stray paths: untracked %s, outside the unit %s" % (untracked[:3], outside[:3]))
    sys.exit(1)
targets = set(str(REL / p) for _s, p in FILES)
stray = [l for l in staged if l not in targets]
quiet = [tgt for src, tgt in FILES
         if str(REL / tgt) not in staged
         and subprocess.run(["git", "-C", str(WT), "show", "HEAD:%s" % (REL / pathlib.PurePosixPath(tgt))],
                            capture_output=True).stdout != src.read_bytes()]
print("staged %d of %d planned; %d already in HEAD byte-identical"
      % (len(staged), len(FILES), len(FILES) - len(staged)))
if stray or quiet:
    # The old rule demanded staged == planned, which is true only of a lane's first evidence commit. A follow-up is
    # supposed to stage fewer paths, so the real requirement is stated twice: nothing outside the plan is staged, and
    # every planned file that is not staged is *provably* already in the tree with the same bytes.
    print("ABORT staged outside the plan: %s; staged-short and not already committed: %s" % (stray[:3], quiet[:3]))
    sys.exit(1)
if not staged:
    print("ABORT nothing to stage — every planned file is already committed, so this step would write an empty commit")
    sys.exit(1)
if not DO_COMMIT:
    print("staged in git, not committed; re-run with --commit")
    sys.exit(0)

msg = ("sc33(evidence): resolve each leg's program before the window and prove a leg that cannot is unfinished\n"
       "#2480's carried9 waited an hour for a RAM window and then died entering leg E on FileNotFoundError [WinError 2]:\n"
       "the chain is spawned through Win32_Process Create, which is CreateProcess, and CreateProcess runs no PATHEXT\n"
       "search, so a bare npm or npx is not an executable to it. The SC-33 runner had the same shape and only censused\n"
       "that npm existed somewhere. run-gates-sc33.py now resolves each leg program in leg() and again as a pre-window\n"
       "census that refuses with rc 2, an unresolvable leg writes legX_NOBIN and no legX_exit= marker so every consumer\n"
       "reads the lane as unfinished, and the chain returns 7 instead of claiming RED for a program that never started.\n"
       "Proven by prove-leg-binaries-sc33.py (45 checks, 3 planted mutants each convicted), by smoke-sc33-runner-2.py\n"
       "which now scripts the ancestry commands it depends on and adds a run where npm will not resolve (rc 2, no legs,\n"
       "no WINDOW_OPEN), and by record-legbin-instruments-sc33.py, whose own controls show it refusing a transcript whose"
       " verdict does not agree with its exit code.")
if "--message" in sys.argv:
    # A follow-up commit on the same lane carries fewer paths than the first, so it must not reuse the first commit's
    # sentence. The override is a file rather than a command-line string: this host's shell eats backticks and mangles
    # quotes, and a message written through a file is the same bytes every reader sees.
    mf = pathlib.Path(sys.argv[sys.argv.index("--message") + 1])
    msg = mf.read_text(encoding="utf-8").rstrip("\n")
    print("commit message taken from %s (%d B)" % (mf.name, len(mf.read_bytes())))
c, rc = git("commit", "-m", msg)
print("commit rc=%d\n%s" % (rc, c[:400]))
if rc:
    sys.exit(1)
new = git("rev-parse", "HEAD")[0]
par = git("rev-parse", "HEAD^")[0]
names = git("diff", "--name-only", "%s..%s" % (cur, new))[0].splitlines()
print("new tip %s parent==%s: %s | %d paths, all under the unit folder: %s"
      % (new[:9], cur[:9], par == cur, len(names), all(n.startswith(str(REL)) for n in names)))
# The count is not required to equal len(FILES): a follow-up commit on the same lane legitimately carries fewer paths,
# because the earlier files are already committed and identical. What must never happen is a step that touches anything
# outside this unit's evidence folder, or a step whose parent is not the tip that was measured.
if par != cur or not all(n.startswith(str(REL)) for n in names) or not names:
    print("ABORT the commit is not a documentation-only step above the measured tip")
    sys.exit(1)
if "--push" in sys.argv:
    p, rc = git("push", "origin", "HEAD:refs/heads/%s" % BRANCH)
    print("push rc=%d %s" % (rc, (p or "")[-200:]))
    if rc:
        sys.exit(1)
    after = git("rev-parse", "origin/%s" % BRANCH)[0]
    anc = subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", cur, after]).returncode == 0
    print("origin/%s now %s | previous tip %s is its ancestor: %s" % (BRANCH, after[:9], cur[:9], anc))
    if after != new or not anc:
        print("ABORT the push did not land fast-forward on the measured tip")
        sys.exit(1)
    print("VERDICT: LEG-BINARY REPAIR COMMITTED AND PUSHED")
else:
    print("VERDICT: LEG-BINARY REPAIR COMMITTED (not pushed; re-run with --push)")
