"""Arm the S15 page witness for SC-33 against the same 2.66 GB floor, behind whichever lane holds a window.

This lane watches `cubi-line2-sc33` and runs the shipped scenario probe there, so the browser exercises this unit's
own claim: the merge dialog's warnings arrive with ids, render one per `<li data-scenario-warning>`, and re-render in
Persian with the served count, tense and field list intact. The probe calls `startManagedRuntime`, so it needs no
staged database and no long-lived server — only the window, plus a built bundle the server's boot guard accepts.

Three gates, because a window on this host is measured in hours of waiting and seconds of failure:

  * the floor stays 2.66 GB free and is never lowered, and a window is only taken when no other lane's queue lock
    names a live process;
  * the built client must postdate every non-test source *and* contain this unit's own marker. Staleness by mtime
    alone was the shape SC-32's watcher used; the content half is stronger and costs one read of the bundle. Measured
    controls on a sibling lane's build from 2026-12-16: that bundle reports `data-scenario-manual-deletion` 4 times
    (its own code, present) and `data-scenario-warning` 0 times (SC-33's code, absent) — so the marker discriminates
    rather than always passing;
  * the worktree must be clean, because the evidence JSON records `gitHead` and a witness that describes an
    uncommitted tree describes nothing.

Sibling processes are counted, never signalled. The console is utf-8 with replacement, since a surrogate in a print
once cost a whole window.
"""
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

GATES = Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-witness-build")
LOCK = GATES / "sc33-watch.lock"
OUT = GATES / "sc33-watch.log"
PROBE_LOG = GATES / "sc33-probe.log"
ROOT = Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
WEB = ROOT / "apps" / "web"
PROBE = WEB / "e2e" / "projects-scenario-e2e.mjs"
# The classifier lives with the unit's evidence, not in the lane folder: this file is copied to `sc33-witness-build/`
# and run from there, so the judge has to be addressed by its committed path or the lane would be grading itself.
CLF = (ROOT / "docs" / "workspace" / "evidence" / "sc33-merge-warning-surface-2026-12-16"
       / "scripts" / "classify-sc33-e2e.py")
SRC = WEB / "src"
LANDING = WEB / "dist" / "web" / "src" / "landing-entry.js"
BUNDLE = WEB / "dist" / "web" / "src" / "main.bundle.js"
MARKER = "data-scenario-warning"      # the attribute this unit's dialog renders, and nothing else writes
PARK_SHOTS = ("s15-", "s12-", "s13-all-nodes-collapsed", "s14-print-preview")
FLOOR = 2.66
CEILING_S = 600 * 60
POLL_S = 45
LANE_GLOB = r"C:\Users\SAAM FF\AppData\Local\cubi-gates\*-build\*-watch.lock"

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def log(*a):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + " ".join(str(x) for x in a)
    with open(OUT, "ab") as f:
        f.write((line + "\n").encode("utf-8"))
    print(line, flush=True)


def _fatal(kind, value, tb):
    """Put an uncaught exception into this lane's own log, because nothing else is watching this process.

    The watcher is spawned detached from the build lane and its console is not captured, so a crash here would otherwise
    leave a log that stops mid-sentence — the shape #2480's `carried7` queue produced, and the reason the witness lane is
    given the same treatment. Planned exits are not errors and never reach this hook: 2..5 refuse to spend a window
    (already armed, ceiling, stale build, dirty tree) and 10/11 report what the classifier concluded, and every one of
    those writes its own `EXIT rc=` line before leaving. Only an unexpected exception reaches here, and then `rc` is the
    interpreter's own 1.
    """
    import traceback
    try:
        log("DIED unhandled %s: %s" % (kind.__name__, str(value)[:280]))
        for _l in "".join(traceback.format_exception(kind, value, tb)).rstrip().split("\n"):
            log("   " + _l)
        log("EXIT rc=1 (an uncaught exception exits 1, whatever the log says next)")
    except Exception:
        pass
    sys.__excepthook__(kind, value, tb)


sys.excepthook = _fatal


def ps(cmd):
    return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True).stdout \
        .decode("utf-8", "replace").replace("\x00", "").strip()


def free_gb():
    # Two statements, not one concatenation: `[double] + [string]` makes PowerShell coerce the string to a number and
    # print nothing, which is how SC-18w's watcher died at 04:48:24Z (IndexError on an empty answer) while the window
    # was standing open behind it. Labels make the halves self-identifying.
    txt = ps('[math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1MB,2);'
             ' "census python=" + @(Get-Process python -ErrorAction SilentlyContinue).Count'
             ' + " node=" + @(Get-Process node -ErrorAction SilentlyContinue).Count'
             ' + " chrome=" + @(Get-Process chrome -ErrorAction SilentlyContinue).Count')
    parts = txt.replace("\r\n", " ").split()
    try:
        return float(parts[0]), " ".join(parts[1:])
    except (ValueError, IndexError):
        return -1.0, txt


def other_lane():
    """A live queue lock in any sibling lane means that lane owns the next window, not this one. Yielding is by lock
    and by the holder's liveness, never by lane name: a mutual "wait for the other" rule deadlocks two armed
    watchers, so the rule is only "never take a window another lane is holding"."""
    holders = []
    for path in glob.glob(LANE_GLOB):
        if Path(path).resolve() == LOCK.resolve():
            continue
        try:
            holder = open(path, encoding="utf-8").read().strip()
        except OSError:
            continue
        pid = holder.split(":")[0]
        if not pid.isdigit():
            continue
        # `.Count -gt 0` is the only form Windows PowerShell 5.1 answers: `Boolean @(...)` is not a cmdlet, errors
        # out, and its empty output reads as "the holder is gone" — which is how the SCH-006 server was declared dead
        # at 02:36Z while /preview/health was answering 200.
        alive = ps("if (@(Get-Process -Id %s -ErrorAction SilentlyContinue).Count -gt 0) {'ALIVE'} else {'GONE'}" % pid)
        if alive == "ALIVE":
            holders.append("%s(%s)" % (Path(path).parent.name, holder))
    return holders


def newest_source():
    files = [p for p in SRC.rglob("*.ts") if ".test." not in p.name]
    files += [p for p in SRC.rglob("*.html")] + [WEB / "app.html", WEB / "tsconfig.build.json"]
    files = [p for p in files if p.is_file()]
    if not files:
        return 0.0, None
    return max((p.stat().st_mtime, p) for p in files)


def build_state():
    """(usable, one-line description) for the built client the managed runtime insists upon."""
    if not PROBE.is_file():
        return False, "probe missing: %s" % PROBE
    if not LANDING.is_file():
        return False, "landing-entry.js missing — apps/web is unbuilt, the server would exit 2 in the window"
    if not BUNDLE.is_file():
        return False, "main.bundle.js missing — apps/web is unbuilt"
    src_mtime, src_newest = newest_source()
    for art in (LANDING, BUNDLE):
        if art.stat().st_mtime < src_mtime:
            return False, ("%s is older than %s — the window would run a client that does not contain this "
                           "head's source" % (art.name, src_newest.name))
    raw = BUNDLE.read_bytes()
    hits = raw.count(MARKER.encode("utf-8"))
    if hits == 0:
        return False, ("main.bundle.js carries no `%s` — the build predates this unit's dialog, so S15 would "
                       "witness an old client" % MARKER)
    return True, ("landing-entry.js %d B | main.bundle.js %d B md5 %s | `%s` x%d | newer than src/%s"
                  % (LANDING.stat().st_size, len(raw), hashlib.md5(raw).hexdigest()[:12], MARKER, hits,
                     src_newest.name))


def tree_state():
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                          text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True,
                           text=True).stdout.strip()
    return head, dirty


ok, why = build_state()
print("build pre-flight:", why, flush=True)
if not ok:
    print("ABORT the queue is not armed without a built web app — no window can be spent on exit 2", flush=True)
    log("EXIT rc=4 refused before the queue: %s" % why[:200])
    sys.exit(4)
head, dirty = tree_state()
print("tree:", head[:9], "dirty" if dirty else "clean", flush=True)
if dirty:
    print("ABORT the evidence would record this head while the worktree still holds uncommitted work: %s"
          % dirty.splitlines()[0][:120], flush=True)
    log("EXIT rc=5 refused before the queue: dirty worktree at %s, first row %s"
        % (head[:9], dirty.splitlines()[0][:140]))
    sys.exit(5)

if LOCK.is_file():
    holder = LOCK.read_text(encoding="utf-8").strip()
    pid = holder.split(":")[0] if holder.split(":")[0].isdigit() else "-1"
    if ps("if (@(Get-Process -Id %s -ErrorAction SilentlyContinue).Count -gt 0) {'ALIVE'} else {'GONE'}" % pid) == "ALIVE":
        print("ABORT this lane's queue is already armed:", holder, flush=True)
        log("EXIT rc=2 refused: this lane's queue is already armed by %s" % holder[:60])
        sys.exit(2)
    print("stale lock from", holder, "— its process is gone", flush=True)
LOCK.write_text("%d:armed %s\n" % (os.getpid(), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), encoding="utf-8")

t0 = time.time()
streak = 0
last_print = 0.0
log("WATCH_START ceiling_min=600 floor=%.2fGB lane=behind-other-locks head=%s" % (FLOOR, head[:9]))
while time.time() - t0 < CEILING_S:
    f, census = free_gb()
    mins = int((time.time() - t0) // 60)
    lanes = other_lane()
    if lanes:
        streak = 0
        if time.time() - last_print >= 60:
            last_print = time.time()
            log("lane busy %s — free=%.2fGB waited %dm" % (",".join(lanes), f, mins))
        time.sleep(POLL_S)
        continue
    if f >= FLOOR:
        streak += 1
        log("free=%.2fGB streak=%d/2 after %dm %s" % (f, streak, mins, census))
        if streak >= 2:
            break
    else:
        streak = 0
        if time.time() - last_print >= 60:
            last_print = time.time()
            log("waiting %dm free=%.2fGB short=%.2fGB %s" % (mins, f, FLOOR - f, census))
    time.sleep(POLL_S)
else:
    log("CEILING after %dm — re-launch detached, keep waiting" % int((time.time() - t0) // 60))
    LOCK.unlink(missing_ok=True)
    log("EXIT rc=3 ceiling reached with no window; the queue lock is released so the next arm is not blocked")
    sys.exit(3)

log("WINDOW_OPEN free=%.2fGB after %ds — running the shipped scenario probe" % (f, time.time() - t0))
log("IN_WINDOW_BUILD_CHECK", build_state()[1])
head_now, dirty_now = tree_state()
log("IN_WINDOW_TREE head=%s dirty=%s" % (head_now[:9], "yes" if dirty_now else "no"))
env = dict(os.environ)
env.pop("CUBI_PREVIEW_URL", None)  # this unit starts its own runtime
env["PYTHONIOENCODING"] = "utf-8"
try:
    with open(PROBE_LOG, "wb") as fh:
        r = subprocess.run(["node", str(PROBE)], stdout=fh, stderr=subprocess.STDOUT,
                           env=env, cwd=str(WEB), timeout=3300)
    rc = r.returncode
except Exception as e:
    rc = -1
    PROBE_LOG.write_text("PROBE_LAUNCH_FAILED %r" % (e,), encoding="utf-8")
log("PROBE_END exit=%s" % rc)
tail = PROBE_LOG.read_bytes().decode("utf-8", "replace").replace("\x00", "").strip().splitlines()
for line in tail[-26:]:
    log("  |", line[:220])

art = WEB / "e2e" / "artifacts" / "projects-scenario"
ev = art / "projects-scenario-evidence.json"
if ev.is_file():
    parked = GATES / "projects-scenario-evidence.json"
    parked.write_bytes(ev.read_bytes())
    doc = json.loads(ev.read_bytes().decode("utf-8"))
    log("evidence parked %d B | gitHead=%s capturedAt=%s scenarios=%d screenshots=%d exceptions=%d apiFailures=%d"
        % (ev.stat().st_size, str(doc.get("gitHead"))[:9], doc.get("capturedAt"), len(doc.get("scenarios", [])),
           len(doc.get("screenshots", [])), len(doc.get("exceptions", [])), len(doc.get("apiFailures", []))))
    ids = [s.get("id") for s in doc.get("scenarios", [])]
    log("scenario ids:", ",".join(str(i) for i in ids))
    if "S15" not in [str(i) for i in ids]:
        log("WARNING no S15 record in the evidence — the leg did not execute; the unit's row stays open")
    for shot in doc.get("screenshots", []):
        if any(k in shot for k in PARK_SHOTS) and (art / shot).is_file():
            (GATES / shot).write_bytes((art / shot).read_bytes())
            log("  parked screenshot", shot, (art / shot).stat().st_size, "bytes")
else:
    log("no projects-scenario-evidence.json under", art)


def classified():
    """(verdict, exit code, reasons) from this unit's classifier, asked inside the window — or (None, None, why-not).

    The probe's exit code is not the claim. `projects-scenario-e2e.mjs` has historically exited 0 with a failure row
    printed, and `classify-sc33-e2e.py` exists so that a browser killed by memory pressure cannot be read as a product
    red — the same instrument `stage-sc33-evidence.py` consults. So the lane passes its own `--probe-rc` and adopts the
    number the classifier's table returns, rather than keeping a second rule about what means success. Asking here, in
    the window, costs one subprocess and records the judgement while the RAM state and the artifact folder are still the
    ones this run produced.
    """
    if not CLF.is_file():
        return None, None, "no %s under %s" % (CLF.name, CLF.parent)
    try:
        # `--live` takes the cubi-gates root and appends this lane's folder itself, exactly as the staging tool calls it.
        r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(CLF), "--live", str(GATES.parent),
                            "--probe-rc", str(rc), "--exit-code"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    except Exception as exc:
        return None, None, "the classifier call failed: %s" % type(exc).__name__
    verdict = re.findall(r"^VERDICT: (\S.*)$", r.stdout or "", re.M)
    code = re.findall(r"^EXIT_CODE (\d+) ", r.stdout or "", re.M)
    if not verdict or not code:
        return None, None, "no VERDICT/EXIT_CODE line came back (its rc=%s)" % r.returncode
    why = [l[2:].strip() for l in (r.stdout or "").split("\n") if l.startswith("  - ")][:4]
    return verdict[-1], int(code[-1]), "; ".join(why) or "no reasons printed"


verdict, code, why = classified()
if code is None:
    # The absence of a judgement is stated, not smoothed over: the lane falls back to the probe's code and says so.
    log("CLASSIFIED unavailable %s — exiting on the probe's own code %s" % (why, rc))
    code = rc
else:
    log("CLASSIFIED in-window %s exit=%d (probe exit %s) | %s" % (verdict, code, rc, why[:180]))
    if verdict == "PASS" and rc:
        log("CLASSIFIED_CONFLICT the classifier reads a pass while the probe exited %s, so the adopted code is %s — "
            "a green claim needs both views to agree" % (rc, code))
    if code == 10:
        log("RERUN_OWNED this window produced %s, so it witnesses nothing about the warning surface" % verdict)
log("EXIT rc=%d probe_exit=%s classified=%s" % (code, rc, verdict or "unavailable"))
LOCK.unlink(missing_ok=True)
sys.exit(code)
