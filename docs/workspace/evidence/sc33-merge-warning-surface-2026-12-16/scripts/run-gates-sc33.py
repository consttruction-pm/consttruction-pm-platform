"""SC-33 — run the unit's heavy legs, but only inside a real RAM window and only after #2480's chain is done.

Why the two guards, both from this host's history:

* The floor is the calibrated 2.66 GB free. This script never lowers it and never kills a foreign process; it waits.
* Two runners armed at once do not share a window, they *steal* it. #2480's queue is the older claim on this host, and
  its witness is what carries SC-31's and SC-32's S12 assertions. So this runner refuses to arm while that log has no
  terminal `VERDICT:` line, and it takes a lock file that names the lane holding it. `--ignore-order` exists so the
  human can overrule it deliberately; the default is the safe order.

Every leg's output lands between markers the fix-log filler parses (`--- leg X …`, `legX_exit=…`), so a red leg stays
a number in a log rather than a sentence in a comment.

Run: python -B run-gates-sc33.py [OUT.log] [--ignore-order] [--preflight]
`--preflight` runs every guard and the tree/dep checks, prints what it would execute, and exits before the wait — so
the abort paths are testable on a host that cannot spare a window.
"""
import ctypes
import ctypes.wintypes
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
ROOT = Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33")
PY = Path(r"C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe")
WEB = ROOT / "apps" / "web"
EVID = ROOT / "docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16"
PRIOR = Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq\gates-2480-carried3.log")
LOCK = Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-gates.lock")
FLOOR_GB = 2.66            # calibrated; not a tunable
STREAK = 2                 # two consecutive reads above the floor, as the witness queue does
CEILING_S = 4 * 3600
POLL_S = 60
IGNORE_ORDER = "--ignore-order" in sys.argv
PREFLIGHT = "--preflight" in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith("--")]
OUT = Path(args[0]) if args else Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe\gates-sc33-heavy.log")


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def free_gb():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(m)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 2 ** 30, m.dwMemoryLoad


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


log_lines = []


def emit(line):
    print(line, flush=True)
    log_lines.append(line)
    OUT.write_text("\n".join(log_lines) + "\n", encoding="utf-8", newline="\n")


def wait_window():
    t0 = time.time()
    streak = 0
    while time.time() - t0 < CEILING_S:
        f, load = free_gb()
        emit("%s WAIT free=%.2fGB load=%d%% floor=%.2f streak=%d" % (now(), f, load, FLOOR_GB, streak))
        if f >= FLOOR_GB:
            streak += 1
            if streak >= STREAK:
                return f
        else:
            streak = 0
        time.sleep(POLL_S)
    return None


def leg(name, cmd, cwd, env=None, timeout=2400):
    emit("--- leg %s %s start %s" % (name, " ".join(str(c) for c in cmd)[:180], now()))
    e = dict(os.environ)
    e.setdefault("SYSTEMROOT", str(Path(r"C:\Windows")))
    e.update(env or {})
    try:
        r = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=e)
        out = (r.stdout or "") + (("\n[stderr]\n" + r.stderr) if r.stderr.strip() else "")
        emit(out.rstrip())
        emit("leg%s_exit=%d" % (name, r.returncode))
        return r.returncode, out
    except subprocess.TimeoutExpired:
        emit("leg%s_exit=TIMEOUT after %ds" % (name, timeout))
        return -1, ""


def blob(path):
    r = subprocess.run(["git", "-C", str(ROOT), "hash-object", str(path)], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def main():
    # 1. the order guard, before anything costs memory
    if PRIOR.is_file():
        text = PRIOR.read_text(encoding="utf-8", errors="replace")
        terminal = [l for l in text.splitlines() if l.startswith("VERDICT:") or l.startswith("CEILING")]
        if not terminal and not IGNORE_ORDER:
            emit("ABORT #2480's queue has not reached a verdict (%s). Its legs own the window; "
                 "re-run with --ignore-order only if that lane is genuinely finished." % PRIOR.name)
            return 2
        emit("prior lane state: %s" % (terminal[-1][:120] if terminal else "ignored by flag"))
    else:
        emit("note: no prior queue log at %s; arming without the order guard" % PRIOR)
    if LOCK.exists():
        emit("ABORT lock held: %s (%s)" % (LOCK, LOCK.read_text(encoding="utf-8", errors="replace")[:120]))
        return 2
    LOCK.write_text("sc33 gates armed %s\n" % now(), encoding="utf-8", newline="\n")

    # 2. the tree the legs will measure must be committed, and the deps must really be the manifest's
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    tree = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD^{tree}"], capture_output=True,
                          text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True,
                           text=True).stdout.strip()
    emit("start %s tree=%s" % (now(), tree))
    emit("head %s dirty=%s" % (head, "yes" if dirty else "no"))
    if dirty:
        LOCK.unlink(missing_ok=True)
        emit("ABORT the unit worktree is not clean; legs must measure a committed tree")
        return 2
    for rel in ("apps/web/package.json", "apps/web/package-lock.json"):
        emit("manifest %s blob %s" % (rel, blob(ROOT / rel)))
    if not (WEB / "node_modules" / "typescript").exists():
        LOCK.unlink(missing_ok=True)
        emit("ABORT apps/web/node_modules is absent or dangling; legs E/F/G would die on a missing binary")
        return 2
    emit("deps: %s" % ",".join(sorted(p.name for p in (WEB / "node_modules").iterdir())))
    if PREFLIGHT:
        emit("PREFLIGHT ok: order guard passed, head %s is committed and clean, deps resolve. Legs would be "
             "A sc33-final-gates, B test_scenario_*, C test_help_quote_pairing, D test_scenario_merge, "
             "E npm run typecheck, F tsx --test (4 client files), G npm test." % head[:9])
        return 0

    f = wait_window()
    if f is None:
        LOCK.unlink(missing_ok=True)
        emit("CEILING reached without a window of %.2f GB free; no leg was run" % FLOOR_GB)
        return 3
    emit("%s WINDOW_OPEN free=%.2fGB" % (now(), f))
    env = {"SYSTEMROOT": str(Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))),
           "PYTHONPATH": str(ROOT / "src"),
           "PATH": os.pathsep.join([str(PY.parent), str(PY.parent / "Scripts"), os.environ.get("PATH", "")])}
    scenario_files = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests").glob("test_scenario_*.py"))
    emit("leg B file set (%d): %s" % (len(scenario_files), " ".join(scenario_files)))
    results = {}
    results["A"] = leg("A", [PY, "-B", EVID / "scripts" / "sc33-final-gates.py", str(ROOT)], ROOT, env, timeout=900)
    results["B"] = leg("B", [PY, "-m", "pytest", "-q"] + scenario_files, ROOT, env, timeout=2400)
    results["C"] = leg("C", [PY, "-m", "pytest", "-q", "tests/test_help_quote_pairing.py"], ROOT, env, timeout=900)
    results["D"] = leg("D", [PY, "-m", "pytest", "-q", "tests/test_scenario_merge.py"], ROOT, env, timeout=1200)
    results["E"] = leg("E", ["npm", "run", "typecheck"], WEB, timeout=2400)
    results["F"] = leg("F", ["npx", "tsx", "--test", "src/scenario-api.test.ts", "src/scenario-reasons.test.ts",
                             "src/scenario-merge-dialog.test.ts", "src/scenario-difference-report.test.ts"],
                       WEB, timeout=2400)
    results["G"] = leg("G", ["npm", "test"], WEB, timeout=3600)
    emit("legG end %s" % now())
    red = [k for k, (rc, _o) in results.items() if rc != 0]
    for k in ("B", "C", "D"):
        m = re.findall(r"(\d+) passed", results[k][1])
        f_ = re.findall(r"(\d+) failed", results[k][1])
        s = re.findall(r"(\d+) skipped", results[k][1])
        emit("rollup %s: passed %s failed %s skipped %s" % (k, ",".join(m) or "-", ",".join(f_) or "-", ",".join(s) or "-"))
    for k in ("F", "G"):
        nums = re.findall(r"^\S* ?tests (\d+)$", results[k][1], re.M)
        fails = re.findall(r"^\S* ?fail (\d+)$", results[k][1], re.M)
        emit("rollup %s: tests %s fail %s" % (k, ",".join(nums), ",".join(fails)))
    emit("VERDICT: %s" % ("SC33 HEAVY GATES PASS" if not red else "SC33 HEAVY GATES RED: %s" % ",".join(sorted(red))))
    LOCK.unlink(missing_ok=True)
    return 0 if not red else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        LOCK.unlink(missing_ok=True)
