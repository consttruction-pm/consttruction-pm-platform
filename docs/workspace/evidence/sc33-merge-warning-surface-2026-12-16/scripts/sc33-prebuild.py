"""Wait for the RAM window, build apps/web on the SC-33 head, then hand off to the S15 page-witness queue.

What the window is for: `apps/web/e2e/projects-scenario-e2e.mjs`, whose S15 scenario is the browser half of this
unit's claim — that each merge warning renders as its own `<li data-scenario-warning="<id>">`, that the English screen
shows the service's own sentences in the service's order, and that after the same page is pinned to Persian a second
preview renders translated lines that still carry the count, the tense and the field list. Nothing in CI can produce
that: the workflows skip the e2e probes, so the row stays open until a window arrives.

Why the build is a separate half: the watcher refuses a window whose built client is older than the source it came from,
and this worktree has never served a page — `dist/web/src` does not exist here. Building is also the RAM-hungry half
(tsc over the whole client), so it must not be attempted at 2.6 GB free. The order is therefore: two consecutive reads
at or above the owner's calibrated 2.66 GB floor, build, re-check that the artifacts now postdate every non-test source,
then spawn the watcher detached and confirm it logged.

This script takes no queue lock — it is preparing for a window, not claiming one, and holding a lock here would make
the sibling lanes yield to a process that has not asked for anything. Sibling processes are counted, never signalled.
At the ceiling it exits so the caller can re-arm detached and keep waiting.

Run: python -u sc33-prebuild.py [--selftest|--census-probe|--dryrun]
"""
import os
import subprocess
import sys
import time
from pathlib import Path

GATES = Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-witness-build")
OUT = GATES / "sc33-prebuild.log"
BUILD_LOG = GATES / "sc33-build.log"
WATCH = GATES / "sc33-watch.py"
WEB = Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33\apps\web")
SRC = WEB / "src"
LANDING = WEB / "dist" / "web" / "src" / "landing-entry.js"
BUNDLE = WEB / "dist" / "web" / "src" / "main.bundle.js"
PY = Path(r"C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe")
FLOOR = 2.66              # calibrated on this host; not a tunable
CEILING_S = 600 * 60
POLL_S = 45
CENSUS_TIMEOUT_S = 20     # telemetry budget: short, and the failure path is tested by --census-probe
TSC = WEB / "node_modules" / ".bin" / "tsc.cmd"
ESBUILD = WEB / "node_modules" / ".bin" / "esbuild.cmd"
ESBUILD_ENTRIES = ["src/main.ts", "src/landing-entry.ts", "src/global-assistant-launcher.ts",
                   "src/enterprise-entry.ts", "src/ai-workbench-entry.ts"]

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def log(*a):
    line = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + " ".join(str(x) for x in a)
    with open(OUT, "ab") as f:
        f.write((line + "\n").encode("utf-8"))
    print(line, flush=True)


def free_gb():
    import ctypes

    class MS(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    m = MS()
    m.dwLength = ctypes.sizeof(MS)
    fn = ctypes.windll.kernel32.GlobalMemoryStatusEx
    fn.restype = ctypes.c_int
    fn.argtypes = [ctypes.POINTER(MS)]
    if not fn(ctypes.byref(m)):
        return None
    return m.ullAvailPhys / 2 ** 30


def census():
    """Process counts, best effort. A powershell call that hangs must cost one log line, never the watch: the
    SC-18w arm of 2026-12-14 ended at 19:01:38Z on TimeoutExpired escaping exactly this call, and SCH-006's
    watcher lost a window the same way. Any failure returns a marker and the loop keeps polling."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              '"python=" + @(Get-Process python -ErrorAction SilentlyContinue).Count'
                              ' + " node=" + @(Get-Process node -ErrorAction SilentlyContinue).Count'
                              ' + " chrome=" + @(Get-Process chrome -ErrorAction SilentlyContinue).Count'
                              ' + " msedge=" + @(Get-Process msedge -ErrorAction SilentlyContinue).Count'],
                             capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=CENSUS_TIMEOUT_S)
    except Exception as exc:
        return "census unavailable: %s" % type(exc).__name__
    return (out.stdout or "").strip() or "census empty"


head = subprocess.run(["git", "-C", str(WEB.parent), "rev-parse", "--short", "HEAD"],
                      capture_output=True, text=True).stdout.strip()


def source_max():
    """(mtime, name) for the newest non-test file the served client is derived from."""
    cands = [p for p in list(SRC.rglob("*.ts")) + list(SRC.rglob("*.html"))
             + [WEB / "app.html", WEB / "tsconfig.build.json"]
             if p.is_file() and ".test." not in p.name]
    return max((p.stat().st_mtime, p.name) for p in cands)


def artifacts_fresh():
    """(usable, why) — the same question sc33-watch.py asks, so the handoff cannot be a surprise."""
    if not (LANDING.is_file() and BUNDLE.is_file()):
        return False, "artifacts absent: landing-entry.js %s main.bundle.js %s" % (LANDING.is_file(), BUNDLE.is_file())
    m, name = source_max()
    for art in (LANDING, BUNDLE):
        if art.stat().st_mtime < m:
            return False, "%s (%s) older than %s (%s)" % (
                art.name, time.strftime("%m-%d %H:%M:%S", time.gmtime(art.stat().st_mtime)),
                name, time.strftime("%m-%d %H:%M:%S", time.gmtime(m)))
    return True, "both artifacts postdate every non-test source"


env = dict(os.environ)


def run(cmd, timeout=900):
    """Append this command's transcript to BUILD_LOG and return its exit code.

    The handle opens per call: SC-32's first version of this wrapper defined `run` inside a `with open(...)` block and
    called it after that block closed, which killed a window on `ValueError: write to closed file` before tsc started.
    Opening inside the call makes that unrepresentable and keeps a killed build's partial output on disk.
    """
    with open(BUILD_LOG, "ab") as bf:
        bf.write(("\n=== %s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), " ".join(cmd))).encode("utf-8"))
        bf.flush()
        r = subprocess.run(cmd, cwd=str(WEB), env=env, stdout=bf, stderr=subprocess.STDOUT, timeout=timeout)
        bf.write(("--- exit %d\n" % r.returncode).encode("utf-8"))
        bf.flush()
    return r.returncode


if "--dryrun" in sys.argv:
    before = BUILD_LOG.stat().st_size if BUILD_LOG.is_file() else 0
    rc = run([str(PY), "-c", "print('dryrun transcript line')"])
    text = BUILD_LOG.read_bytes()[before:].decode("utf-8", "replace")
    print("dryrun rc", rc, "| log grew", BUILD_LOG.stat().st_size - before, "B")
    print("dryrun logged:", "dryrun transcript line" in text and "--- exit 0" in text)
    sys.exit(0 if rc == 0 and "dryrun transcript line" in text else 1)


if "--selftest" in sys.argv:
    f = free_gb()
    print("free_gb() =", f, "| sane:", f is not None and 0.0 < f < 8.0)
    ok, why = artifacts_fresh()
    print("artifacts_fresh:", ok, "|", why)
    print("control: a build is required before the queue can be armed =", not ok)
    sys.exit(0 if f is not None else 1)

if "--census-probe" in sys.argv:
    normal = census()
    saved = CENSUS_TIMEOUT_S
    globals()["CENSUS_TIMEOUT_S"] = 0.001
    try:
        marker = census()
        raised = None
    except BaseException as exc:  # noqa: BLE001 — the point of the probe is that nothing escapes
        marker, raised = None, exc
    finally:
        globals()["CENSUS_TIMEOUT_S"] = saved
    after = census()
    print("census normal:", repr(normal[:48]), "| non-empty:", bool(normal))
    print("census under hang:", repr(marker), "| escaped:", type(raised).__name__ if raised else None)
    print("budget restored:", globals()["CENSUS_TIMEOUT_S"] == saved, "| census works again:", bool(after))
    ok = bool(normal) and raised is None and isinstance(marker, str) and "unavailable" in marker and bool(after)
    print("CENSUS_PROBE", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


log("ARM head", head, "| floor", FLOOR, "| ceiling", CEILING_S // 60, "min | build then spawn (detached, confirmed)",
    WATCH.name)

t0 = time.time()
streak = 0
last_report = 0.0
while time.time() - t0 < CEILING_S:
    f = free_gb()
    if f is None:
        log("READ_FAILED GlobalMemoryStatusEx returned 0 — not treating an unread value as a window")
    else:
        if f >= FLOOR:
            streak += 1
            log("READ free %.2f GB >= floor (streak %d)" % (f, streak), census())
            if streak >= 2:
                break
        else:
            if time.time() - last_report > 60:
                last_report = time.time()
                log("WAIT free %.2f GB short %.2f | waited %d s" % (f, FLOOR - f, int(time.time() - t0)), census())
            streak = 0
    time.sleep(POLL_S)
else:
    log("CEILING after %d min — re-launch detached, keep waiting" % (CEILING_S // 60))
    sys.exit(2)

f = free_gb()
log("WINDOW", "%.2f GB" % f, "elapsed %d s — building apps/web (no process touched)" % int(time.time() - t0))

rc = run([str(TSC), "-p", "tsconfig.build.json"])
log("TSC exit", rc)
if rc:
    log("ABORT tsc failed; the window is released, nothing was served")
    sys.exit(3)
rc = run([str(ESBUILD)] + ESBUILD_ENTRIES + ["--bundle", "--format=esm", "--target=es2022",
                                            "--outdir=dist/web/src", "--entry-names=[name].bundle"])
log("ESBUILD exit", rc)
if rc:
    log("ABORT esbuild failed; the window is released, nothing was served")
    sys.exit(4)

if not (LANDING.is_file() and BUNDLE.is_file()):
    log("ABORT expected artifacts missing after build", LANDING.is_file(), BUNDLE.is_file())
    sys.exit(5)

ok, why = artifacts_fresh()
if not ok:
    log("ABORT still stale after the build:", why, "— refusing to hand a stale client to the queue")
    sys.exit(6)
log("BUILD_OK landing %d B | bundle %d B mtime %s | %s"
    % (LANDING.stat().st_size, BUNDLE.stat().st_size,
       time.strftime("%H:%M:%S", time.gmtime(BUNDLE.stat().st_mtime)), why))

log("HANDOFF spawn", WATCH.name)
# Not os.execv: SC-18w's armed run reached its equivalent of this line at 20:58:32Z, replaced the process, and
# produced no watcher output at all. A WMI-spawned process has no console to inherit, which is the case CPython's
# exec family handles worst. Spawning detached and then confirming the child wrote is verifiable; exec is not.
DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP = 0x00000008, 0x00000200
watch_log = GATES / "sc33-watch.log"
mark = watch_log.stat().st_mtime if watch_log.is_file() else 0.0
with open(GATES / "sc33-watch.out.txt", "ab") as fh:
    child = subprocess.Popen([str(PY), "-u", str(WATCH)], stdout=fh, stderr=fh, stdin=subprocess.DEVNULL,
                             cwd=str(GATES), creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP)
log("HANDOFF pid=%s, watching for the first watcher line" % child.pid)
confirmed = False
for _ in range(10):
    time.sleep(3)
    if watch_log.is_file() and watch_log.stat().st_mtime > mark:
        confirmed = True
        break
    if child.poll() is not None:
        log("HANDOFF_EXIT watcher exited early code=%s before writing anything" % child.poll())
        break
log("HANDOFF_CONFIRMED watcher logged its first line, window handed over"
    if confirmed else "HANDOFF_UNCONFIRMED no watcher line within 30 s — re-arm needed")
sys.exit(0 if confirmed else 7)
