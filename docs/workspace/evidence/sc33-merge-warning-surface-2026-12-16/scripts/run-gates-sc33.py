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
import shutil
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
PRIOR_DIR = Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
# Not a constant filename: #2480's chain relaunches as carried4, carried5… whenever a ceiling passes without a window,
# and a guard pinned to one filename would read a superseded lane. `prior_log()` takes the newest by mtime instead.
PRIOR = PRIOR_DIR / "gates-2480-carried3.log"
LOCK = Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-gates.lock")
FLOOR_GB = 2.66            # calibrated; not a tunable
STREAK = 2                 # two consecutive reads above the floor, as the witness queue does
CEILING_S = 4 * 3600
POLL_S = 60
# A leg is only complete when it *ran the tests it owns*. Exit code alone does not prove that: `tsx --test` and
# `npm test` both answer 0 to a run that collected nothing, and a pytest invocation that loses a file still prints
# "passed". These floors come from `count-leg-floors.py`, which counts declarations in the committed tree rather
# than executing anything, so they are minimums that survive main moving in — a leg may report more, never less.
FLOORS = {"B": 170, "C": 7, "D": 49, "F": 69, "G": 2289}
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


def tally(k, out):
    """How many tests leg `k` reports running. The verdict and `--selftest-floors` read this one function, so the
    sample strings below exercise the same expressions the run will."""
    if k in ("B", "C", "D"):
        return sum(int(x) for x in re.findall(r"(\d+) passed", out))
    return sum(int(x) for x in re.findall(r"^\S* ?tests (\d+)$", out, re.M))


def selftest_floors():
    """Both directions: a full reading reaches its floor, and a reading that lost a file or collected nothing does
    not. A tally guard that cannot fail is not a guard."""
    cases = [
        ("B", "======================== 170 passed, 4 warnings in 61.2s ========================", 170, True),
        ("B", "========================= 7 passed in 12.0s ====================================", 7, False),
        ("C", "7 passed in 3.1s", 7, True),
        ("D", "49 passed in 20.0s", 49, True),
        ("F", "ℹ tests 69\nℹ pass 69\nℹ fail 0\n", 69, True),
        ("F", "ℹ tests 0\nℹ pass 0\nℹ fail 0\n", 0, False),
        ("G", "ℹ tests 2271\nℹ fail 0\nℹ tests 16\nℹ fail 0\nℹ tests 2\nℹ fail 0\n", 2289, True),
        ("G", "ℹ tests 2200\nℹ fail 0\n", 2200, False),
    ]
    bad = 0
    for k, out, want, should_pass in cases:
        got = tally(k, out)
        reaches = got >= FLOORS[k]
        ok = got == want and reaches == should_pass
        print("floor selftest %s: parsed %d (want %d) reaches=%s (want %s) %s"
              % (k, got, want, reaches, should_pass, "ok" if ok else "MISPARSED"))
        bad += 0 if ok else 1
    print("FLOOR SELFTEST %s (%d cases, %d bad)" % ("PASS" if bad == 0 else "FAIL", len(cases), bad))
    return 0 if bad == 0 else 1


CHAIN_VERDICT = re.compile(r"^VERDICT: (?:CARRIED GATES|SC33 HEAVY GATES)")


def classify(text):
    """Read the prior lane's last terminal line and say what it proves.

    A log annotated `NOTE … superseded` is never finished, whatever verdict it carries: superseding is how a lane that
    measured the wrong tree is kept as history instead of deleted, and its numbers describe a head nobody intends to
    land. Without this rule, annotating a dead lane also makes it the newest file by mtime, which is exactly what
    `prior_log()` reads.

    `CEILING` is deliberately *not* finished: it means the queue waited four hours and ran nothing, which is the case
    where the chain gets relaunched under a new name — exactly the moment two armed runners would steal each other's
    window. Proved by `--selftest-order`, because a guard that cannot say "no" to that is not a guard.

    The vocabulary matters. Leg A runs the unit's own static gate, and that script prints `VERDICT: FINAL GATES PASS`
    into the middle of the chain log while four legs are still to come; reading any line that starts with `VERDICT:`
    therefore released this lane to arm against a queue that was live. A release needs the chain's own verdict line and
    all seven leg exit markers, so a passing sentence cannot stand in for a finished run.
    """
    legs = len(set(re.findall(r"^leg([A-G])_exit=", text, re.M)))
    superseded = [l for l in text.splitlines() if re.match(r"^NOTE\b.*\bsuperseded\b", l)]
    terminal = [l for l in text.splitlines() if CHAIN_VERDICT.match(l) or l.startswith("CEILING")]
    inner = [l for l in text.splitlines() if l.startswith("VERDICT:") and not CHAIN_VERDICT.match(l)]
    last = terminal[-1] if terminal else ""
    if superseded:
        return False, ("is annotated superseded (%s), so its verdict describes a tree this lane will not land"
                       % superseded[-1][:70]), last or superseded[-1]
    if last.startswith("VERDICT:") and "PASS" in last:
        if legs < 7:
            return False, "reports a chain verdict after only %d of 7 legs, so a leg produced no exit line" % legs, last
        return True, "the prior lane reported a passing chain verdict with all seven legs", last
    if last.startswith("VERDICT:"):
        return False, "reported RED, so that lane is still being worked and still owns the window", last
    if last.startswith("CEILING"):
        return False, "hit its time ceiling without running a leg, so the chain gets relaunched", last
    if inner:
        return False, ("shows only an inner gate verdict (%r) with %d of 7 legs, which is a lane mid-flight, not one "
                       "that finished" % (inner[-1][:48], legs)), inner[-1]
    return False, "has no verdict yet", last


def selftest_order():
    """Plant the prior-lane states, including the one a live queue actually looks like, and require an answer for each."""
    seven = "".join("leg%s_exit=0\n" % k for k in "ABCDEFG")
    six = "".join("leg%s_exit=0\n" % k for k in "ABCDEF")
    cases = [
        ("no terminal line", "start …\n2026-01-01T00:00:00Z WAIT free=1.00GB\n", False),
        ("ceiling only", "CEILING reached without a window of 2.66 GB free; no leg was run\n", False),
        ("red verdict", six + "VERDICT: CARRIED GATES RED: B,F\n", False),
        ("pass verdict, seven legs", seven + "VERDICT: CARRIED GATES PASS\n", True),
        ("pass verdict, six legs", six + "VERDICT: CARRIED GATES PASS\n", False),
        ("inner pass, legs still running",
         "VERDICT: FINAL GATES PASS\n" + "".join("leg%s_exit=0\n" % k for k in "ABCD")
         + "--- leg E npm run typecheck start 2026-12-16T04:53:34Z\n", False),
        ("inner pass only", "VERDICT: FINAL GATES PASS\n", False),
        ("superseded, verdict passing", seven + "VERDICT: CARRIED GATES PASS\n"
         + "NOTE 2026-12-16T05:32Z superseded before any leg started: origin/main moved\n", False),
        ("superseded word in prose, not a NOTE", seven + "VERDICT: CARRIED GATES PASS\n"
         + "the earlier proofs stay parked where they were measured, nothing here is superseded\n", True),
    ]
    bad = 0
    for name, text, want in cases:
        got, why, line = classify(text)
        ok = got == want
        bad += 0 if ok else 1
        print("order case %-26s -> finished=%-5s expected=%-5s %s  (%s)"
              % (name, got, want, "OK" if ok else "WRONG", why))
    print("ORDER SELFTEST %s" % ("PASS" if bad == 0 else "FAIL (%d)" % bad))
    return 0 if bad == 0 else 1


def prior_log():
    """The newest #2480 queue log that has not been superseded (falling back to the newest at all).

    The chain is relaunched under a new name after a ceiling, so reading a filename written today would eventually mean
    reading a lane that no longer exists. But annotating a dead lane also rewrites its mtime, so newest-by-mtime alone
    can point at history: superseded files are skipped while a live one exists, and when every candidate is history the
    newest is returned so `classify` can say so rather than the guard silently disappearing.
    """
    cands = sorted(PRIOR_DIR.glob("gates-2480-carried*.log"), key=lambda p: p.stat().st_mtime) if PRIOR_DIR.is_dir() else []
    for p in reversed(cands):
        try:
            if not re.search(r"^NOTE\b.*\bsuperseded\b", p.read_text(encoding="utf-8", errors="replace"), re.M):
                return p
        except OSError:
            continue
    return cands[-1] if cands else None


def main():
    if "--selftest-floors" in sys.argv:
        return selftest_floors()
    if "--selftest-order" in sys.argv:
        return selftest_order()
    # 1. the order guard, before anything costs memory
    prior = prior_log() or PRIOR
    if prior.is_file():
        finished, why, last = classify(prior.read_text(encoding="utf-8", errors="replace"))
        if not finished and not IGNORE_ORDER:
            emit("ABORT #2480's queue (%s) %s. Its legs own the window, and two armed runners steal it from each "
                 "other rather than share it. Re-run with --ignore-order only if that lane is genuinely finished."
                 % (prior.name, why))
            return 2
        emit("prior lane %s: %s" % ("is finished" if finished else "overridden by --ignore-order", last[:120]))
    else:
        emit("note: no prior queue log under %s; arming without the order guard" % PRIOR_DIR)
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
    # Provenance the merge gate needs, and the reason #2480's queue was replaced twice rather than allowed to fire: if
    # this head does not carry the tip origin/main holds, the legs below measure a tree that is not the landing tree.
    mmain = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "origin/main"], capture_output=True,
                           text=True).stdout.strip()
    inside = subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", mmain, head]).returncode == 0
    lacks = subprocess.run(["git", "-C", str(ROOT), "rev-list", "--count", "%s..%s" % (head, mmain)],
                           capture_output=True, text=True).stdout.strip()
    emit("origin/main %s inside this head: %s (main commits this head lacks: %s)"
         % (mmain[:9], "yes" if inside else "no", lacks))
    if not inside:
        LOCK.unlink(missing_ok=True)
        emit("ABORT the unit head lacks %s of main's commits; carry main in and relaunch instead of spending a window "
             "on a tree that is not the landing tree" % lacks)
        return 2
    if dirty:
        LOCK.unlink(missing_ok=True)
        emit("ABORT the unit worktree is not clean; legs must measure a committed tree")
        return 2
    for rel in ("apps/web/package.json", "apps/web/package-lock.json"):
        emit("manifest %s blob %s" % (rel, blob(ROOT / rel)))
    # Every leg's own entry point, checked before a window is spent: `typescript` alone would pass while legs F and G
    # died on a missing `tsx`, and a window lost to a missing binary is a window the next lane has to win again.
    need = {"leg E tsc": WEB / "node_modules" / "typescript", "leg E tsc.cmd": WEB / "node_modules" / ".bin" / "tsc.cmd",
            "leg F tsx": WEB / "node_modules" / "tsx", "leg F tsx.cmd": WEB / "node_modules" / ".bin" / "tsx.cmd",
            "leg G npm": Path(shutil.which("npm") or "npm-missing"), "leg G node": Path(shutil.which("node") or "node-missing")}
    missing = {k: str(v) for k, v in need.items() if not v.exists()}
    if missing:
        LOCK.unlink(missing_ok=True)
        emit("ABORT a leg's binary is absent, so its suite cannot run: %s" % missing)
        return 2
    emit("deps: %s" % ",".join(sorted(p.name for p in (WEB / "node_modules").iterdir())))
    emit("deps resolved: %s" % ", ".join("%s=%s" % (k, v.name) for k, v in sorted(need.items())))
    if PREFLIGHT:
        emit("PREFLIGHT ok: order guard passed, head %s is committed and clean, deps resolve. Legs would be "
             "A sc33-final-gates, B test_scenario_*, C test_help_quote_pairing, D test_scenario_merge, "
             "E npm run typecheck, F tsx --test (4 client files), G npm test. Tally floors: %s."
             % (head[:9], ", ".join("%s>=%d" % (k, v) for k, v in sorted(FLOORS.items()))))
        return 0

    f = wait_window()
    if f is None:
        LOCK.unlink(missing_ok=True)
        emit("CEILING reached without a window of %.2f GB free; no leg was run" % FLOOR_GB)
        return 3
    emit("%s WINDOW_OPEN free=%.2fGB" % (now(), f))
    # The queue can hold for hours, and during that time anything can be committed into this worktree — the lane's own
    # evidence commits most of all. The head line above records what the chain read when it started; re-read at fire
    # time and refuse, because legs that measure an undeclared tree cannot be cited by the gate comment or the ledger.
    head2 = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    tree2 = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD^{tree}"], capture_output=True,
                           text=True).stdout.strip()
    dirty2 = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True,
                            text=True).stdout.strip()
    emit("head-at-fire %s tree=%s dirty=%s" % (head2, tree2, "yes" if dirty2 else "no"))
    if head2 != head or tree2 != tree or dirty2:
        LOCK.unlink(missing_ok=True)
        emit("ABORT the worktree moved while the chain queued (start %s tree %s, at fire %s tree %s, dirty %s); "
             "no leg was run" % (head[:9], tree[:9], head2[:9], tree2[:9], bool(dirty2)))
        return 4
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
    # Tally, not just exit code. A leg that reports fewer tests than the tree declares did not run the unit's tests,
    # and a green verdict built on it would be a sentence about a run that happened.
    for k in ("B", "C", "D"):
        got = tally(k, results[k][1])
        state = "OK" if got >= FLOORS[k] else "SHORT"
        emit("floor %s: passed %d floor %d -> %s" % (k, got, FLOORS[k], state))
        if state == "SHORT":
            red.append(k)
    for k in ("F", "G"):
        got = tally(k, results[k][1])
        state = "OK" if got >= FLOORS[k] else "SHORT"
        emit("floor %s: tests %d floor %d -> %s" % (k, got, FLOORS[k], state))
        if state == "SHORT":
            red.append(k)
    emit("VERDICT: %s" % ("SC33 HEAVY GATES PASS" if not red else "SC33 HEAVY GATES RED: %s" % ",".join(sorted(red))))
    LOCK.unlink(missing_ok=True)
    return 0 if not red else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    finally:
        LOCK.unlink(missing_ok=True)
