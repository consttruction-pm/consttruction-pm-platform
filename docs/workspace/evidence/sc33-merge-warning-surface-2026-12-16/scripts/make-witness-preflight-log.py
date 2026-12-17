"""SC-33 — assemble the witness-lane preflight log, with every exit code read off the command, not off a pipe.

Three of this lane's own traps are written into the shape of this file. Piping a check through `tail` reports *tail's*
status, so a red guard can print as a pass: every rc here is captured before any pipe. A runner that measures "is the
tree clean?" must be run while the tree *is* clean, so a previous uncommitted draft of this very log is restored from
HEAD before the legs run, and the log says that it was. And a guard only counts once it has been seen to fail: the
preflight leg runs twice, once on the clean lane (rc 0) and once with a tracked file deleted (rc 2), because a checker
that never refuses is the same as no checker.
"""
import pathlib
import shutil
import subprocess
import sys
import time

PY = r"C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe"
D = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-witness-build")
S = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
ROOT = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
EVID = ROOT / "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16"
LOG = EVID / "witness-lane-preflight.txt"
STASH = S / "witness-lane-preflight.txt"
lines = []
mismatches = []


def emit(text=""):
    print(text, flush=True)
    lines.append(text)


def run(args, cwd=None):
    r = subprocess.run(args, cwd=str(cwd or D), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    out = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
    return r.returncode, out


def block(title, args, expect=None, cwd=None):
    rc, out = run(args, cwd=cwd)
    emit("== %s" % title)
    for line in out[-14:]:
        emit("   " + line[:200])
    verdict = "rc=%d" % rc if expect is None else ("rc=%d %s" % (rc, "EXPECTED" if rc == expect else "UNEXPECTED"))
    emit("   -> %s" % verdict)
    emit("")
    if expect is not None and rc != expect:
        mismatches.append((title, rc, expect))
    return rc


rel = LOG.relative_to(ROOT).as_posix()
restored = False
if STASH.is_file():
    STASH.unlink()
# The tree guards under test read the whole lane, so any earlier draft of this log goes back to its committed form
# first. Saying so is the point: a log that quietly measures a dirty lane proves nothing.
mine = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--", rel],
                      capture_output=True, text=True).stdout.strip()
if mine:
    subprocess.run(["git", "-C", str(ROOT), "checkout", "--", rel], capture_output=True, text=True)
    restored = True
dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True,
                       text=True).stdout.strip()

emit("SC-33 witness-lane preflight, %s." % time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
emit("These are guard legs only: no RAM window was taken and no product leg executed. The lane lives outside the repo")
emit("at %%LOCALAPPDATA%%\\cubi-gates\\sc33-witness-build (sc33-prebuild.py, sc33-watch.py, arm-sc33.ps1) and beside")
emit("this bundle (sc33-probe/run-gates-sc33.py). Every rc below is the command's own, captured before any pipe.")
emit("")
emit("worktree at the moment these legs ran: %s" % ("clean" if not dirty else "dirty -> " + dirty.splitlines()[0][:100]))
if restored:
    emit("   (`git checkout -- %s` first: a previous draft of this file was sitting uncommitted, and a tree guard" % rel)
    emit("    measured against a lane that is not the committed one would be measuring nothing.)")
emit("")

block("py_compile both lane scripts", [PY, "-B", "-m", "py_compile", str(D / "sc33-prebuild.py"), str(D / "sc33-watch.py")], 0)
block("prebuild --selftest (floor read + the control that a build is still required)",
      [PY, "-B", str(D / "sc33-prebuild.py"), "--selftest"], 0)
block("prebuild --census-probe (a hanging census must return a marker, never escape)",
      [PY, "-B", str(D / "sc33-prebuild.py"), "--census-probe"], 0)
block("prebuild --dryrun (the build log must survive a per-call handle)",
      [PY, "-B", str(D / "sc33-prebuild.py"), "--dryrun"], 0)
block("sc33-watch.py preflight on an unbuilt lane (must refuse the arm, rc 4)",
      [PY, "-B", str(D / "sc33-watch.py")], 4)
emit("lock left behind by the refused arm: %s"
     % ("yes" if (D / "sc33-watch.lock").exists() else "no"))
emit("")
block("count-leg-floors.py (where the runner's tally floors come from: declarations, not a run)",
      [PY, "-B", str(S / "count-leg-floors.py"), str(ROOT)], 0)
block("run-gates-sc33.py --selftest-floors (the tally guard must pass a full reading and fail a short one)",
      [PY, "-B", str(S / "run-gates-sc33.py"), "--selftest-floors"], 0)
block("run-gates-sc33.py --selftest-order (the prior-lane classifier, with a ceiling and a red planted)",
      [PY, "-B", str(S / "run-gates-sc33.py"), "--selftest-order"], 0)
block("arm-sc33.ps1 -Pin deadbeef (wrong pin must abort, rc 1)",
      ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(D / "arm-sc33.ps1"),
       "-Pin", "deadbeef"], 1)
block("s15-marker-preflight.py (the leg's Persian markers against the dialog's own strings, with both drift kinds "
      "planted)",
      [PY, "-B", str(S / "s15-marker-preflight.py"), str(ROOT)], 0)
block("sc33-fixlog-splice.py --selftest (placement between two headers, plus two refusals)",
      [PY, "-B", str(S / "sc33-fixlog-splice.py"), "--selftest"], 0)
block("sc33-fixlog-splice.py --dry --allow-todo on today's ledger (SC-32 is not in it while #2480 is open, so it "
      "must refuse)",
      [PY, "-B", str(S / "sc33-fixlog-splice.py"), str(ROOT), "--dry", "--allow-todo"], 2)
block("run-gates-sc33.py armed without the flag (must stop at the order guard, rc 2)",
      [PY, "-B", str(S / "run-gates-sc33.py"), str(S / "guard.log")], 2)
block("run-gates-sc33.py --preflight --ignore-order on the clean lane (must report head, deps, floors)",
      [PY, "-B", str(S / "run-gates-sc33.py"), str(S / "preflight.log"), "--preflight", "--ignore-order"], 0)
PARK = S / "log-parked.tmp"
shutil.move(str(LOG), str(PARK))
block("run-gates-sc33.py --preflight --ignore-order with one tracked file deleted (the tree guard must convict a "
      "deletion, not only an edit)",
      [PY, "-B", str(S / "run-gates-sc33.py"), str(S / "preflight-parked.log"), "--preflight", "--ignore-order"], 2)
shutil.move(str(PARK), str(LOG))
emit("lock left behind by the preflight: %s"
     % ("yes" if (S.parent / "sc33-gates.lock").exists() else "no"))
emit("")
emit("== bundle-content marker controls, measured read-only against a sibling lane's build")
b = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc32\apps\web\dist\web\src\main.bundle.js")
raw = b.read_bytes()
pos = raw.count(b"data-scenario-manual-deletion")
neg = raw.count(b"data-scenario-warning")
emit("   that bundle carries SC-32's own `data-scenario-manual-deletion` x%d (positive), and SC-33's")
emit("   `data-scenario-warning` x%d (negative) — so sc33-watch.py's content gate discriminates rather than")
emit("   always passing, which is the property a borrowed fingerprint constant never had.")
lines[-3] = lines[-3] % pos
lines[-2] = lines[-2] % neg
emit("")
emit("== what still has to happen before any of these legs is a witness")
emit("   #2480 lands, main merges into this branch, the SC-33 fix-log entry is spliced and its TODO fields filled from")
emit("   the heavy-leg logs, the branch is pushed, and arm-sc33.ps1 is run with the *new* head as -Pin. Until that log")
emit("   is parked in this folder the unit's row under `Open rows in this boundary` stays open.")

LOG.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print("WROTE %s (%d B)" % (LOG, LOG.stat().st_size))
