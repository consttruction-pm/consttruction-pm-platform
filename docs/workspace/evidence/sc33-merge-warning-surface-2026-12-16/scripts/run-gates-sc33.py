"""SC-33 — run the unit's heavy legs, but only inside a real RAM window and only after #2480's chain is done.

Why the two guards, both from this host's history:

* The floor is the calibrated 2.66 GB free. This script never lowers it and never kills a foreign process; it waits.
* Two runners armed at once do not share a window, they *steal* it. #2480's queue is the older claim on this host, and
  its witness is what carries SC-31's and SC-32's S12 assertions. So this runner refuses to arm while that log has no
  terminal `VERDICT:` line, and it takes a lock file that names the lane holding it. `--ignore-order` exists so the
  human can overrule it deliberately; the default is the safe order.

Every leg's output lands between markers the fix-log filler parses (`--- leg X …`, `legX_exit=…`), so a red leg stays
a number in a log rather than a sentence in a comment.

The window is re-read before every leg, not only before the first. A host that had 2.7 GB free at 05:00Z can have 0.8 GB
at 08:40Z, and `npm test` under pressure exits non-zero exactly like a real failure; the chain therefore stops with an
INCOMPLETE verdict and leaves the unrun legs without markers, so a collapsed window reads as an environment stop in the
ledger instead of a red against this unit's code.

Run: python -B run-gates-sc33.py [OUT.log] [--ignore-order] [--preflight]
[--selftest-floors|--selftest-order|--selftest-window]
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
# How long a single leg may wait for the window to come back before the chain gives it up. Not a second floor: the
# window must still be the calibrated one, this is only the patience spent re-reading it between legs.
HOLD_S = 1500
MIN_POLL_S = 5              # a re-read is never a busy spin; the smoke harness sets this to zero to stay instant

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


def hold_before(name, sampler=None, limit=None, poll=None, need=None, sleeper=None):
    """Re-read the window between legs, and say honestly when it is gone.

    A window won at 05:00Z is not a window that still exists at 08:40Z. When free RAM has collapsed, `npm test` and
    `tsc` do not fail *differently* from a real product red — they just exit non-zero after an allocation failure, and
    the ledger would then attribute an environment collapse to this unit's code. So a leg does not start blind: the
    sampler is polled with the same streak rule as the opening wait, and if the floor does not come back the chain
    stops with an INCOMPLETE verdict and leaves the unrun legs without their `legX_exit=` markers, which is what makes
    every downstream reader (classify, arm-sc33.ps1, stage-sc33-evidence.py) treat the lane as unfinished rather than
    as a green or a red.
    """
    sampler = sampler or free_gb
    limit = HOLD_S if limit is None else limit
    poll = POLL_S if poll is None else poll
    need = STREAK if need is None else need
    sleeper = sleeper or time.sleep
    t0 = time.time()
    streak = 0
    while True:
        f, load = sampler()
        if f >= FLOOR_GB:
            streak += 1
            emit("rambefore %s free=%.2fGB load=%d%% streak=%d ok=%s"
                 % (name, f, load, streak, "yes" if streak >= need else "waiting"))
            if streak >= need:
                return True, f
        else:
            streak = 0
            emit("rambefore %s free=%.2fGB load=%d%% streak=0 ok=no" % (name, f, load))
        if time.time() - t0 >= limit:
            return False, f
        # Never a busy spin: even with poll forced to zero (the selftests, the harness) a low read waits MIN_POLL_S, so
        # a collapsed window cannot turn this guard into a second load on a host that is already out of memory.
        sleeper(max(poll, MIN_POLL_S))


def ramafter(name):
    """Free RAM the moment a leg returned. A non-zero exit with the host nearly empty is a rerun question, not a
    product finding, and this line is what lets the ledger say so instead of guessing afterwards."""
    f, load = free_gb()
    emit("ramafter %s free=%.2fGB load=%d%%%s" % (name, f, load, "" if f >= FLOOR_GB else " (window lost)"))
    return f


def resolve(cmd):
    """Absolute path for a leg's program, or None.

    Copying the shape that #2480's `carried9` had to learn the expensive way: this chain is spawned detached through
    `Win32_Process Create`, which is CreateProcess, and CreateProcess does not run the shell's PATHEXT search. `npm` and
    `npx` on this host are `.CMD` shims, so a bare name in a leg is simply not an executable to it, however many shells
    can find it — and `carried9` proved that inside a window it had queued an hour for, dying at leg E with
    `FileNotFoundError: [WinError 2]` after four green legs. The existing `need` census above only says the program
    exists *somewhere*; the invocation needs the string that CreateProcess accepts, so it is resolved here and the
    resolved path is what reaches the marker line — a log that says `npm test` cannot be replayed by a reader whose
    PATH differs.
    """
    head = str(cmd[0])
    if os.sep in head or (os.altsep or "") in head:
        return head if os.path.isfile(head) else None
    return shutil.which(head)


def leg(name, cmd, cwd, env=None, timeout=2400):
    prog = resolve(cmd)
    if prog is None:
        # Not a red, and not dressed as one either: no `legX_exit=` marker is written, because every consumer of this log
        # (`stage-sc33-evidence.py`, `arm-sc33.ps1`, and `classify` just below) counts those markers as proof that a leg
        # reported a number. The lane ends INCOMPLETE with a leg that never started, which owes the host a rerun instead
        # of owing the branch a fix.
        emit("leg%s_NOBIN %s is not resolvable on this PATH, so this leg never started" % (name, cmd[0]))
        return None, ""
    emit("--- leg %s %s start %s" % (name, " ".join([prog] + [str(c) for c in cmd[1:]])[:180], now()))
    e = dict(os.environ)
    e.setdefault("SYSTEMROOT", str(Path(r"C:\Windows")))
    e.update(env or {})
    try:
        r = subprocess.run([prog] + [str(c) for c in cmd[1:]], cwd=str(cwd), capture_output=True, text=True,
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
    all seven leg exit markers, so a passing sentence cannot stand in for a finished run — and a leg that could not
    resolve its program writes `legX_NOBIN` with no exit marker precisely so that this rule, not a prose excuse, is what
    keeps the lane unready.
    """
    legs = len(set(re.findall(r"^leg([A-G])_exit=", text, re.M)))
    superseded = [l for l in text.splitlines() if re.match(r"^NOTE\b.*\bsuperseded\b", l)]
    terminal = [l for l in text.splitlines() if CHAIN_VERDICT.match(l) or l.startswith("CEILING")]
    inner = [l for l in text.splitlines() if l.startswith("VERDICT:") and not CHAIN_VERDICT.match(l)]
    last = terminal[-1] if terminal else ""
    if superseded:
        return False, ("is annotated superseded (%s), so its verdict describes a tree this lane will not land"
                       % superseded[-1][:70]), last or superseded[-1]
    if last.startswith("VERDICT:") and "INCOMPLETE" in last:
        return False, ("stopped because the RAM window collapsed (%s), which is an environment stop rather than a "
                       "product red, so the lane is unfinished" % last[:78]), last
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
        # A chain that lost the window mid-run is neither green nor red: four legs have exit markers and the verdict
        # says INCOMPLETE. Read as "finished" it would hand the next lane a window on top of a half-measured tree.
        ("env window lost after four legs", "".join("leg%s_exit=0\n" % k for k in "ABCD")
         + "ENV_WINDOW_LOST before E: free=1.10GB under the floor of 2.66 for 1500s; legs ABCD ran, E never started, "
           "so nothing here may be read as a product red\n"
         + "VERDICT: SC33 HEAVY GATES INCOMPLETE: the RAM window was lost before leg E\n", False),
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


def selftest_window():
    """Drive `hold_before` over planted RAM readings, with the sampler and the clock injected.

    Nothing here touches the real memory state or the log file: `emit` is captured so the selftest cannot write
    `gates-sc33-heavy.log`, and `poll=0` keeps it instant. Both directions are required — a guard that never lets a leg
    run would be safe but useless, and a guard that always proceeds is the failure mode this whole lane exists to
    avoid, because an OOM inside `npm test` looks exactly like a product red in the tally.
    """
    global emit
    real_emit, captured = emit, []
    emit = captured.append
    try:
        def sampler(vals):
            state = {"i": 0}

            def one():
                i = min(state["i"], len(vals) - 1)
                state["i"] += 1
                return vals[i], 70
            one.n = lambda: state["i"]
            return one

        cases = [
            # (label, readings, limit seconds, expected proceed, expected samples used)
            # The proceed cases get a generous limit because they end on the streak, not on the clock; the refusal case
            # gets limit=0 so it gives up on its very first low reading instead of spinning with poll=0.
            ("already open", [3.00, 3.00, 1.00], 60, True, 2),
            ("recovers mid-wait", [1.10, 3.00, 3.00], 60, True, 3),
            ("single read is not a window", [3.00, 1.00, 3.00], 60, True, 4),   # streak resets, needs two in a row
            ("never recovers", [0.80, 0.75, 0.70], 0, False, 1),
            ("exactly the floor counts", [2.66, 2.66], 60, True, 2),
            ("one hundredth under does not", [2.65, 3.00, 3.00], 60, True, 3),
        ]
        bad = 0
        used = 0
        sleeps = []
        for label, vals, limit, want, want_n in cases:
            s = sampler(vals)
            got, f = hold_before("E", sampler=s, limit=limit, poll=0, sleeper=sleeps.append)
            ok = got == want and s.n() == want_n
            used += s.n()
            bad += 0 if ok else 1
            print("window case %-28s -> proceed=%-5s want=%-5s samples=%d want=%d free=%.2f %s"
                  % (label, got, want, s.n(), want_n, f, "OK" if ok else "WRONG"))
        # The anti-spin property: with poll forced to zero, every wait between two low readings is still a real sleep.
        # A guard that busy-polled memory state would itself be the load that keeps the window closed.
        print("waits requested: %d %s | all at least 5 s: %s"
              % (len(sleeps), sleeps, all(d >= 5 for d in sleeps)))
        if not sleeps or not all(d >= 5 for d in sleeps):
            bad += 1
        lost = [l for l in captured if "ok=no" in l]
        print("rambefore lines: %d (samples used %d), refusals recorded: %d, last refusal: %s"
              % (len(captured), used, len(lost), (lost[-1][:70] if lost else "-")))
        if len(captured) != used or not lost:
            print("MISJUDGED: every reading must leave a line, and at least one refusal must be recorded")
            bad += 1
        # The unfinished log that a refusal produces must not read as a finished lane to the next arm.
        half = "".join("leg%s_exit=0\n" % k for k in "ABCD") + "VERDICT: SC33 HEAVY GATES INCOMPLETE: x\n"
        fin, why, _ = classify(half)
        print("classify of a half-run log: finished=%s (want False) — %s" % (fin, why[:70]))
        bad += 0 if not fin else 1
    finally:
        emit = real_emit
    print("WINDOW SELFTEST %s" % ("PASS" if bad == 0 else "FAIL (%d)" % bad))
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
    if "--selftest-window" in sys.argv:
        return selftest_window()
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
    # The other half of the same pre-window rule: a file that exists is not a program this spawn can start. Resolve the
    # node-side legs now, while a refusal costs only the queue, and print the strings the legs will actually use so the
    # log names a replayable command instead of a shell alias. Placed before the PREFLIGHT return so `--preflight` proves
    # it too — that flag is the only path this lane can exercise outside a window.
    progs = {"A": str(PY), "E": resolve(["npm"]), "F": resolve(["npx"]), "G": resolve(["npm"])}
    emit("leg binaries: " + " | ".join("%s=%s" % (k, v if v else "MISSING") for k, v in sorted(progs.items())))
    unres = sorted(k for k, v in progs.items() if not v or not os.path.isfile(v))
    if unres:
        LOCK.unlink(missing_ok=True)
        emit("ABORT legs %s name a program this PATH cannot resolve; no window was taken" % ",".join(unres))
        return 2
    if PREFLIGHT:
        emit("PREFLIGHT ok: order guard passed, head %s is committed and clean, deps and leg binaries resolve. Legs would be "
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
    # The seven legs, in the order they were written, each behind a fresh reading of the window. Cheapest first: A is
    # the static gate, so if the collapse happens after the unit's own invariants have been witnessed, the log still
    # carries a real result for the legs that did run.
    plan = [
        ("A", lambda: leg("A", [PY, "-B", EVID / "scripts" / "sc33-final-gates.py", str(ROOT)], ROOT, env, timeout=900)),
        ("B", lambda: leg("B", [PY, "-m", "pytest", "-q"] + scenario_files, ROOT, env, timeout=2400)),
        ("C", lambda: leg("C", [PY, "-m", "pytest", "-q", "tests/test_help_quote_pairing.py"], ROOT, env, timeout=900)),
        ("D", lambda: leg("D", [PY, "-m", "pytest", "-q", "tests/test_scenario_merge.py"], ROOT, env, timeout=1200)),
        ("E", lambda: leg("E", ["npm", "run", "typecheck"], WEB, timeout=2400)),
        ("F", lambda: leg("F", ["npx", "tsx", "--test", "src/scenario-api.test.ts", "src/scenario-reasons.test.ts",
                               "src/scenario-merge-dialog.test.ts", "src/scenario-difference-report.test.ts"],
                          WEB, timeout=2400)),
        ("G", lambda: leg("G", ["npm", "test"], WEB, timeout=3600)),
    ]
    for nm, run in plan:
        # Leg A follows the opening wait directly, so one confirming read is enough; from B onward, minutes have passed
        # and the same two-read streak the window is opened with is required. Otherwise the guard spends the window it
        # is protecting: seven legs x two 60-second polls is fourteen minutes of holding a scarce resource.
        ok, f = hold_before(nm, need=1 if nm == "A" else STREAK, poll=0 if nm == "A" else POLL_S)
        if not ok:
            done = "".join(k for k in "ABCDEFG" if k < nm)
            emit("ENV_WINDOW_LOST before %s: free=%.2fGB under the floor of %.2f for %ds; legs %s ran, %s never "
                 "started, so nothing here may be read as a product red"
                 % (nm, f, FLOOR_GB, HOLD_S, done or "none", nm))
            emit("VERDICT: SC33 HEAVY GATES INCOMPLETE: the RAM window was lost before leg %s" % nm)
            LOCK.unlink(missing_ok=True)
            return 5
        results[nm] = run()
        ramafter(nm)
    emit("legG end %s" % now())
    nobin = [k for k, (rc, _o) in results.items() if rc is None]
    red = [k for k, (rc, _o) in results.items() if rc not in (0, None)]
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
        if k in nobin:
            emit("floor %s: not measured, that leg never started" % k)
            continue
        got = tally(k, results[k][1])
        state = "OK" if got >= FLOORS[k] else "SHORT"
        emit("floor %s: passed %d floor %d -> %s" % (k, got, FLOORS[k], state))
        if state == "SHORT":
            red.append(k)
    for k in ("F", "G"):
        if k in nobin:
            emit("floor %s: not measured, that leg never started" % k)
            continue
        got = tally(k, results[k][1])
        state = "OK" if got >= FLOORS[k] else "SHORT"
        emit("floor %s: tests %d floor %d -> %s" % (k, got, FLOORS[k], state))
        if state == "SHORT":
            red.append(k)
    if nobin:
        # Stated apart from RED on purpose. `npm test` that cannot start is an environment stop: it asks the next lane for
        # a window, while a red asks this branch for a fix, and a log that prints one as the other is how a missing `.CMD`
        # shim becomes a false product claim. No PASS is possible with a leg that never ran, however green the rest is.
        emit("VERDICT: SC33 HEAVY GATES INCOMPLETE — legs %s never started" % ",".join(sorted(nobin)))
        LOCK.unlink(missing_ok=True)
        return 7
    emit("VERDICT: %s" % ("SC33 HEAVY GATES PASS" if not red else "SC33 HEAVY GATES RED: %s" % ",".join(sorted(red))))
    LOCK.unlink(missing_ok=True)
    return 0 if not red else 1


if __name__ == "__main__":
    # Why the shape of this tail: #2480's `carried7` queued 166 minutes, stopped between two WAIT lines, and left no
    # trace of how, because its launcher's `> file 2>&1` was handed to CreateProcess (no shell) and the runner had no
    # crash branch. A RAM window on this host is waited out in hours, so an unattributed stop costs the next reader the
    # whole lane. Every exit — pass, red, refused, or thrown — now ends with an EXIT rc= line, and a thrown one writes
    # its own traceback between the WAIT lines instead of into nowhere.
    _rc = 1
    try:
        _rc = main()
    except SystemExit as _e:
        _rc = _e.code if isinstance(_e.code, int) else 1
    except BaseException:
        import traceback
        emit("DIED %s after %d log lines, %d of them WAIT: an unhandled exception, not a verdict"
             % (now(), len(log_lines), sum(1 for x in log_lines if " WAIT " in x)))
        emit(traceback.format_exc().rstrip())
        _rc = 9
    finally:
        LOCK.unlink(missing_ok=True)
    emit("EXIT rc=%d" % _rc)
    sys.exit(_rc)
