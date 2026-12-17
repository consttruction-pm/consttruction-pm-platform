"""Compile-clean and LF-clean census for the instruments this lane stages.

Why: `stage-2480-evidence.py` refuses a source that carries carriage returns, and a syntax error found after a RAM window
has been spent is the most expensive place to find one. So the edited files are read from disk and run through the
builtin `compile()` (not `ast.parse`, which accepts duplicate keywords that `compile()` rejects) plus a CR count, and each
PowerShell lane script is parsed without being executed by the parser API.

Nothing here launches a chain, reads memory, or touches a sibling process.

Run: py -X utf8 check-instruments-carried.py
"""
import pathlib
import re
import subprocess
import sys

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
SP = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
# A parked record is written by the tool itself with newline="\n": redirecting stdout through a shell on this host turns
# every line into CRLF, and the staging guard refuses a CR-carrying source, so the record would have to be converted.
RECORD = LANE / "instrument-compile-census.txt"

PY = [
    LANE / "run-gates-2480-carried3.py",
    LANE / "stage-2480-evidence.py",
    LANE / "prove-lag-guard-2480.py",
    LANE / "prove-died-path-carried.py",
    LANE / "carry-2480-main.py",
    LANE / "annotate-superseded.py",
    LANE / "watch-carried.py",
    LANE / "render-2480-carry-comment.py",
    LANE / "prove-2480-landing.py",
    LANE / "prove-carry-patches.py",
    LANE / "patch-2480-body-2.py",
    LANE / "selftest-carry-record.py",
    LANE / "test-launch-inconclusive.py",
    LANE / "why-died-carried7.py",
    # The census covers the files it stages, so it also has to cover the two newest additions and itself: a checker that
    # omits its own source cannot notice that it grew a CRLF of its own.
    LANE / "check-instruments-carried.py",
    LANE / "preflight-stage-files.py",
    LANE / "prove-web-red-43a556b5a.py",
    LANE / "record-annotate-selftest.py",
    LANE / "control-annotate-record.py",
    LANE / "record-annotate-control.py",
    # The body tool's Actions sentence changed shape on the carried head, and the recorder that certifies it must be
    # compiled here too: it is staged, so "the instruments compile" would otherwise skip a file that ships.
    # The two parkers are staged by the same edit that added them to FILES, and the drift check convicted this list for
    # not compiling them - which is the check doing its job: a census that silently skipped a shipped file would be
    # claiming "the instruments compile" about a subset.
    LANE / "park-record.py",
    LANE / "park-ci-selftests.py",
    # Added with the guard it proves: the staging tool now ships this, so a census that skipped it would be a claim about
    # a subset. The drift check below is what catches forgetting one, and it has done so twice before.
    LANE / "prove-stage-dirt-parse.py",
    LANE / "record-body-selftest.py",
    LANE / "prove-preflight-head.py",
    LANE / "normalize-lane-log-cr.py",
    # The three below were found by the drift check this file grew: they ship in the bundle but had never been compiled
    # here, so "the instruments compile" had been a claim about a subset.
    LANE / "mutant-died-carried8.py",
    LANE / "prove-leg-binaries-2480.py",
    LANE / "smoke-carried-runner.py",
    SP / "probe-census-shapes-sc33.py",
    SP / "ci-census-sc33.py",
    SP / "blame-ci-red-carried15.py",
]
PS1 = [LANE / "launch-carried.ps1"]

# A hand-listed census drifts the moment the bundle grows, and the drift is invisible exactly when it matters — so the
# list is cross-read against the staging tool's own FILES pairs. Any staged .py this census does not compile is a failure,
# because "the instruments compile" must mean the ones that ship, not the ones someone remembered to add.
bad = 0
report = []


def say(line):
    print(line, flush=True)
    report.append(line)


staged_py = []
staged_unread = ""
git_src = ""
try:
    st = (LANE / "stage-2480-evidence.py").read_text(encoding="utf-8")
    git_src = st
    for side, name in re.findall(r'\((MS|SP) / \(?"([^"]+)"(?: % head9)?\)?', st):
        if "%s" in name or not name.endswith(".py"):
            continue
        staged_py.append((LANE if side == "MS" else SP) / name)
except OSError as e:
    # `say` is defined above precisely so this refusal lands in the parked record instead of raising NameError.
    staged_unread = "could not read the staging tool for the drift check: %s" % e
missing = sorted(str(p.name) for p in staged_py if p not in PY and p.exists())
unbacked = sorted(str(p.name) for p in staged_py if p not in PY and not p.exists())


# The census ships inside the evidence bundle, so it cannot name the bundle's own commit: that sha moves on every amend
# and the record would then describe a tip that no longer exists. It reports the head the bundle *binds to*, using the
# same rule the staging tool applies (the worktree head, unless the worktree sits on the unpublished evidence commit).
head, bound, why = "", "", "unreadable"
try:
    def ggit(*a):
        return subprocess.run(["git", "-C", str(LANE / "wt-2480")] + list(a), capture_output=True,
                              text=True).stdout.strip()
    head = ggit("rev-parse", "HEAD")
    br = (re.search(r'^BRANCH = "([^"]+)"', git_src, re.M) or [None, ""])[1]
    subj, par, origin = ggit("show", "-s", "--format=%s", "HEAD"), ggit("rev-parse", "HEAD^"), \
        ggit("rev-parse", "origin/%s" % br) if br else ""
    ev = (re.search(r'^EVIDENCE_SUBJECT = "([^"]+)"', git_src, re.M) or [None, ""])[1] if git_src else ""
    if ev and subj.startswith(ev) and origin and par == origin:
        bound, why = par[:9], "the worktree sits on the bundle's own unpublished evidence commit"
    else:
        bound, why = head[:9], "the worktree head is what origin carries"
except (OSError, IndexError):
    bound, why = "", "unreadable"

from datetime import datetime, timezone
say("Compile and newline census of the #2480 gate instruments, %s, bound head %s (%s)."
    % (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), bound or "unreadable", why))
say("The census runs `compile()` over every file `stage-2480-evidence.py` copies, because a syntax error found after a RAM")
say("window has been spent is the most expensive place to find one, and because the staging guard refuses a CR-carrying")
say("source: an autocrlf checkout writes evidence that no reader on another host can grep.")
say("")
say("== python: compile() + CR + NUL")
for p in PY:
    if not p.exists():
        say("  %-34s MISSING" % p.name)
        bad += 1
        continue
    raw = p.read_bytes()
    txt = raw.decode("utf-8", "replace")
    try:
        compile(txt, str(p), "exec")
        v = "compile OK"
    except SyntaxError as e:
        v = "SYNTAX ERROR line %s: %s" % (e.lineno, e.msg)
        bad += 1
    cr, nul = raw.count(b"\r"), raw.count(b"\0")
    if cr or nul:
        v += " | CR %d NUL %d" % (cr, nul)
        bad += 1
    say("  %-34s %6d B  %s" % (p.name, len(raw), v))

say("")
say("== powershell: parse only, nothing executed")
for p in PS1:
    raw = p.read_bytes()
    # The parser API reads the file and returns errors without invoking a single statement, which matters here because
    # executing launch-carried.ps1 by mistake would arm a second RAM gate against the queue that is already running.
    path = str(p).replace("'", "''")
    script = ("$t=$null;$e=$null;"
              "[void][System.Management.Automation.Language.Parser]::ParseFile('" + path + "',[ref]$t,[ref]$e);"
              "if($e.Count -eq 0){'PARSE OK'}"
              "else{foreach($x in $e){'PARSE ERROR line ' + $x.Extent.StartLineNumber + ': ' + $x.Message}}")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180)
    out = (r.stdout or "").strip() or (r.stderr or "").strip()
    ok = out == "PARSE OK"
    if not ok:
        bad += 1
    say("  %-34s %6d B  CR %d  %s" % (p.name, len(raw), raw.count(b"\r"), out.replace("\n", " / ")))

say("")
say("== bundle drift: every staged .py must appear in this census")
if staged_unread:
    say("  UNREAD %s — the drift check has no list to compare against" % staged_unread)
    bad += 1
say("  staging lists %d python sources, this census compiles %d" % (len(staged_py), len(PY)))
for n in missing:
    say("  DRIFT %s is staged but not compiled here" % n)
    bad += 1
for n in unbacked:
    say("  ABSENT %s is staged but not on disk (staging would refuse it)" % n)
    bad += 1
if not staged_unread and not missing and not unbacked:
    say("  no drift: every staged python source is compiled and LF-checked below or above")

say("failures: %d" % bad)
say("VERDICT: %s" % ("INSTRUMENTS COMPILE CLEAN AND ARE LF" if not bad else "INSTRUMENTS NEED REPAIR"))
RECORD.write_text("\n".join(report) + "\n", encoding="utf-8", newline="\n")
rb = RECORD.read_bytes()
print("WROTE %s (%d B, CR %d, lines %d)" % (RECORD, len(rb), rb.count(b"\r"), rb.count(b"\n")))
sys.exit(0 if not bad else 1)
