"""SC-33 — execute the heavy runner's post-window path, both with a window that holds and one that collapses.

The first version of this harness proved the seven legs run in order, with the right cwd and env, while the lock is
held. The runner has since gained a per-leg reading of the RAM window, and that code is on the critical path: a leg
that starts after the host runs out of memory exits non-zero and looks exactly like a product red in the tally. So the
harness now runs the committed file twice — once with the window steady (all seven legs, PASS, rc 0) and once with the
window gone before leg E (four legs, INCOMPLETE, rc 5) — and judges the produced logs, not just the return codes.

Only the suites and the memory reading are stubbed, plus — since this run had to be repeated on a checkout that fell
behind `main` — the two ancestry commands, which are rebinds inside the loaded module only. Without that the harness
measures wherever `origin/main` happens to be today rather than the runner: it aborted with rc 2 and the honest report
`the unit head lacks 9 of main's commits` long before any leg, so both window states printed the same refusal. A guard
whose verdict changes with a moving ref cannot be re-run as a regression test, so the ancestry pair is scripted to the
answer a carried head gives, every other command still runs for real, and the counters below state what was intercepted.
"""
import importlib.util
import pathlib
import re
import subprocess
import sys
import tempfile

SRC = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33\docs\workspace\evidence"
                   r"\sc33-merge-warning-surface-2026-12-16\scripts\run-gates-sc33.py")
# By default the harness drives the committed file, because a transcription of a guard is not the guard. The scratch
# copy is accepted only while a change is still being iterated: the committed copy is the one the lane will run, and
# the recorded run below is against the repo path after the change is committed.
if len(sys.argv) > 1:
    SRC = pathlib.Path(sys.argv[1])
    print("driving %s" % SRC)
TALLY = {"A": "VERDICT: SC33 STATIC GATES PASS\n", "B": "172 passed, 3 skipped\n", "C": "7 passed\n",
         "D": "51 passed\n", "E": "tsc ok\n", "F": "ℹ tests 69\nℹ fail 0\n", "G": "ℹ tests 2289\nℹ fail 0\n"}
bad, notes = [], []


def load(out_name, lock_name):
    spec = importlib.util.spec_from_file_location("rgs", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    tmp = pathlib.Path(tempfile.gettempdir())
    mod.OUT = tmp / out_name
    mod.LOCK = tmp / lock_name
    mod.IGNORE_ORDER = True          # neither run takes a window, so neither may queue behind #2480
    mod.wait_window = lambda: 2.70
    # Rebind the name inside this module only, so nothing else in the interpreter loses its subprocess. Two commands are
    # answered: merge-base --is-ancestor (as if main were carried in) and rev-list --count (as if nothing were lacking).
    real_run = mod.subprocess.run
    seen = {"ancestor": 0, "count": 0, "real": 0}

    def scripted(argv, *a, **k):
        joined = " ".join(str(x) for x in argv)
        if "merge-base" in joined and "--is-ancestor" in joined:
            seen["ancestor"] += 1
            return subprocess.CompletedProcess(argv, 0, "", "")
        if "rev-list" in joined and "--count" in joined:
            seen["count"] += 1
            return subprocess.CompletedProcess(argv, 0, "0\n", "")
        seen["real"] += 1
        return real_run(argv, *a, **k)

    class Shim:
        run = staticmethod(scripted)
        TimeoutExpired = subprocess.TimeoutExpired
        CompletedProcess = subprocess.CompletedProcess
        PIPE = subprocess.PIPE

    mod.subprocess = Shim
    mod._stubbed = seen
    # The re-read rule is the streak, not the wall clock: the harness collapses the waits it would otherwise sleep
    # through (POLL_S=60 between two reads is seven minutes of doing nothing) and proves the same decisions.
    mod.POLL_S = 0
    mod.MIN_POLL_S = 0
    # A crashed harness leaves its own temp lock behind, and the runner is right to refuse it. These two names belong to
    # this file only; the real lane's lock lives under %LOCALAPPDATA%\cubi-gates and is never touched here.
    if mod.LOCK.exists():
        print("clearing a stale harness lock: %s" % mod.LOCK.read_text(encoding="utf-8", errors="replace")[:60])
        mod.LOCK.unlink()
    if mod.OUT.exists():
        mod.OUT.unlink()
    return mod


def run(mod, readings, hold_s=None):
    """Drive one chain. `readings` is the scripted free-RAM series the runner sees between legs."""
    calls, held = [], []
    seq = list(readings)

    def fake_leg(name, cmd, cwd, env=None, timeout=None):
        calls.append((name, [str(c) for c in cmd], str(cwd), dict(env or {}), timeout))
        held.append(mod.LOCK.exists())
        # The real leg() writes the banner and the exit marker around the suite's output; the marker lines are what
        # every downstream reader counts, so the stub has to produce them or this harness proves nothing about the log.
        mod.emit("--- leg %s %s start %s" % (name, " ".join(str(c) for c in cmd)[:60], mod.now()))
        mod.emit(TALLY.get(name, "stub\n").rstrip())
        mod.emit("leg%s_exit=0" % name)
        return 0, TALLY.get(name, "stub\n")

    def fake_gb():
        # The runner's sampler contract is free_gb's own: a (gb, load_percent) pair. Handing back the pair as the
        # first element is the mistake this harness exists to catch, so the unpacking here is spelled out.
        gb = seq.pop(0) if len(seq) > 1 else seq[0]
        return gb, 60

    mod.leg = fake_leg
    mod.free_gb = fake_gb
    if hold_s is not None:
        mod.HOLD_S = hold_s
    rc = mod.main()
    return rc, calls, held, mod.OUT.read_text(encoding="utf-8")


# --- run 1: the window holds through all seven legs ---------------------------------
# Leg A asks for one confirming read, legs B..G ask for the two-read streak; ramafter reads once per finished leg.
steady = [3.00] * 20
m1 = load("smoke2-hold.log", "smoke2-hold.lock")
m1.HOLD_S = 5                        # never reached on a steady host; a bug would fail in seconds, not 25 minutes
rc1, calls1, held1, log1 = run(m1, steady)
names1 = [c[0] for c in calls1]
mk1 = sorted(set(re.findall(r"^leg([A-G])_exit=0$", log1, re.M)))
notes.append("hold: rc=%d legs=%s markers=%s lock held=%s released=%s"
             % (rc1, "".join(names1), "".join(mk1), all(held1) and len(held1) == 7, not m1.LOCK.exists()))
if rc1 != 0:
    bad.append("steady window: main returned %d, want 0" % rc1)
if names1 != list("ABCDEFG"):
    bad.append("steady window: legs called %s, not A..G" % names1)
if mk1 != list("ABCDEFG"):
    bad.append("steady window: %d/7 exit markers in the log" % len(mk1))
if "VERDICT: SC33 HEAVY GATES PASS" not in log1:
    bad.append("steady window: no passing chain verdict, so the floors were not all reached")
if len(re.findall(r"^rambefore [A-G] ", log1, re.M)) < 7:
    bad.append("steady window: a leg started without a fresh reading of the window being logged")
if len(re.findall(r"^ramafter [A-G] ", log1, re.M)) != 7:
    bad.append("steady window: not every leg recorded the memory state it returned into")
for line in ('rollup B: passed 172 failed - skipped 3', 'floor B: passed 172 floor 170 -> OK',
             'floor F: tests 69 floor 69 -> OK', 'floor G: tests 2289 floor 2289 -> OK'):
    if line not in log1:
        bad.append("steady window: the log holds no %r" % line)
for n, cmd, cwd, env, to in calls1:
    if n in "ABCD" and not env.get("PYTHONPATH", "").endswith("src"):
        bad.append("leg %s has no src PYTHONPATH" % n)
    if n in "ABCD" and (len(env.get("PATH", "")) < 20 or not env.get("SYSTEMROOT")):
        bad.append("leg %s has no usable PATH/SYSTEMROOT" % n)
    if n == "G" and to != 3600:
        bad.append("leg G lost its timeout (got %r)" % to)
# The pre-window binary census is part of what this harness must keep: a lane that queues for hours should not spend its
# window discovering that CreateProcess cannot start a bare `npm`. Checked here as position and content, because the legs
# are stubbed in these runs; the real leg() behaviour is proven by prove-leg-binaries-sc33.py.
bl = [i for i, l in enumerate(log1.split("\n")) if l.startswith("leg binaries:")]
firstleg = [i for i, l in enumerate(log1.split("\n")) if l.startswith("--- leg A ")]
if not bl:
    bad.append("steady window: the census of the leg binaries is missing from the log, so a refusal would go unrecorded")
elif firstleg and bl[0] > firstleg[0]:
    bad.append("steady window: the binary census ran after leg A started, which is inside the window it is meant to protect")
elif "E=" not in log1.split("\n")[bl[0]] or ".CMD" not in log1.split("\n")[bl[0]].upper():
    bad.append("steady window: the census does not name resolved node binaries: %s" % log1.split("\n")[bl[0]][:90])
notes.append("stubbed ancestry: %s" % m1._stubbed)

# --- run 2: the window collapses before leg E --------------------------------------
# A..D consume the high readings (A: 1 confirming + 1 ramafter, B..D: 2 + 1 each), then E's first read is low.
collapsing = [3.00] * 11 + [0.90]
m2 = load("smoke2-lost.log", "smoke2-lost.lock")
rc2, calls2, held2, log2 = run(m2, collapsing, hold_s=2)   # the low reading is sticky, so the guard gives up in 2 s
names2 = [c[0] for c in calls2]
mk2 = sorted(set(re.findall(r"^leg([A-G])_exit=0$", log2, re.M)))
lost_line = [l for l in log2.split("\n") if l.startswith("ENV_WINDOW_LOST")]
fin, why, term = m2.classify(log2)
notes.append("lost: rc=%d legs=%s markers=%s verdict=%r classify=%s"
             % (rc2, "".join(names2), "".join(mk2), (term or "")[:44], why[:60]))
if rc2 != 5:
    bad.append("lost window: main returned %d, want 5 (the dedicated environment-stop code)" % rc2)
if names2 != list("ABCD"):
    bad.append("lost window: legs called %s; E must not start on a collapsed host" % names2)
if mk2 != list("ABCD"):
    bad.append("lost window: markers %s, want exactly the four legs that ran" % mk2)
if "VERDICT: SC33 HEAVY GATES INCOMPLETE: the RAM window was lost before leg E" not in log2:
    bad.append("lost window: no INCOMPLETE chain verdict, so a reader could take this for a red or a pass")
if not lost_line or "legs ABCD ran" not in lost_line[0] or "may be read as a product red" not in lost_line[0]:
    bad.append("lost window: the ENV_WINDOW_LOST line does not name which legs ran: %s" % lost_line[:1])
if m2.LOCK.exists():
    bad.append("lost window: the environment stop left the queue lock behind, which would block every later lane")
if fin:
    bad.append("lost window: classify() calls this lane finished — the next arm would steal a window on a half-tree")
if "window collapsed" not in why:
    bad.append("lost window: classify() calls the stop something other than an environment stop (%s)" % why[:70])
# The control that the whole guard exists for: a red leg with RAM still standing must still read as RED, not INCOMPLETE.
red_log = "".join("leg%s_exit=0\n" % k for k in "ABCDEFG") + "VERDICT: SC33 HEAVY GATES RED: G\n"
rf, rwhy, _ = m2.classify(red_log)
notes.append("control: a finished chain with a red leg -> finished=%s (%s)" % (rf, rwhy[:44]))
if rf or "reported RED" not in rwhy:
    bad.append("control: a genuine product red was misread as an environment stop")

# --- run 4: a leg whose program will not resolve stops the chain BEFORE the window --
# The negative control for the census above: without it the check only proves the line is printed. `npx` is answered as
# if the shim were absent, which is exactly the state that cost #2480's carried9 its window.
m4 = load("smoke2-nobin.log", "smoke2-nobin.lock")
real_resolve = m4.resolve
m4.resolve = lambda cmd: None if str(cmd[0]) in ("npx", "npm") else real_resolve(cmd)
rc4, calls4, _h4, log4 = run(m4, steady, hold_s=None)
notes.append("nobin census: rc=%d legs started=%s window opened=%s"
             % (rc4, "".join(c[0] for c in calls4), "WINDOW_OPEN" in log4))
if rc4 != 2:
    bad.append("nobin census: main returned %d, want 2 (a program this spawn cannot start is a refusal, not a red)" % rc4)
if calls4:
    bad.append("nobin census: %d legs ran after an unresolvable program, so the window was spent anyway" % len(calls4))
if "WINDOW_OPEN" in log4:
    bad.append("nobin census: the log opened a window despite the refusal, which is the outcome the guard exists to prevent")
if "ABORT legs" not in log4 or "no window was taken" not in log4:
    bad.append("nobin census: the refusal does not name the legs or state that no window was taken")
if m4.LOCK.exists():
    bad.append("nobin census: the refusal left the queue lock behind")

# --- control: a lane that is already holding the lock stops this one before any leg --
m2.LOCK.write_text("planted by the smoke harness\n", encoding="utf-8", newline="\n")
rc3, calls3, _h3, log3 = run(m2, steady, hold_s=None)
notes.append("held lock: rc=%d legs started=%d" % (rc3, len(calls3)))
if rc3 != 2 or calls3 or "ABORT lock held" not in log3:
    bad.append("held lock: rc %d with %d legs; the second arm must refuse before anything runs" % (rc3, len(calls3)))
m2.LOCK.unlink(missing_ok=True)

print("hold: %d lines, rambefore %d, ramafter %d, heads %s"
      % (len(log1.split("\n")), len(re.findall(r"^rambefore ", log1, re.M)),
         len(re.findall(r"^ramafter ", log1, re.M)),
         [l[:40] for l in log1.split("\n") if l.startswith("head ")][-1:]))
print("lost: %d lines, rambefore %d, ENV lines %d"
      % (len(log2.split("\n")), len(re.findall(r"^rambefore ", log2, re.M)), len(lost_line)))
for n in notes:
    print("  . %s" % n)
for tag, lg in (("hold", log1), ("lost", log2)):
    if "ABORT" in lg:
        print("%s log head: %s" % (tag, " | ".join(lg.split(chr(10))[:8])[:400]))
print("SMOKE2 %s" % ("PASS — both window states produce the log the ledger needs" if not bad
                     else "FAIL: " + "; ".join(bad)))
raise SystemExit(1 if bad else 0)
