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
import re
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


def _fatal(kind, value, tb):
    """Put an uncaught exception into this lane's own log before the interpreter prints it to a console nobody keeps.

    `arm-sc33.ps1` starts this script through Win32_Process Create with no redirect at all, because CreateProcess has no
    shell and a `> file 2>&1` there would reach python as extra argv — the very defect that made #2480's `carried7` death
    unattributable after 166 queued minutes. The log is the only durable record of this lane, so the traceback belongs in
    it. Planned refusals still exit with their own codes and never reach here: an excepthook sees unhandled errors only.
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


# A build that dies on the host and a build that dies on the code both leave `tsc` with a non-zero exit, and the whole
# point of this lane is that it only ever runs when the host is short of memory. So the transcript is read for the
# words the toolchain actually prints before any of them is blamed on this unit. Node's OOM line is
# "Reached heap limit Allocation failed - JavaScript heap out of memory"; a process the host takes down leaves an
# access-violation or signal exit and prints nothing. "killed" is deliberately a phrase, not a word: a compiler error
# that happens to quote a filename containing it must stay a product red. Low free memory alone never excuses a red,
# it is printed as context.
INFRA_BUILD = re.compile(r"(heap out of memory|allocation failed|out of memory|ENOMEM|cannot allocate|"
                         r"(was|been|being|process) killed|killed by the (system|OS)|OOMKilled|"
                         r"spawn .*ENOENT|pipe is being closed|server terminated)", re.I)
# Exits no compiler produces: a signal or a Windows NTSTATUS. Only read as environment when nothing in the transcript
# looks like a toolchain complaint, so a genuine error with an odd code still counts against this unit.
CRASH_CODES = {134, 137, 139, 3221225477, 3221226505, 3221225620, 3221224536}
PRODUCT_HINT = re.compile(r"(error TS\d+|ERROR:|error:|The build failed|Cannot find module|Unexpected)", re.I)
BUILD_MARKERS = 6000


def fmt_gb(f):
    """Never format a failed reading as a number: a TypeError raised after the window opens costs the window."""
    return "read failed" if f is None else "%.2f GB" % f


def build_verdict(step, rc, tail, f):
    """(kind, reason) for a non-zero build step. ENV only on a toolchain marker or a bare crash exit; PRODUCT else."""
    text = (tail or b"").decode("utf-8", "replace") if isinstance(tail, (bytes, bytearray)) else str(tail or "")
    ctx = "rc=%s free=%s floor=%.2f" % (rc, fmt_gb(f), FLOOR)
    # The wrapper's own framing lines (`=== <time> cmd` and `--- exit N`) are not what a reviewer needs; the tool's
    # last real line is, so a product red says which file failed and an environment stop says where the heap went.
    lines = [l for l in text.strip().splitlines() if l.strip() and not l.startswith(("===", "--- exit"))]
    shown = (lines or ["(empty transcript)"])[-1][:140]
    hit = INFRA_BUILD.search(text)
    if hit:
        return "ENV", "%s died on the host: %s | marker %r | last line: %s" % (step, ctx, hit.group(0), shown)
    if abs(rc) in CRASH_CODES and not PRODUCT_HINT.search(text):
        return "ENV", "%s exited with a host-level code and printed no toolchain error: %s | transcript lines: %d" % (
            step, ctx, len(lines))
    return "PRODUCT", ("%s failed with no memory marker in its own transcript: %s | last line: %s"
                       % (step, ctx, shown))


def tail_of(path, before):
    """The bytes a step appended to the shared transcript, capped so a huge log cannot make the verdict unreadable."""
    if not path.is_file():
        return b""
    return path.read_bytes()[max(before, path.stat().st_size - BUILD_MARKERS):]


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
    oom = ("=== tsc\nsrc/main.ts:1\n<--- Last few GCs --->\n"
           "FATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory\n--- exit 134\n")
    cases = [
        # (want, label, rc, transcript, free reading)
        ("ENV", "node heap OOM during tsc", 134, oom, 1.10),
        ("ENV", "esbuild ENOMEM", 1, "ERROR: write /dev/stdout: ENOMEM\n", 0.80),
        ("ENV", "bare crash exit, no toolchain line", 3221225477, "=== C:\\...\\tsc.cmd\n", 1.40),
        ("ENV", "process killed phrase", 1, "child process was killed by the job object\n", 2.00),
        # The direction that matters: a red must not be excused because the host happened to be busy.
        ("PRODUCT", "type error while memory was low", 2,
         "src/scenario.ts(41,9): error TS2345: Argument of type 'string' is not assignable.\n", 1.20),
        ("PRODUCT", "crash code but a real error printed", 137,
         "src/scenario.ts(9,1): error TS2307: Cannot find module './x'.\n", 1.20),
        ("PRODUCT", "the word killed inside a path", 2,
         "src/killed-row-warning.ts(3,1): error TS2322: Type 'number' is not assignable.\n", 3.00),
        ("PRODUCT", "empty transcript, ordinary exit code", 1, "", 2.10),
    ]
    bad = 0
    for want, label, rc, text, free in cases:
        got, reason = build_verdict("tsc", rc, text.encode("utf-8"), free)
        good = got == want
        bad += 0 if good else 1
        print("%-46s want=%-7s got=%-7s %s | %s" % (label, want, got, "OK" if good else "WRONG", reason[:120]))
        if not reason.strip():
            bad += 1
            print("  ! a verdict with no reason is not a verdict")
    print("fmt_gb(None) = %r | control: no TypeError after a failed reading = %s"
          % (fmt_gb(None), fmt_gb(None) == "read failed"))
    bad += 0 if fmt_gb(None) == "read failed" and fmt_gb(2.66) == "2.66 GB" else 1
    print("BUILD VERDICT SELFTEST %s (%d states, %d wrong)" % ("PASS" if bad == 0 else "FAIL", len(cases) + 1, bad))
    sys.exit(0 if (f is not None and bad == 0) else 1)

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
if f is None:
    log("READ_FAILED at the window line — the reading is left unrecorded rather than formatted as a number, because "
        "raising on that format would kill the lane inside its own window")
log("WINDOW", fmt_gb(f), "elapsed %d s — building apps/web (no process touched)" % int(time.time() - t0))

before = BUILD_LOG.stat().st_size if BUILD_LOG.is_file() else 0
rc = run([str(TSC), "-p", "tsconfig.build.json"])
log("TSC exit", rc, "| transcript +%d B" % (BUILD_LOG.stat().st_size - before))
if rc:
    kind, why = build_verdict("tsc", rc, tail_of(BUILD_LOG, before), free_gb())
    log("BUILD_%s %s" % (kind, why))
    if kind == "ENV":
        log("VERDICT: SC33 PREBUILD INCOMPLETE (environment) — the host lost the window during the build, the client "
            "is not built, so this lane is unfinished and nothing about it may be read as a product red")
        sys.exit(8)
    log("VERDICT: SC33 PREBUILD RED (product) — tsc failed while the host still had memory, which is this unit's code "
        "to fix, not the queue's to retry")
    sys.exit(3)

before = BUILD_LOG.stat().st_size if BUILD_LOG.is_file() else 0
rc = run([str(ESBUILD)] + ESBUILD_ENTRIES + ["--bundle", "--format=esm", "--target=es2022",
                                            "--outdir=dist/web/src", "--entry-names=[name].bundle"])
log("ESBUILD exit", rc, "| transcript +%d B" % (BUILD_LOG.stat().st_size - before))
if rc:
    kind, why = build_verdict("esbuild", rc, tail_of(BUILD_LOG, before), free_gb())
    log("BUILD_%s %s" % (kind, why))
    if kind == "ENV":
        log("VERDICT: SC33 PREBUILD INCOMPLETE (environment) — the host lost the window during the bundle, the client "
            "is not built, so this lane is unfinished and nothing about it may be read as a product red")
        sys.exit(9)
    log("VERDICT: SC33 PREBUILD RED (product) — esbuild failed while the host still had memory, which is this unit's "
        "code to fix, not the queue's to retry")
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
