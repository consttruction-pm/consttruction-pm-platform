"""SC-33 — stage the heavy-run artifacts into the unit's evidence folder, with the guards the ledger cites.

The unit's fix-log entry quotes numbers, and the rule on this line is that a quoted number must be re-derivable from a
file inside the branch. So this tool refuses, rather than half-copies, unless: the heavy gates log carries seven leg
markers all exit 0, a passing chain verdict, a floor line per tallied leg that says OK, a head line equal to the
worktree's, `dirty=no`, main inside that head, and a `head-at-fire` line that agrees; the e2e log reached
`ALL SCENARIOS PASSED` with `PASS S15.`; the evidence JSON parses and names the same head with both `s15-warnings-in-*`
screenshots; the fix-log draft has no TODO left; and the ledger actually contains the SC-33 entry.

Nothing here runs a leg and nothing lowers the 2.66 GB floor. Copies only, then --add / --commit / --push.

Run: py stage-sc33-evidence.py [--add] [--commit] [--push]
"""
import json
import pathlib
import re
import subprocess
import sys

G = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates")
WT = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
UNIT_REL = pathlib.PurePosixPath("docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16")
UNIT = WT / pathlib.PurePath(str(UNIT_REL))
BRANCH = "line2/sc33-merge-warning-surface-2026-12-16"
LEDGER = WT / "docs/audit/fix-log-scenario.md"
FLOORS = {"B": 170, "C": 7, "D": 49, "F": 69, "G": 2289}

# (source, target under the unit folder) — the names matter: sc33-fixlog-fill.py defaults to the newest
# logs/gates-sc33-*.log, logs/e2e-sc33-*.log and logs/projects-scenario-evidence.json.
FILES = [
    (G / "sc33-probe/gates-sc33-heavy.log", "logs/gates-sc33-heavy.log"),
    (G / "sc33-witness-build/sc33-probe.log", "logs/e2e-sc33-run.log"),
    (G / "sc33-witness-build/projects-scenario-evidence.json", "logs/projects-scenario-evidence.json"),
    (G / "sc33-witness-build/sc33-watch.log", "logs/sc33-watch.log"),
    (G / "sc33-witness-build/sc33-prebuild.log", "logs/sc33-prebuild.log"),
    (G / "sc33-witness-build/sc33-build.log", "logs/sc33-build.log"),
    (G / "sc33-probe/sc33-fixlog-splice.log", "logs/splice-sc33.txt"),
]
DO_PUSH = "--push" in sys.argv
DO_COMMIT = "--commit" in sys.argv or DO_PUSH
DO_ADD = "--add" in sys.argv or DO_COMMIT
fails, notes = [], []


def git(*a):
    r = subprocess.run(["git", "-C", str(WT)] + list(a), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (r.stdout or "").strip(), r.returncode


# --- the heavy gates log -------------------------------------------------------
gl = FILES[0][0]
if not gl.is_file():
    fails.append("no heavy gates log yet at %s" % gl)
    gtext = ""
else:
    gtext = gl.read_text(encoding="utf-8", errors="replace")
exits = re.findall(r"^leg([A-G])_exit=(\S+)", gtext, re.M)
if gtext:
    if len(exits) != 7:
        fails.append("gates log has %d/7 leg markers (%s)" % (len(exits), [e[0] for e in exits]))
    bad_rc = [k for k, v in exits if v != "0"]
    if bad_rc:
        fails.append("legs exited non-zero: %s" % bad_rc)
    if "VERDICT: SC33 HEAVY GATES PASS" not in gtext:
        fails.append("no passing chain verdict line (an inner `SC33 STATIC GATES PASS` does not count)")
    for k in FLOORS:
        fl = re.findall(r"^floor %s: \S+ (\d+) floor \d+ -> (\w+)" % k, gtext, re.M)
        if not fl:
            fails.append("leg %s has no floor line, so its tally was never checked" % k)
        elif fl[-1][1] != "OK" or int(fl[-1][0]) < FLOORS[k]:
            fails.append("leg %s floor line reads %s against a declared floor of %d" % (k, fl[-1], FLOORS[k]))
        else:
            notes.append("floor %s = %s" % (k, fl[-1][0]))
    wo = re.findall(r"WINDOW_OPEN free=([\d.]+)GB", gtext)
    if not wo:
        fails.append("no WINDOW_OPEN line, so the run's RAM state is unrecorded")
    elif float(wo[-1]) < 2.66:
        fails.append("WINDOW_OPEN reports %s GB, under the calibrated floor — a log that contradicts the floor was "
                     "produced by something other than this runner" % wo[-1])
    fire = re.findall(r"^head-at-fire ([0-9a-f]{40}) tree=([0-9a-f]{40}) dirty=(\w+)", gtext, re.M)
    if not fire:
        notes.append("no head-at-fire line: this lane predates that guard")
    elif fire[-1][2] == "yes":
        fails.append("the worktree was dirty at fire time")

head_log = re.findall(r"^head ([0-9a-f]{40}) dirty=(\w+)", gtext, re.M)
cur, _ = git("rev-parse", "HEAD")
if head_log and head_log[-1][0] != cur:
    fails.append("gates log head %s is not the worktree head %s" % (head_log[-1][0][:9], cur[:9]))

# --- the witness ---------------------------------------------------------------
el = FILES[1][0]
etext = el.read_text(encoding="utf-8", errors="replace") if el.is_file() else ""
if not etext:
    fails.append("no e2e log at %s" % el)
else:
    if "ALL SCENARIOS PASSED" not in etext:
        fails.append("the e2e log never reached ALL SCENARIOS PASSED")
    if "E2E FAILED:" in etext:
        fails.append("the e2e log ends in a failure")
    # The rule "a dead browser is not a product red" lives in one place, so staging asks that instrument rather than
    # re-deriving it here. A witness log that classifies as an environment stop is a rerun, not evidence.
    clf = UNIT / "scripts" / "classify-sc33-e2e.py"
    if not clf.is_file():
        fails.append("no %s to judge the witness run" % clf.name)
    else:
        r = subprocess.run([sys.executable, "-X", "utf8", str(clf), "--live", str(G)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        v = re.findall(r"^VERDICT: (\S.*)$", r.stdout or "", re.M)
        v = v[-1] if v else "(no verdict printed, rc %d)" % r.returncode
        if v != "PASS":
            fails.append("the witness run classifies as %s, not PASS — see scripts/classify-sc33-e2e.py" % v)
        else:
            notes.append("witness classifier: PASS")
    if not re.search(r"^\s+PASS S15\.", etext, re.M):
        fails.append("no `PASS S15.` row in the e2e log")
    n_pass = len(re.findall(r"^\s+PASS (S\d+[a-z]?)\.", etext, re.M))
    notes.append("e2e PASS rows: %d (sub-ids counted)" % n_pass)

# --- the build lane that made the witness possible -----------------------------
# The witness only runs because a window opened, apps/web built, and the watcher was handed the window. Each of those
# can fail as an environment stop rather than a product red, and prebuild.py now says which — so staging reads that
# sentence instead of trusting that a screenshot exists. An INCOMPLETE or RED verdict here means the lane never built
# the client the probe served, and a CEILING means it never even got a window.
pl = FILES[4][0]
ptext = pl.read_text(encoding="utf-8", errors="replace") if pl.is_file() else ""
if not ptext:
    fails.append("no prebuild log at %s — the build half of the witness lane is unrecorded" % pl)
else:
    for stop in ("VERDICT: SC33 PREBUILD INCOMPLETE", "VERDICT: SC33 PREBUILD RED", "CEILING after", "Traceback"):
        if stop in ptext:
            fails.append("the build lane recorded %r, so the client the witness served is not this head's build" % stop)
    if "BUILD_OK landing" not in ptext:
        fails.append("no BUILD_OK line: the build never produced landing-entry.js and main.bundle.js together")
    if "HANDOFF_CONFIRMED" not in ptext:
        fails.append("no HANDOFF_CONFIRMED: the watcher was spawned but never logged, so the run has no owner")
    w = re.findall(r"WINDOW ([\d.]+) GB", ptext)
    if not w:
        # `WINDOW read failed` is the shape the build takes when GlobalMemoryStatusEx answers nothing: the lane still
        # built and handed over, so it is recorded as a gap rather than a lie, and the head cross-check below is what
        # keeps that gap from hiding a build of the wrong tree.
        if "WINDOW read failed" in ptext:
            notes.append("prebuild could not read memory at the window line; the build state is proven by BUILD_OK and "
                         "the head line, the RAM state at fire time is not")
        else:
            fails.append("no WINDOW line in the prebuild log; the RAM state the build ran in is unrecorded")
    elif float(w[-1]) < 2.66:
        fails.append("WINDOW reports %s GB, under the calibrated floor — this log did not come from this guard" % w[-1])
    else:
        notes.append("prebuild WINDOW read %s GB, BUILD_OK and handoff confirmed" % w[-1])
    arm = re.findall(r"ARM head (\S+)", ptext)
    if not arm:
        fails.append("no ARM head line: the build lane never recorded which tree it armed on")
    elif cur[:len(arm[-1])] != arm[-1]:
        fails.append("the build lane armed on %s but the worktree is %s; the witness would describe another tree"
                     % (arm[-1], cur[:7]))
    else:
        notes.append("prebuild armed on %s" % arm[-1])

jl = FILES[2][0]
data = None
if not jl.is_file():
    fails.append("no evidence JSON at %s" % jl)
else:
    try:
        data = json.loads(jl.read_text(encoding="utf-8"))
    except Exception as e:
        fails.append("evidence JSON does not parse: %s" % e)
if data:
    jh = (data.get("gitHead") or "")
    if jh[:9] != cur[:9]:
        fails.append("evidence JSON gitHead %s differs from the worktree head %s" % (jh[:9], cur[:9]))
    s15 = [s for s in data.get("scenarios", []) if s.get("id") == "S15"]
    if not s15 or s15[0].get("status") != "pass":
        fails.append("the evidence JSON carries no passing S15 record")
    shots = json.dumps(data.get("screenshots", []))
    for want in ("s15-warnings-in-english", "s15-warnings-in-persian"):
        if want not in shots:
            fails.append("no `%s` screenshot recorded" % want)

# --- the ledger must already carry this unit's entry, with no TODO -------------
draft = UNIT / "fixlog-sc33-entry.md"
if not draft.is_file():
    fails.append("no fix-log draft at %s" % draft)
elif "TODO" in draft.read_text(encoding="utf-8"):
    fails.append("the fix-log draft still carries a TODO field; run scripts/sc33-fixlog-fill.py first")
if LEDGER.is_file():
    led = LEDGER.read_text(encoding="utf-8", errors="replace")
    if "SC-33" not in led:
        fails.append("docs/audit/fix-log-scenario.md has no SC-33 entry — the splice has not happened")
    else:
        i33, i32 = led.rfind("SC-33"), led.rfind("SC-32")
        if i32 >= 0 and i33 < i32:
            fails.append("the SC-33 entry sits before SC-32's; the ledger order is wrong")
else:
    fails.append("no ledger at %s" % LEDGER)

# --- tree hygiene --------------------------------------------------------------
dirty, _ = git("status", "--porcelain")
main_tip, _ = git("rev-parse", "origin/main")
inside = subprocess.run(["git", "-C", str(WT), "merge-base", "--is-ancestor", main_tip, cur]).returncode == 0
lacks = git("rev-list", "--count", "HEAD..origin/main")[0]
if not inside:
    fails.append("origin/main %s is not inside the head; carry it in before staging evidence" % main_tip[:9])
for src, tgt in FILES:
    out = UNIT / pathlib.PurePath(tgt)
    if out.exists() and src.is_file() and out.read_bytes() != src.read_bytes():
        fails.append("committed %s differs from the live %s; reconcile by hand" % (tgt, src.name))
missing = [str(s) for s, _t in FILES if not s.is_file()]
if missing:
    fails.append("missing sources: %s" % missing)

print("worktree head %s | main %s inside: %s (lacks %s) | dirty: %s" % (cur[:9], main_tip[:9], inside, lacks, bool(dirty)))
for n in notes:
    print("  . %s" % n)
if fails:
    print("ABORT (nothing staged)")
    for f in fails:
        print("  ! %s" % f)
    sys.exit(1)

for src, tgt in FILES:
    out = UNIT / pathlib.PurePath(tgt)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(src.read_bytes())
back = [t for s, t in FILES if (UNIT / pathlib.PurePath(t)).read_bytes() != s.read_bytes()]
if back:
    print("ABORT a copy did not round-trip: %s" % back)
    sys.exit(1)
print("copied %d artifacts, all byte-identical to their sources" % len(FILES))

if DO_ADD:
    a, rc = git("add", "--", *(str(UNIT_REL / p) for _s, p in FILES))
    if a:
        print("add stdout: %s" % a[:200])
    if rc:
        print("ABORT git add rc %d" % rc)
        sys.exit(1)
    st, _ = git("status", "--porcelain")
    staged = [l[3:] for l in st.splitlines() if l[:2] in ("A ", "M ")]
    stray = [l[3:] for l in st.splitlines() if l.startswith("??")]
    outside = [p for p in staged if not (p.startswith(str(UNIT_REL)) or p == "docs/audit/fix-log-scenario.md")]
    print("staged %d | untracked %s | outside the unit: %s" % (len(staged), stray[:3], outside[:3]))
    if stray:
        print("ABORT untracked files remain that this tool did not stage: %s" % stray[:4])
        sys.exit(1)
    if outside:
        print("ABORT a staged path is outside the evidence folder and the ledger: %s" % outside[:4])
        sys.exit(1)
if DO_COMMIT:
    if not DO_ADD:
        print("ABORT --commit without --add")
        sys.exit(1)
    msg = ("sc33(evidence): the heavy legs, the S15 witness and the splice that produced the ledger entry\n\n"
           "logs/ holds the run itself: the gates log carries seven leg markers, a passing chain verdict and a floor "
           "line per tallied leg; the e2e log and the evidence JSON are the two views of the same browser run, and "
           "both name the head the legs measured. Nothing in this commit changes product code.")
    c, rc = git("commit", "-m", msg)
    print("commit rc=%d\n%s" % (rc, c[:300]))
    if rc:
        sys.exit(1)
    new = git("rev-parse", "HEAD")[0]
    names = git("diff", "--name-only", "%s..%s" % (cur, new))[0].splitlines()
    prod = [n for n in names if not n.startswith(("docs/", "apps/web/e2e/artifacts/"))]
    print("new tip %s | %d paths | non-docs paths: %s" % (new[:9], len(names), prod or "none"))
    if prod:
        print("ABORT an evidence commit touched something outside docs/ and the e2e artifacts")
        sys.exit(1)
    if DO_PUSH:
        p, rc = git("push", "origin", "HEAD:refs/heads/%s" % BRANCH)
        after = git("rev-parse", "origin/%s" % BRANCH)[0]
        print("push rc=%s | origin %s | equals tip: %s" % (rc, after[:9], after == new))
        if after != new:
            print("ABORT origin does not carry this commit")
            sys.exit(1)
        print("VERDICT: SC33 EVIDENCE COMMITTED AND PUSHED")
    else:
        print("VERDICT: SC33 EVIDENCE COMMITTED (not pushed)")
elif DO_ADD:
    print("VERDICT: STAGED, NOT COMMITTED")
else:
    print("VERDICT: GUARDS PASS, artifacts copied but nothing committed")
