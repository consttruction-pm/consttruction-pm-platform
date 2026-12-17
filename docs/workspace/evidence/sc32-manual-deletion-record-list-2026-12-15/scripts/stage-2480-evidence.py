"""Stage #2480's gate instruments and evidence logs into the unit's own evidence folder.

Runs *after* a carried lane finishes its legs, and finds that lane instead of being told its name: every relaunch renames the
log (`carried5` -> `carried8`), and a pinned identity string here is exactly the defect `launch-carried.ps1` was written to
remove. So the lane is discovered by content — the newest `gates-2480-carriedN.log` that carries seven `legX_exit=` markers
*and* its terminal `VERDICT: CARRIED GATES PASS` — and the head whose records get staged is read out of that log's own
`head <sha>` line, then required to equal the worktree head and what `origin` carries.

Guards, in order: a lane with fewer than seven markers may only join the bundle if it was annotated `superseded` rather than
deleted; the worktree must be clean; the declared head must be the current head and origin's head; the head-derived records
must exist, and when one is missing the message names the instrument to run rather than dropping the file quietly; every
source must be non-empty and CR-free; an existing target with different bytes is reported, never overwritten. Copies only —
pass --add to stage them in git, --commit to write the commit, --push to publish it under an explicit refspec.

Run: py -X utf8 stage-2480-evidence.py [--add] [--commit] [--push]
"""
import pathlib
import re
import subprocess
import sys

MS = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
SP = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
WT = MS / "wt-2480"
REL = pathlib.PurePosixPath("docs/workspace/evidence/sc32-manual-deletion-record-list-2026-12-15")
EVID = WT / REL
BRANCH = "line2/sc32-manual-deletion-record-list-2026-12-15"
DO_COMMIT = "--commit" in sys.argv
DO_ADD = "--add" in sys.argv or DO_COMMIT
fails = []
FATE = re.compile(r"^(CEILING |ABORT |DIED |EXIT rc=)", re.M)
# The subject this tool commits under, and the only subject whose presence above the witnessed head is legal.
EVIDENCE_SUBJECT = "sc32(evidence): commit the #2480 gate instruments"


def git(*a):
    r = subprocess.run(["git", "-C", str(WT)] + list(a), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (r.stdout or "").strip(), r.returncode


def porcelain_rows(text):
    #PORCELAIN_ROWS_START
    """(status, path) pairs from `git status --porcelain`.

    Why this exists instead of `l[3:]`: `git()` calls `.strip()` on the whole output, which deletes the leading space of
    the FIRST status line only. A fixed offset therefore misreads exactly one path - by one character - and the
    consequence is not cosmetic: the dirt guard labels a bundle-owned file "somebody else's worktree" and refuses a run
    it is itself allowed to repair, and the post-`add` count drops a staged path, so `staged N paths for M planned
    files` aborts a correct commit. Parsing the status field is immune to whichever line happens to sort first.
    """
    rows = []
    for line in text.splitlines():
        m = re.match(r"^\s*([?MXARCUD!]{1,2}) +(.*)$", line)
        if m:
            rows.append((m.group(1), m.group(2)))
    return rows
    #PORCELAIN_ROWS_END


def staged_delta_problems(staged, expected, amend_targets=None):
    #STAGED_DELTA_START
    """Refusals for the gap between what `git add` staged and what this run planned to change.

    The rule this replaces demanded `len(staged) == len(FILES)`, which is only true for a bundle in which every target
    is new. On a re-run over a partially committed bundle - the normal case, because head-bound records move while the
    static sources sit still - 23 of 77 paths stage and a correct commit is refused as though the tool had lost files.
    What has to hold is narrower and stronger: the staged set must equal the set of targets whose committed blob
    differs from its source, it must not be empty (an empty commit would be a fabricated marker in the history), and
    when an unpublished evidence commit is being amended the staged set must stay inside that commit's own delta.
    """
    problems = []
    got = set(staged)
    want = set(expected)
    if not want:
        problems.append("nothing to stage: every planned file already matches its committed blob, so this run would "
                        "create an empty commit")
    if got != want:
        problems.append("staged %d paths but %d planned files differ from their committed blobs; the delta this tool "
                        "would commit is not the delta it measured (%s)"
                        % (len(got), len(want), sorted(got ^ want)[:4]))
    if amend_targets is not None and not got <= set(amend_targets):
        problems.append("the amend staged %d path(s) outside the evidence commit's own delta (%d allowed): %s"
                        % (len(got - set(amend_targets)), len(set(amend_targets)), sorted(got - set(amend_targets))[:4]))
    return problems
    #STAGED_DELTA_END


def carried_logs():
    """Every queue log this folder holds, oldest lane name first, so the newest is the one that finished last."""
    hits = []
    for p in MS.glob("gates-2480-carried*.log"):
        m = re.fullmatch(r"gates-2480-carried(\d+)\.log", p.name)
        if m:
            hits.append((int(m.group(1)), p))
    return [p for _n, p in sorted(hits)]


logs = carried_logs()
if not logs:
    print("ABORT no gates-2480-carriedN.log exists, so no lane has been queued from this folder")
    sys.exit(1)

measured = None
for p in reversed(logs):
    txt = p.read_text(encoding="utf-8", errors="replace")
    exits = re.findall(r"^leg([A-G])_exit=(\S+)", txt, re.M)
    if len(exits) == 7 and len(set(k for k, _ in exits)) == 7 and re.search(r"^VERDICT: CARRIED GATES PASS$", txt, re.M):
        measured = (p, txt, exits)
        break

superseded = []
js = subprocess.run(["powershell", "-NoProfile", "-Command",
                     'Get-CimInstance Win32_Process -Filter "Name=\'python.exe\'" | '
                     'ForEach-Object { "$($_.ProcessId)|$($_.CommandLine)" }'],
                    capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
live_cmd = " ".join(l.split("|", 1)[1] for l in js.splitlines() if "gates-2480-carried" in (l or ""))
for p in logs:
    if measured and p == measured[0]:
        continue
    if re.search(re.escape(p.name), live_cmd):
        print("  skip %s: a python is queueing into it right now, so it is neither measured nor abandoned" % p.name)
        continue
    txt = p.read_text(encoding="utf-8", errors="replace")
    n = len(re.findall(r"^leg([A-G])_exit=", txt, re.M))
    verdict = (re.findall(r"^VERDICT: (.+)$", txt, re.M) or ["(none)"])[-1]
    if n:
        # A lane that ran legs is evidence whatever it concluded: a red rollup or a chain cut short at leg E is exactly
        # what a reader needs to see before trusting the one lane that did pass. Only a queue that never fired a leg is
        # worthless on its own, and that one has to say why it was abandoned.
        print("  keep %s: %d/7 legs, verdict %s" % (p.name, n, verdict[:40]))
        superseded.append(p)
    elif FATE.search(txt):
        # The runner declared its own ending, which is the whole point of the DIED/EXIT/CEILING lines: no hand-written
        # note is owed for a fate the file states, and inventing one would only add a sentence that can rot.
        print("  keep %s: 0/7 legs, fate declared as %r" % (p.name, [l for l in txt.split("\n") if FATE.match(l)][0][:56]))
        superseded.append(p)
    elif not re.search(r"^NOTE \d{4}-.*superseded", txt, re.M):
        fails.append("%s ran no leg and carries no `NOTE … superseded` line: an abandoned queue is either annotated or "
                     "staged, never dropped silently" % p.name)
    else:
        superseded.append(p)
if not measured:
    newest = logs[-1]
    nt = newest.read_text(encoding="utf-8", errors="replace")
    fails.append("no lane has seven leg markers with a PASS verdict; newest is %s with %d markers, %d WINDOW_OPEN, last "
                 "line %r — run the chain to completion before staging"
                 % (newest.name, len(re.findall(r"^leg([A-G])_exit=", nt, re.M)), nt.count("WINDOW_OPEN"),
                    [l for l in nt.split("\n") if l.strip()][-1][:70]))
    print("ABORT (nothing copied)")
    for f in fails:
        print("  ! %s" % f)
    sys.exit(1)

LOG, log, exits = measured
head = re.findall(r"^head ([0-9a-f]{40}) dirty=(\w+)", log, re.M)
fire = re.findall(r"^head-at-fire ([0-9a-f]{40}) tree=([0-9a-f]{40}) dirty=(\w+)", log, re.M)
if not head:
    fails.append("%s declares no head line" % LOG.name)
    head9 = "?"
else:
    head9 = head[-1][0][:9]
for k, rc in exits:
    if rc != "0":
        fails.append("leg %s exited %s" % (k, rc))

dirty, _ = git("status", "--porcelain")
# The abort itself waits for FILES: a previous attempt of this script can leave the bundle's own targets modified or
# untracked, and refusing on that would make the tool unable to repair a run it interrupted. Foreign dirt still aborts.
cur, _ = git("rev-parse", "HEAD")
remote, _ = git("rev-parse", "origin/%s" % BRANCH)
local_ref, _ = git("rev-parse", BRANCH)

# Exactly one state legitimately puts the worktree *above* the witnessed head: this tool's own evidence commit made by a
# previous invocation, which is the very thing `--push` exists to publish. Without this branch the runbook's "then a
# separate --push" is unreachable, because the guards below compare the lane's head to a HEAD that the last run moved.
# The recognition is deliberately narrow: the parent must be the head the lane measured and what origin carries, the
# subject must be this script's own, and every path between them must live under the unit's evidence folder. A product
# commit, another tool's commit, or a moved origin still fails the way it always did.
witness, already_committed, AMEND, amend_targets = cur, False, False, set()
if head and cur != head[-1][0]:
    par, _ = git("rev-parse", "HEAD^")
    subj, _ = git("show", "-s", "--format=%s", "HEAD")
    moved = git("diff", "--name-only", "%s..%s" % (par, cur))[0].splitlines()
    if (par == head[-1][0] and remote == par and subj.startswith(EVIDENCE_SUBJECT) and moved
            and all(n.startswith("docs/workspace/evidence/") for n in moved)):
        witness, already_committed = par, True
        print("worktree head %s is this tool's own evidence commit above the witnessed head %s (%d paths, all under the "
              "unit's evidence folder); identity guards run against the parent and the commit step is skipped"
              % (cur[:9], par[:9], len(moved)))
if head and witness != head[-1][0]:
    fails.append("log head %s is not the witnessed head %s" % (head9, witness[:9]))
# This checkout is deliberately detached at the head origin carries: the *branch ref* is checked out in the sibling
# worktree `cubi-line2-sc32` and sits at the pre-carry head, so asking which branch we are on answers nothing. What has
# to hold is that this HEAD is exactly what origin carries, and the push below is an explicit refspec for that reason.
if remote != witness:
    fails.append("witnessed head %s is not origin/%s %s" % (witness[:9], BRANCH, remote[:9]))


def committed_blob(tgt):
    return subprocess.run(["git", "-C", str(WT), "show",
                           "HEAD:%s" % (REL / pathlib.PurePath(tgt)).as_posix()], capture_output=True).stdout


def committed_drift():
    """Staged targets whose committed bytes are not the current source bytes.

    Publishing is only honest if the blobs being pushed are the ones the instruments produced now; a record edited after
    the commit would otherwise ship as if it were current. An empty list means the commit already carries today's bytes.
    """
    return [tgt for src, tgt in FILES if committed_blob(tgt) != src.read_bytes()]


def publish(tip):
    # `git()` keeps stdout only, and a failed push writes its reason to stderr: printing `push rc=128` with nothing else
    # leaves the next session to guess between auth, transport and a moved remote. So this one call captures both.
    r = subprocess.run(["git", "-C", str(WT), "push", "origin", "HEAD:refs/heads/%s" % BRANCH],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print("push rc=%d %s" % (r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()[-400:]))
    if r.returncode:
        return 1
    after = git("rev-parse", "origin/%s" % BRANCH)[0]
    anc = subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", witness, after]).returncode == 0
    print("origin/%s now %s | witnessed head %s is its ancestor: %s" % (BRANCH, after[:9], witness[:9], anc))
    if after != tip or not anc:
        print("ABORT the push did not land this commit fast-forward on the witnessed head")
        return 1
    print("VERDICT: EVIDENCE COMMITTED AND PUSHED")
    return 0

# A landing proof taken against an older main proves the merge the branch no longer faces. The staged name follows the
# branch head because `preflight-stage-files.py` interpolates exactly `% head9`; a second `% main9` scheme would make that
# preflight certify a file this tool never asks for. So the honesty lives in the record's own provenance line, and the
# runbook requires this file to be regenerated against the then-current origin/main immediately before staging.
# (source, target name relative to the evidence folder) — the head-bound records take their sha from the discovered lane,
# so a relaunch that moves the head cannot stage a stale record under a current name.
FILES = [
    (MS / "run-gates-2480-carried3.py", "scripts/run-gates-2480-carried.py"),
    (MS / "launch-carried.ps1", "scripts/launch-carried.ps1"),
    (MS / "render-2480-carry-comment.py", "scripts/render-2480-carry-comment.py"),
    # patch-2480-body-1.py is deliberately not staged: it printed "already patched (idempotent no-op)" while the body
    # still described two-old heads. patch-2480-body-2.py re-measures from git and reads its own sentences back.
    (MS / "prove-2480-landing.py", "scripts/prove-2480-landing.py"),
    (MS / "prove-carry-patches.py", "scripts/prove-carry-patches.py"),
    (MS / "smoke-carried-runner.py", "scripts/smoke-carried-runner.py"),
    (MS / "carry-2480-main.py", "scripts/carry-2480-main.py"),
    # annotate-carried7.py is deliberately not staged: it hard-coded one lane, one head and one reason, and the fixed
    # prose it added contradicted the log it was appended to. annotate-superseded.py derives every clause from the log,
    # prints a clause only when the log supports it, and check_claims() parses the numbers back out of the finished
    # sentence and compares them to the counts the log yields (that file is staged under its own name further down).
    # Both records ship because an instrument without its own
    # refusal evidence is a claim: the selftest judges 15 states, and the control shows the record tool convicting a
    # mutant annotator whose only change is a removed idempotence guard.
    (MS / "record-annotate-selftest.py", "scripts/record-annotate-selftest.py"),
    (MS / "annotate-superseded-selftest.txt", "logs/annotate-superseded-selftest.txt"),
    (MS / "control-annotate-record.py", "scripts/control-annotate-record.py"),
    (MS / "record-annotate-control.py", "scripts/record-annotate-control.py"),
    (MS / "annotate-superseded-record-control.txt", "logs/annotate-superseded-record-control.txt"),
    (MS / "carried12-false-note.archived.txt", "logs/annotator-v1-false-note-carried12.txt"),
    (MS / "why-died-carried7.py", "scripts/why-died-lane.py"),
    (MS / "prove-died-path-carried.py", "scripts/prove-died-path-carried.py"),
    (MS / "mutant-died-carried8.py", "scripts/mutant-died-carried.py"),
    (MS / "scratch-died-path.log", "logs/died-path-selftest.log"),
    # The raw redirect file is CRLF because cmd.exe's `>` honours the child's own text-mode newline; committing it raw
    # would trip this script's CR guard and hide the point, so the instrument writes an LF transcript of it instead.
    (MS / "died-path-selftest-stdout.txt", "logs/died-path-selftest-stdout.txt"),
    (SP / "ci-census-sc33.py", "scripts/ci-census.py"),
    # The carried head's `test (3.x)` jobs went red in a runner-preparation step, and the census can only say which step
    # failed. This attributor fetches each failed log, requires the marker to be a registry answer, and refuses to call the
    # red pre-existing unless main's own push of the same commit shows the same step and the same marker.
    (SP / "blame-ci-red-carried15.py", "scripts/blame-ci-red.py"),
    (SP / ("ci-red-attribution-%s.txt" % head9), "logs/ci-red-attribution-%s.txt" % head9),
    (SP / ("ci-selftests-%s.txt" % head9), "logs/ci-instrument-selftests-%s.txt" % head9),
    (LOG, "logs/%s" % LOG.name),
    (MS / ("prove-2480-landing-%s.txt" % head9), "logs/landing-proof-%s.txt" % head9),
    (MS / ("carry-patch-proof-%s.txt" % head9), "logs/carry-patch-proof-%s.txt" % head9),
    (MS / ("ci-head-%s.txt" % head9), "logs/ci-head-%s.txt" % head9),
    (SP / ("render-selftest-%s.txt" % head9), "logs/render-selftest-%s.txt" % head9),
    # The parkers are what bind a record to the head it measured, so they ship with the bundle they fill. Without them a
    # reader has `logs/carry-patch-proof-<head>.txt` and no way to re-derive it: the instruments behind those records print
    # to stdout, and the head-bound filename was typed by hand.
    (MS / "park-record.py", "scripts/park-record.py"),
    (MS / "park-ci-selftests.py", "scripts/park-ci-selftests.py"),
    # The leg-binary resolution is the defect that ended carried9 inside its window, so the runner ships with the probe
    # that shows it fixed in the detached environment rather than only in a shell.
    (MS / "prove-leg-binaries-2480.py", "scripts/prove-leg-binaries.py"),
    (MS / "bin-probe-local.txt", "logs/bin-probe-local.txt"),
    (MS / "bin-probe-detached.txt", "logs/bin-probe-detached.txt"),
    (MS / "bin-probe-detached.leglog", "logs/bin-probe-detached-leglog.txt"),
    (MS / "bin-probe-detached.census", "logs/bin-probe-detached-census.txt"),
    (MS / "watch-carried.py", "scripts/watch-carried.py"),
    (MS / "test-launch-inconclusive.py", "scripts/test-launch-lane-probe.py"),
    (MS / "launch-probe-test.txt", "logs/launcher-branch-test.txt"),
    (MS / "patch-2480-body-2.py", "scripts/patch-2480-body-2.py"),
    # The body tool's Actions sentence was rewritten on the carried head, so its selftest ships with the sha of the bytes
    # it judged: a tally that names no version is quotable for a tool that no longer exists.
    (MS / "record-body-selftest.py", "scripts/record-body-selftest.py"),
    (MS / ("body-selftest-%s.txt" % head9), "logs/body-selftest-%s.txt" % head9),
    # The preflight used to default to a literal head, which after the carry meant certifying names for a tree that no
    # longer exists while calling the current records MISSING. Its guard and its transcript ship with the lane.
    (MS / "prove-preflight-head.py", "scripts/prove-preflight-head.py"),
    (MS / "preflight-head-guard.txt", "logs/preflight-head-guard.txt"),
    # One old lane log carried 8 CRLF pairs from pytest's progress bar, and the staging guard is right to refuse them.
    # The normaliser ships with its own before/after sha so the log's bytes are traceable rather than merely clean.
    (MS / "normalize-lane-log-cr.py", "scripts/normalize-lane-log-cr.py"),
    (MS / "cr-normalization-gates-2480-carried2.txt", "logs/cr-normalization-carried2.txt"),
    (MS / "selftest-carry-record.py", "scripts/selftest-carry-record.py"),
    (MS / ("selftest-carry-record-%s.txt" % head9), "logs/carry-record-selftest-%s.txt" % head9),
    # The lag rule is what lets a queue survive main's documentation train, so its instrument and its verdict travel with
    # the lane that was relaunched under it.
    (MS / "prove-lag-guard-2480.py", "scripts/prove-lag-guard.py"),
    (MS / "lag-guard-probe.txt", "logs/lag-guard-probe.txt"),
    (MS / "annotate-superseded.py", "scripts/annotate-superseded.py"),
    # The `web` check on this head is red at a browser step, so the attribution — same product tree as a green run minutes
    # earlier, proved by git and by both runs' own step tables — travels with the lane instead of being argued in prose.
    # Names are head-bound: if a relaunch moves the head, staging refuses on a missing source rather than citing a
    # measurement of a tree nobody landed.
    # Pinned to `43a556b5a` rather than to `% head9`, on purpose. These three artifacts are the attribution of one web CI
    # red that happened on one head; the carried head `74aebc8c8` has a green `web` and a green `typecheck (apps/web)`, so
    # head-binding these names would demand a failed transcript that does not exist and staging would either refuse or be
    # fed a fabricated one. The head-bound rule still holds for records that describe the *current* tree.
    (MS / "prove-web-red-43a556b5a.py", "scripts/prove-web-red.py"),
    (MS / "web-red-attribution-43a556b5a.txt", "logs/web-red-attribution-43a556b5a.txt"),
    (MS / "ci-43a556b5a-webci-failed.log", "logs/ci-web-failed-transcript-43a556b5a.txt"),
    (MS / "sc33-webci-failed-line.txt", "logs/sc33-webci-failed-line.txt"),
    # The census wording is now derived from the counts it measured, and the probe that proves both directions ships with
    # it; the compile census is what makes a syntax error cheap to find.
    (SP / "probe-census-shapes-sc33.py", "scripts/probe-census-shapes.py"),
    (SP / "census-shape-probe.txt", "logs/census-shape-probe.txt"),
    (MS / "check-instruments-carried.py", "scripts/check-instruments.py"),
    (MS / "instrument-compile-census.txt", "logs/instrument-compile-census.txt"),
    # The dirt guard used to slice every status line at a fixed offset while `git()` strips the whole output, so the first
    # path was read one character short and a file this bundle owns was reported as somebody else's dirt. The parse and
    # its control ship together: a guard fix with no planted before-state is just a claim.
    (MS / "prove-stage-dirt-parse.py", "scripts/prove-stage-dirt-parse.py"),
    (MS / ("dirt-parse-proof-%s.txt" % head9), "logs/dirt-parse-proof-%s.txt" % head9),
    # This script's own readiness check: it parses the FILES list out of this file, so it cannot drift from it, and it is
    # what makes a missing head-bound record a cheap failure rather than one discovered after a window.
    (MS / "preflight-stage-files.py", "scripts/preflight-stage-files.py"),
    # The tool that chose this folder's contents ships inside it. Without it a reviewer cannot check which lane was
    # discovered, which names are head-bound, or that `logs/ci-red-attribution-….txt` is really staged — the three
    # claims the body's sentences and the preflight now make about this list.
    (MS / "stage-2480-evidence.py", "scripts/stage-2480-evidence.py"),
]
for p in superseded:
    FILES.append((p, "logs/%s" % p.name))

# Dirt this script owns is a previous attempt of itself; dirt it does not own is somebody else's worktree, and copying
# evidence on top of that would make the commit a mixture of two authors.
targets = set(str(REL / pathlib.PurePath(t)) for _s, t in FILES)
foreign = [p for _s, p in porcelain_rows(dirty) if p not in targets]
if dirty:
    print("worktree carries %d change(s) before this run; %d of them are paths this bundle owns, %d are not"
          % (len(dirty.splitlines()), len(dirty.splitlines()) - len(foreign), len(foreign)))
if foreign:
    fails.append("worktree is not clean outside the bundle: %s" % foreign[:4])

HOWTO = {"prove-2480-landing": "py -X utf8 prove-2480-landing.py %s" % head9,
         # This hint used to name `carry-2480-main.py --verify`, which writes `carry-merge-proof-<head>.txt` - a different
         # file. A hint that points at the wrong instrument is how a following session "proves" a record it never made.
         "carry-patch-proof": "py -X utf8 park-record.py carry-patch-proof -- prove-carry-patches.py",
         "carry-merge-proof": "py -X utf8 carry-2480-main.py --verify",
         # The census tool's second argument is its *output path*, not a credential; the hint used to say `<token>`, and a
         # following session that obeyed it would write a record named after its own gh token.
         "ci-head": 'py -X utf8 ci-census-sc33.py %s ci-head-%s.txt 2480 --label "SC-32 (#2480)"' % (head9, head9),
         "render-selftest": "py -X utf8 park-record.py render-selftest --into ../sc33-probe -- "
                            "render-2480-carry-comment.py --selftest %s" % head9,
         "bin-probe": "spawn py -X utf8 prove-leg-binaries-2480.py detached through launch-binprobe.cmd",
         # The key has to be a substring of the *source* filename (`selftest-carry-record-<head>.txt`), not of the bundle
         # target (`logs/carry-record-selftest-<head>.txt`); the old key matched nothing, so the hint degraded to
         # "produce the record".
         "selftest-carry-record": "py -X utf8 park-record.py selftest-carry-record -- selftest-carry-record.py",
         "ci-red-attribution": "py -X utf8 park-record.py ci-red-attribution --into ../sc33-probe -- "
                               "blame-ci-red-carried15.py  # head and main are read, never typed",
         "ci-selftests": "py -X utf8 park-ci-selftests.py",
         "launcher-branch-test": "py -X utf8 test-launch-inconclusive.py",
         # The web-red trio is pinned to the head that actually had a red `web` check, so its hint must name that file
         # rather than interpolate the current head: a hint pointing at `prove-web-red-74aebc8c8.py` asks for a tool that
         # was never written, because this head's web check is green.
         "web-red-attribution": "py -X utf8 prove-web-red-43a556b5a.py",
         "sc33-webci-failed-line": "py -X utf8 prove-web-red-43a556b5a.py writes this extract from the SC-33 transcript",
         "43a556b5a-webci-failed": "gh run view <failed web run id> --repo <repo> --log-failed, then write it out through "
                                   "python with newline=\"\\n\" (a shell `>` on this host yields CRLF, which staging refuses)",
         "instrument-compile-census": "py -X utf8 check-instruments-carried.py",
         "dirt-parse-proof": "py -X utf8 park-record.py dirt-parse-proof -- prove-stage-dirt-parse.py",
         "census-shape-probe": "py -X utf8 probe-census-shapes-sc33.py"}
missing = []
for s, _t in FILES:
    if not s.exists() or s.stat().st_size == 0:
        hint = next((v for k, v in HOWTO.items() if k in s.name), "produce the record")
        missing.append("%s -> %s  (run: %s)" % (s.name, _t, hint))
if missing:
    fails.append("missing/empty sources:\n      %s" % "\n      ".join(missing))

if fails:
    print("ABORT (nothing copied)")
    for f in fails:
        print("  ! %s" % f)
    sys.exit(1)

print("lane %s carries 7 legs all exit 0, verdict %s, head %s == origin/%s; local branch ref is %s (held by the sibling "
      "sc32 worktree, so this checkout is detached on purpose); %d earlier lanes staged beside it as the queue's own "
      "record" % (LOG.name, re.findall(r"^VERDICT: (.+)$", log, re.M)[-1], head9, BRANCH, local_ref[:9], len(superseded)))
if fire:
    print("fire-time line present: head %s tree %s dirty %s" % (fire[0][0][:9], fire[0][1][:9], fire[0][2]))
else:
    print("NOTE no head-at-fire line: this lane predates that check; the renderer records it in prose")

if already_committed:
    # Reachable path for the runbook's separate --push: the bundle is already committed as HEAD, and origin still carries
    # its parent, so the commit is private. Two jobs remain — prove the committed blobs are today's bytes, and publish.
    drift = committed_drift()
    print("committed evidence re-read against current sources: %d paths, %d differ" % (len(FILES), len(drift)))
    if drift:
        for d in drift[:8]:
            print("  MOVED %s" % d)
    if not drift:
        if "--push" not in sys.argv:
            print("VERDICT: EVIDENCE ALREADY COMMITTED (guards passed, nothing to copy; re-run with --push to publish it)")
            sys.exit(0)
        sys.exit(publish(cur))
    if "--push" in sys.argv:
        print("ABORT the sources moved after the evidence commit; fold them in with --add --commit first, then push in a "
              "separate invocation — one run must not both rewrite a commit and publish it")
        sys.exit(1)
    if not (DO_ADD and DO_COMMIT):
        print("dry run: %d committed path(s) differ from their sources; --add --commit would amend the private commit "
              "and a separate --push would publish it" % len(drift))
        print("VERDICT: EVIDENCE ALREADY COMMITTED, SOURCES MOVED")
        sys.exit(0)
    AMEND = True
    # The commit-vs-source delta, not the worktree-vs-source delta, is what the amend will change: a previous attempt of
    # this script can leave the worktree already carrying today's bytes while HEAD still carries yesterday's.
    amend_targets = set(drift)
    print("origin carries the parent, so this commit is unpublished: the moved paths are amended into it rather than "
          "shipped as a second evidence commit that would put product-free edits above a head no lane measured")

tallies = {}
for k in ("F", "G"):
    blk = log.split("--- leg %s " % k, 1)
    if len(blk) > 1:
        blk = blk[1].split("leg%s_exit=" % k, 1)[0]
        tallies[k] = (re.findall(r"^\S* ?tests (\d+)$", blk, re.M), re.findall(r"^\S* ?fail (\d+)$", blk, re.M))
print("rollups read from the log: %s" % {k: ("tests %s fail %s" % v) for k, v in tallies.items()})

planned = []
for src, tgt in FILES:
    data = src.read_bytes()
    out = EVID / pathlib.PurePath(tgt)
    same = out.exists() and out.read_bytes() == data
    planned.append((src.name, tgt, len(data), data.count(b"\r"), "identical already" if same
                    else ("DIFFERS, would overwrite" if out.exists() else "new")))
print("planned copies:")
for nm, tg, n, cr, st in planned:
    print("  %-34s -> %-46s %6d B  CR %4d  %s" % (nm, tg, n, cr, st))
moved_targets = [p for p in planned if "overwrite" in p[4]]
if moved_targets and not AMEND:
    print("ABORT a target differs from its source; reconcile by hand, do not silently replace committed evidence")
    sys.exit(1)
if moved_targets:
    print("amend mode: %d target(s) already in the commit differ from their source and are rewritten into %s (%s)"
          % (len(moved_targets), cur[:9], ", ".join(n for n, _t, _s, _c, _st in moved_targets[:6])))
if any(cr for _n, _t, _s, cr, _st in planned):
    print("ABORT a source carries carriage returns; committed blobs must be LF, and autocrlf makes a CR-carrying file "
          "unreadable as evidence")
    sys.exit(1)

if not DO_ADD:
    print("dry run: guards passed and %d files would copy into %s" % (len(FILES), REL))
    sys.exit(0)

for src, tgt in FILES:
    out = EVID / pathlib.PurePath(tgt)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(src.read_bytes())
back = [(t, (EVID / pathlib.PurePath(t)).read_bytes() == s.read_bytes()) for s, t in FILES]
if not all(ok for _t, ok in back):
    print("ABORT a copy did not round-trip: %s" % [t for t, ok in back if not ok])
    sys.exit(1)
print("copied %d files, all round-trip byte-identical" % len(back))

st, _ = git("status", "--porcelain")
newp = [p for s, p in porcelain_rows(st) if s == "??"]
print("untracked after copy: %d" % len(newp))
a, rc = git("add", "--", *(str(REL / p) for _s, p in FILES))
if a:
    print("add stdout: %s" % a[:300])
if rc:
    print("ABORT git add rc %d" % rc)
    sys.exit(1)
st, _ = git("status", "--porcelain")
staged = [p for s, p in porcelain_rows(st) if s[0] in ("A", "M")]
outside = [l for l in staged if not l.startswith(str(REL))]
untracked = [p for s, p in porcelain_rows(st) if s == "??"]
print("staged %d, untracked %d" % (len(staged), len(untracked)))
for l in staged:
    print("  %s" % l)
if untracked:
    print("ABORT untracked files are present that this script did not stage: %s" % untracked[:4])
    sys.exit(1)
if outside:
    print("ABORT a staged path lies outside the unit's evidence folder: %s" % outside[:4])
    sys.exit(1)
# `committed_drift()` is the measured delta: targets whose committed blob is not today's source bytes. A re-run over a
# bundle that is already half committed legitimately stages only that set, so the count of FILES was never the right
# expectation - the equality of two sets is.
expected_delta = set(str(REL / pathlib.PurePath(t)) for t in committed_drift())
allow = set(str(REL / pathlib.PurePath(t)) for t in amend_targets) if AMEND else None
for p in staged_delta_problems(staged, expected_delta, allow):
    print("ABORT %s" % p)
    sys.exit(1)
if not DO_COMMIT:
    print("staged in git, not committed; re-run with --commit")
    sys.exit(0)

msg = (EVIDENCE_SUBJECT + " and the legs that ran on %s\n\n"
       "Seven legs (A-G) all exit 0 inside one RAM window on the carried head, measured from %s, which this script "
       "discovers by its own markers rather than by a name written into it. The queue's dead lanes stay in the folder\n"
       "annotated superseded rather than deleted, so a reader can see which windows were spent, and the two repairs that\n"
       "make a silent death attributable are staged with them: the launcher now spawns through cmd.exe so `> file 2>&1`\n"
       "is honoured, and the runner writes DIED plus the traceback plus a final EXIT rc= line. The merge-gate comment is\n"
       "rendered from logs/%s by scripts/render-2480-carry-comment.py, which refuses when a leg marker is missing, when a\n"
       "rollup contradicts the body, or when a path above the measured head is not documentation." % (head9, LOG.name,
                                                                                                      LOG.name))
c, rc = git("commit", *(["--amend"] if AMEND else []), "-m", msg)
print("%s rc=%d\n%s" % ("amend" if AMEND else "commit", rc, c[:400]))
if rc:
    sys.exit(1)
new = git("rev-parse", "HEAD")[0]
par = git("rev-parse", "HEAD^")[0]
names = git("diff", "--name-only", "%s..%s" % (witness, new))[0].splitlines()
print("new tip %s (detached) parent==witnessed head: %s | %d paths, all under docs/: %s"
      % (new[:9], par == witness, len(names), all(n.startswith("docs/") for n in names)))
if par != witness or not all(n.startswith("docs/") for n in names):
    print("ABORT the evidence commit is not a single documentation-only step above the measured head")
    sys.exit(1)
outside_new = [n for n in names if not n.startswith(str(REL))]
if outside_new:
    print("ABORT the %s touches paths outside the unit's evidence folder: %s"
          % ("amend" if AMEND else "commit", outside_new[:4]))
    sys.exit(1)
after_drift = committed_drift()
if after_drift:
    print("ABORT %d paths still differ from their sources after the %s: %s"
          % (len(after_drift), "amend" if AMEND else "commit", after_drift[:4]))
    sys.exit(1)
print("the %s tip %s carries all %d staged sources byte-identical to the files on disk"
      % ("amended" if AMEND else "new", new[:9], len(FILES)))
if "--push" in sys.argv:
    sys.exit(publish(new))
else:
    print("committed locally as %s; re-run with --push to publish it under the explicit refspec" % new[:9])
    print("VERDICT: EVIDENCE %s" % ("COMMIT AMENDED" if AMEND else "COMMITTED"))
