"""Re-run the seven gate legs on the carried tree, but only inside a RAM window.

The floor is the calibrated 2.66 GB free; this script never lowers it and never kills a foreign process — it waits.
Each leg's own output is written between the markers the comment renderer parses (`--- legX …`, `legX_exit=…`), so a
red leg stays a number in a log rather than a sentence in a comment.

Run: python run-gates-2480-carried3.py [OUT.log]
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
LANE = Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
ROOT = LANE / "wt-2480"
PY = Path(r"C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe")
WEB = ROOT / "apps" / "web"
EVID = ROOT / "docs/workspace/evidence/sc32-manual-deletion-record-list-2026-12-15"
FLOOR_GB = 2.66            # calibrated; not a tunable
STREAK = 2                 # two consecutive reads above the floor, as the witness queue does
CEILING_S = 4 * 3600
POLL_S = 60
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else LANE / "gates-2480-carried3.log"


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
        # The queue can outlast the head it started on. main lands repeatedly while a chain waits, and a window spent on
        # a tree that main has since moved past measures nothing (carried10 queued 32 min on exactly such a head). So the
        # lag is re-classified each poll, and a product move ends the queue before a window is spent on it.
        prod, above_n = lag_classify()
        if prod:
            emit("STALE %s main brought %d product path(s) above this head while the chain queued (%d path(s) total): %s"
                 % (now(), len(prod), above_n, prod[:4]))
            return "STALE"
        if f >= FLOOR_GB:
            streak += 1
            if streak >= STREAK:
                return f
        else:
            streak = 0
        time.sleep(POLL_S)
    return None


def resolve(cmd):
    """Absolute path for a leg's program, or None.

    carried9 died here at 14:04:30Z with `FileNotFoundError: [WinError 2]`, after legs A-D had gone green inside a window
    it had waited an hour for. The cause is not the queue: this chain is spawned through `Win32_Process Create`, which is
    CreateProcess, and CreateProcess does not run the shell's extension search. `npm` on this host is `npm.cmd`, so the
    bare name in `leg(\"E\", [\"npm\", ...])` is simply not an executable to it, however many shells can find it. Legs A-D
    survived because they name an interpreter by absolute path. So the first token is resolved here, at the same time the
    whole PATH is known to be the queue's own, and the resolved string is what reaches the marker line — a log that says
    `npm run typecheck` cannot be replayed by a reader whose PATH differs.
    """
    head = str(cmd[0])
    if os.sep in head or (os.altsep or "") in head:
        return head if os.path.isfile(head) else None
    return shutil.which(head)


def leg(name, cmd, cwd, env=None, timeout=2400):
    prog = resolve(cmd)
    if prog is None:
        # A missing binary is not a red, and it must not be dressed as one either: no `legX_exit=` marker is written,
        # because every downstream consumer (the staging tool, the comment renderer, the witness arm) counts those
        # markers as proof that a leg reported a number. The lane ends INCOMPLETE with a leg that never ran.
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


def other_lane():
    """Names of live python processes running a queued chain, other than this one.

    Matched by command line, not by interpreter path: the shared `cubi-ci-tools` python belongs to no lane. Two armed RAM
    gates on this host manufacture fake reds, so a chain that starts while another is waiting has to stop before it costs
    anything.
    """
    js = subprocess.run(["powershell", "-NoProfile", "-Command",
                         "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                         "ForEach-Object { \"$($_.ProcessId)|$($_.CommandLine)\" }"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    hits = []
    for line in js.splitlines():
        pid, _, cmd = line.partition("|")
        if str(os.getpid()) == pid.strip():
            continue
        if re.search(r"run-gates-2480-carried\d+\.py|run-gates-sc33\.py|sc33-prebuild\.py", cmd or ""):
            hits.append((pid.strip(), (cmd or "").split("\\")[-1][:60]))
    return hits


def lag_classify():
    """(product_paths, total_paths) that origin/main has above this head, or (None, 0) when main is fully carried.

    A queue that refuses every move main makes is a queue that never runs: main lands several times an hour on this
    repository, and `carried11` was stopped for a product move while a documentation move costs the gate nothing. So the
    lag is classified rather than counted, exactly as `render-2480-carry-comment.py` classifies it: documentation may sit
    above a gated head, code may not, because a code path above the head means the legs measured a tree that will not
    land.
    """
    mmain = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "origin/main"], capture_output=True,
                           text=True).stdout.strip()
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                          text=True).stdout.strip()
    if subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", mmain, head]).returncode == 0:
        return [], 0
    mb = subprocess.run(["git", "-C", str(ROOT), "merge-base", head, mmain], capture_output=True,
                        text=True).stdout.strip()
    above = [p for p in subprocess.run(["git", "-C", str(ROOT), "diff", "--name-only", mb, mmain],
                                       capture_output=True, text=True).stdout.splitlines() if p.strip()]
    return [p for p in above if not p.startswith("docs/")], len(above)


def main():
    if not ROOT.is_dir():
        emit("ABORT no worktree at %s" % ROOT)
        return 2
    rivals = other_lane()
    if rivals:
        emit("ABORT another chain is live on this host: %s" % rivals)
        return 2
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                          text=True).stdout.strip()
    tree = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD^{tree}"], capture_output=True,
                          text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True,
                           text=True).stdout.strip()
    emit("start %s tree=%s" % (now(), tree))
    emit("head %s dirty=%s" % (head, "yes" if dirty else "no"))
    # Provenance the merge gate needs: whether this head already carries the tip origin/main holds. If it does not, the
    # legs below describe a tree that is not the landing tree, and the gate has to be re-measured after the carry.
    mmain = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "origin/main"], capture_output=True,
                           text=True).stdout.strip()
    inside = subprocess.run(["git", "-C", str(ROOT), "merge-base", "--is-ancestor", mmain, head]).returncode == 0
    ahead = subprocess.run(["git", "-C", str(ROOT), "rev-list", "--count", "%s..%s" % (head[:9], mmain)],
                           capture_output=True, text=True).stdout.strip()
    emit("origin/main %s inside this head: %s (main commits this head lacks: %s)"
         % (mmain[:9], "yes" if inside else "no", ahead))
    prod, above_n = lag_classify()
    emit("main above this head: %d path(s) since the merge base, of which non-docs %d %s"
         % (above_n, len(prod), prod[:4]))
    if prod:
        emit("ABORT main moved with product paths; carry it in before spending a window (no window was taken)")
        return 2
    if above_n:
        emit("NOTE docs-only lag accepted: %d documentation path(s) sit above the measured head, the tier the gate "
             "renderer already allows and the carry comment states in prose" % above_n)
    if dirty:
        emit("ABORT the carried worktree is not clean; legs must measure a committed tree")
        return 2
    # Pre-flight the programs the heavy legs name, before the window is spent waiting for it. A window on this host
    # costs hours of queue and seconds of failure, which is exactly the exchange carried9 made at 14:04:30Z.
    progs = {"A": str(PY), "E": resolve(["npm"]), "F": resolve(["npx"]), "G": resolve(["npm"])}
    emit("leg binaries: " + " | ".join("%s=%s" % (k, v if v else "MISSING") for k, v in sorted(progs.items())))
    missing = sorted(k for k, v in progs.items() if not v or not os.path.isfile(v))
    if missing:
        emit("ABORT legs %s name a program this PATH cannot resolve; no window was taken" % ",".join(missing))
        return 2
    f = wait_window()
    if f == "STALE":
        emit("ABORT the head went stale in the queue; no window was taken and no leg ran, so this lane owes no "
             "legX_exit= marker")
        emit("VERDICT: CARRIED GATES INCOMPLETE — main moved past this head with product paths while the chain queued")
        return 5
    if f is None:
        emit("CEILING reached without a window of %.2f GB free; no leg was run" % FLOOR_GB)
        return 3
    emit("%s WINDOW_OPEN free=%.2fGB" % (now(), f))
    # The queue can hold for hours, and during that time anything can be committed into this worktree — the lane's own
    # evidence commits most of all. The head line above records what the chain read when it started, so re-read before
    # the first leg and refuse to run if the tree moved: legs that measure an undeclared tree cannot be cited.
    head2 = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                           text=True).stdout.strip()
    tree2 = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD^{tree}"], capture_output=True,
                           text=True).stdout.strip()
    dirty2 = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True,
                            text=True).stdout.strip()
    emit("head-at-fire %s tree=%s dirty=%s" % (head2, tree2, "yes" if dirty2 else "no"))
    if head2 != head or tree2 != tree or dirty2:
        emit("ABORT the worktree moved while the chain queued (start %s tree %s, at fire %s tree %s, dirty %s); "
             "no leg was run" % (head[:9], tree[:9], head2[:9], tree2[:9], bool(dirty2)))
        return 4
    env = {"SYSTEMROOT": str(Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))),
           "PYTHONPATH": str(ROOT / "src"),
           "PATH": os.pathsep.join([str(PY.parent), str(PY.parent / "Scripts"), os.environ.get("PATH", "")])}
    scenario_files = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests").glob("test_scenario_*.py"))
    emit("leg B file set (%d): %s" % (len(scenario_files), " ".join(scenario_files)))
    results = {}
    results["A"] = leg("A", [PY, EVID / "scripts" / "sc32-final-gates.py", ROOT], ROOT, env)
    results["B"] = leg("B", [PY, "-m", "pytest", "-q"] + scenario_files, ROOT, env, timeout=2400)
    results["C"] = leg("C", [PY, "-m", "pytest", "-q", "tests/test_help_quote_pairing.py"], ROOT, env, timeout=900)
    results["D"] = leg("D", [PY, "-m", "pytest", "-q", "tests/test_scenario_manual_deletion_records.py",
                             "tests/test_scenario_manual_deletion_kinds.py"], ROOT, env, timeout=900)
    results["E"] = leg("E", ["npm", "run", "typecheck"], WEB, timeout=2400)
    results["F"] = leg("F", ["npx", "tsx", "--test", "src/scenario-api.test.ts", "src/scenario-reasons.test.ts",
                             "src/scenario-merge-dialog.test.ts", "src/scenario-difference-report.test.ts"],
                       WEB, timeout=2400)
    results["G"] = leg("G", ["npm", "test"], WEB, timeout=3600)
    emit("legG end %s" % now())
    nobin = [k for k, (rc, _o) in results.items() if rc is None]
    red = [k for k, (rc, _o) in results.items() if rc not in (0, None)]
    # rollups, so a reader does not have to re-count the block
    for k in ("F", "G"):
        nums = re.findall(r"^\S* ?tests (\d+)$", results[k][1], re.M)
        fails = re.findall(r"^\S* ?fail (\d+)$", results[k][1], re.M)
        emit("rollup %s: tests %s fail %s" % (k, ",".join(nums), ",".join(fails)))
    if nobin:
        # Stated separately from RED: a leg that did not start owes the host a rerun, while a red leg owes the branch a
        # fix, and reading one as the other is how an environment collapse becomes a false product claim.
        emit("VERDICT: CARRIED GATES INCOMPLETE — legs %s never started" % ",".join(sorted(nobin)))
        return 7
    emit("VERDICT: %s" % ("CARRIED GATES PASS" if not red else "CARRIED GATES RED: %s" % ",".join(sorted(red))))
    return 0 if not red else 1



if __name__ == "__main__":
    # A lane that dies between two WAIT lines leaves a log that explains nothing, which is exactly what happened to
    # carried7 at 08:18Z after 166 queued minutes with no CEILING and no ABORT branch reached. Whatever the cause, the
    # next reader is owed the last frame rather than an absence, so the crash is written into the log it was queueing in
    # and every exit - clean, red, or thrown - is closed by an EXIT rc line.
    try:
        _rc = main()
    except BaseException:
        import traceback
        emit("DIED %s after %d log lines, %d of them WAIT" %
             (now(), len(log_lines), sum(1 for x in log_lines if " WAIT " in x)))
        emit(traceback.format_exc().rstrip())
        _rc = 9
    emit("EXIT rc=%d" % _rc)
    sys.exit(_rc)
