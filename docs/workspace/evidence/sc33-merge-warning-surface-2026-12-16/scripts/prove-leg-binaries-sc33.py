"""Prove that every SC-33 leg names a program CreateProcess can start, and that a leg which cannot say so is read as unfinished.

Why this exists: `run-gates-sc33.py` was copied forward from the shape that #2480's `carried9` learned in a live window —
legs A-D green, then `FileNotFoundError: [WinError 2]` at leg E. The chain is spawned detached through
`Win32_Process Create`, which is CreateProcess, and CreateProcess does no PATHEXT search, so a bare `npm` is not an
executable however much the shell disagrees. The runner already had a census proving `npm` existed *somewhere*; that
census could not see the invocation. This probe closes the same hole on this lane before it ever takes a window.

What it checks, in order: the static shape of the fix (resolution happens inside `leg`, a leg that cannot resolve writes
no `legX_exit=` marker, the binary census runs before the window is waited for, and an unresolvable leg reads INCOMPLETE
rather than RED), then the behaviour of the real functions — `resolve`, `leg`, and `classify` — against planted inputs,
then three mutants of the source to prove those static checks can actually convict rather than merely agree.

Nothing here opens a RAM window, reads memory, takes the gates lock, or touches a sibling process. The module is imported
with a cleared argv so it does not adopt a caller's output path, and its `emit` target is re-pointed to a probe-owned
file before any leg is called: a probe that writes into the live lane's log would leave a fake run behind.

Run: py -X utf8 prove-leg-binaries-sc33.py
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys

HERE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
TARGET = HERE / "run-gates-sc33.py"
RECORD = HERE / "leg-binaries-sc33-probe.txt"
LANE_SCRATCH = HERE / "leg-binaries-probe.lane"
SRC = TARGET.read_text(encoding="utf-8")

rows = []
bad = 0


def check(name, ok, detail=""):
    global bad
    row = "  %-9s %-52s %s" % ("ok" if ok else "PROBLEM", name, detail)
    rows.append(row)
    print(row, flush=True)      # the transcript must read like the record, or a parked stdout proves nothing
    if not ok:
        bad += 1
    return not ok


# ---------------------------------------------------------------- static shape
def leg_body(text):
    m = re.search(r"^def leg\(.*?(?=^def |\Z)", text, re.M | re.S)
    return m.group(0) if m else ""


def main_body(text):
    m = re.search(r"^def main\(.*?(?=^if __name__|\Z)", text, re.M | re.S)
    return m.group(0) if m else ""


lb = leg_body(SRC)
mb = main_body(SRC)

check("module defines resolve()", bool(re.search(r"^def resolve\(cmd\):", SRC, re.M)),
      "the leg programs must be resolved, not trusted")
check("resolve is absolute-path aware", "os.path.isfile" in (SRC.split("def resolve(cmd):")[1].split("\n\n\ndef ")[0])
      and "shutil.which" in SRC.split("def resolve(cmd):")[1].split("\n\n\ndef ")[0])
check("leg resolves before running", "prog = resolve(cmd)" in lb and lb.index("prog = resolve(cmd)") < lb.index("subprocess.run("))
check("leg passes the resolved path", "subprocess.run([prog]" in lb,
      "the bare cmd[0] would reintroduce the WinError 2 shape")
check("unresolvable leg says NOBIN", 'leg%s_NOBIN' in lb)
_refusal = lb.split('leg%s_NOBIN', 1)[1].split('emit("--- leg', 1)[0] if 'leg%s_NOBIN' in lb else "<absent>"
check("NOBIN branch emits NO exit marker", "leg%s_exit=" not in _refusal,
      "the branch between the refusal line and its return carries: %r" % _refusal.strip()[:70])
check("NOBIN returns None rc", bool(re.search(r"return None, \"\"", lb)))
check("start line names the resolved path", '" ".join([prog] + [str(c) for c in cmd[1:]])' in lb,
      "a log that says `npm test` is not replayable on another PATH")

progs_at = mb.find('progs = {"A": str(PY)')
window_at = mb.find("f = wait_window()")
def follows(text, first, second):
    """True when `second` is the next statement after `first`, tolerating whatever tail the emitted line still has."""
    return re.search(re.escape(first) + r".{0,160}?\n\s*" + re.escape(second), text, re.S) is not None


check("binary census exists in main", progs_at != -1)
check("census runs BEFORE the window", -1 < progs_at < window_at,
      "census at %d, wait_window at %d" % (progs_at, window_at))
check("census refusal returns rc 2", follows(mb, "ABORT legs %s name a program this PATH cannot resolve", "return 2"))
check("refusal is before WINDOW_OPEN", mb.find("no window was taken") < mb.find('WINDOW_OPEN'))
check("census is before the PREFLIGHT return", -1 < progs_at < mb.find("if PREFLIGHT:"))
nobin_at = mb.find("INCOMPLETE — legs %s never started")
pass_at = mb.find('"SC33 HEAVY GATES PASS"')
check("NOBIN verdict exists", nobin_at != -1)
check("NOBIN verdict precedes PASS/RED", -1 < nobin_at < pass_at)
check("None rc is not counted as red", "rc not in (0, None)" in mb and "if rc != 0]" not in mb)
check("floors skip legs that never ran", mb.count("not measured, that leg never started") >= 2)
check("NOBIN verdict returns its own rc", follows(mb, "INCOMPLETE — legs %s never started", "return 7"))
check("classify docstring states the marker rule", "legX_NOBIN" in SRC)
check("source is LF-clean", TARGET.read_bytes().count(b"\r") == 0)
try:
    compile(SRC, str(TARGET), "exec")
    check("source compiles", True)
except SyntaxError as e:
    check("source compiles", False, "line %s: %s" % (e.lineno, e.msg))

# ---------------------------------------------------------------- behaviour
argv_keep = list(sys.argv)
sys.argv = [sys.argv[0]]
import importlib.util
spec = importlib.util.spec_from_file_location("rg33", str(TARGET))
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)
sys.argv = argv_keep
M.OUT = LANE_SCRATCH                      # probe-owned identity; never the live lane's log
M.log_lines.clear()

check("resolve finds npm on this host", bool(M.resolve(["npm"])) and os.path.isfile(M.resolve(["npm"])),
      str(M.resolve(["npm"])))
check("resolve finds npx on this host", bool(M.resolve(["npx"])) and os.path.isfile(M.resolve(["npx"])),
      str(M.resolve(["npx"])))
check("resolve says None for a stranger", M.resolve(["zq-no-such-tool-xyz"]) is None)
check("resolve says None for a missing absolute path", M.resolve([str(HERE / "no-such-file-xyz.py")]) is None)

rc_n, out_n = M.leg("Z", ["zq-no-such-tool-xyz"], HERE)
check("leg with no binary returns rc None", rc_n is None, "rc=%r" % (rc_n,))
check("NOBIN leg emits no exit marker", not any("legZ_exit=" in l for l in M.log_lines),
      "markers seen: %d" % sum(1 for l in M.log_lines if "legZ_exit=" in l))
check("NOBIN leg emits the reason", any(l.startswith("legZ_NOBIN") for l in M.log_lines))

M.log_lines.clear()
rc_g, out_g = M.leg("Z", [sys.executable, "-c", "print('tests 3\\nfail 0')"], HERE)
check("leg with a resolvable program runs", rc_g == 0, "rc=%r" % (rc_g,))
check("resolvable leg writes its marker", "legZ_exit=0" in out_g or any("legZ_exit=0" in l for l in M.log_lines))
start_line = [l for l in M.log_lines if l.startswith("--- leg Z")][-1]
check("start line names the absolute program", sys.executable.lower() in start_line.lower(), start_line[:110])

# every program the shipped plan names has to be resolvable, or the census is decorative
plan_names = re.findall(r'leg\("([A-G])", \[([A-Za-z_"]+)', mb)
seen = []
for letter, first in plan_names:
    nm = first.strip('"')
    prog = str(M.PY) if nm == "PY" else shutil.which(nm)
    seen.append("%s=%s" % (letter, "PY" if nm == "PY" else (prog or "MISSING")))
    check("plan leg %s resolves" % letter, bool(prog) and os.path.isfile(prog), nm)
print("  plan legs: %s" % ", ".join(seen))

# classify must refuse a NOBIN lane and accept a finished one; the accept case is what stops this check being vacuous
good = "\n".join(["VERDICT: FINAL GATES PASS"] + ["leg%s_exit=0" % k for k in "ABCDEFG"]
                 + ["VERDICT: SC33 HEAVY GATES PASS"]) + "\n"
nobin_log = "\n".join(["leg%s_exit=0" % k for k in "ABCD"] + ["legE_NOBIN npm is not resolvable on this PATH",
                  "legF_exit=0", "legG_NOBIN npm is not resolvable on this PATH",
                  "VERDICT: SC33 HEAVY GATES INCOMPLETE — legs E,G never started"]) + "\n"
env_log = "ENV_WINDOW_LOST before F\nVERDICT: SC33 HEAVY GATES INCOMPLETE: the RAM window was lost before leg F\n"
released, why, last = M.classify(good)
check("classify releases a seven-marker PASS", released, why)
released_n, why_n, _ = M.classify(nobin_log)
check("classify refuses a NOBIN lane", not released_n, why_n[:70])
released_e, why_e, _ = M.classify(env_log)
check("classify still refuses an environment stop", not released_e, why_e[:70])
if LANE_SCRATCH.exists():
    LANE_SCRATCH.unlink()
check("probe left no lane log behind", not LANE_SCRATCH.exists())

# ---------------------------------------------------------------- mutants
MUTANTS = {
    "NOBIN dressed as a red": lambda t: t.replace('emit("leg%s_NOBIN %s is not resolvable on this PATH, so this leg never started" % (name, cmd[0]))\n        return None, ""',
                                                   'emit("leg%s_NOBIN %s is not resolvable" % (name, cmd[0]))\n        emit("leg%s_exit=127" % name)\n        return 127, ""'),
    "census after the wait": lambda t: t.replace('    progs = {"A": str(PY)', '\n    f = wait_window()\n    progs = {"A": str(PY)'),
    "None counted as red": lambda t: t.replace("red = [k for k, (rc, _o) in results.items() if rc not in (0, None)]",
                                               "red = [k for k, (rc, _o) in results.items() if rc != 0]"),
}
print("== mutants (each must be convicted by the static checks above)")
for label, fn in MUTANTS.items():
    mt = fn(SRC)
    if mt == SRC:
        check("mutant %s actually changed the text" % label, False, "the splice matched nothing, so it proves nothing")
        continue
    lbm, mbm = leg_body(mt), main_body(mt)
    convicts = []
    if "leg%s_exit=" in lbm.split('leg%s_NOBIN', 1)[1].split('emit("--- leg', 1)[0]:
        convicts.append("the refusal branch emits an exit marker, so a leg that never started reads as a number")
    if not (-1 < mbm.find('progs = {"A": str(PY)') < mbm.find("f = wait_window()")):
        convicts.append("census no longer precedes the window")
    if "rc not in (0, None)" not in mbm:
        convicts.append("a leg that never started is counted as red")
    check("mutant convicted: %s" % label, bool(convicts), "; ".join(convicts) or "NOTHING in the check set noticed")

print("\nchecks: %d, problems: %d" % (len(rows), bad))
lines = ["Leg-binary proof for run-gates-sc33.py, worktree-independent (no RAM window taken).",
         "Target: %s (%d B, CR %d)." % (TARGET.name, len(TARGET.read_bytes()), TARGET.read_bytes().count(b"\r")),
         "Why: #2480's carried9 lost a live window to `FileNotFoundError: [WinError 2]` on a bare `npm`; CreateProcess does",
         "no PATHEXT search, so a leg must be handed the resolved program path and a leg that cannot resolve one must read",
         "as unfinished rather than as a product red.", ""]
lines += rows
lines.append("")
lines.append("mutant controls: %d planted, each required to be convicted by the same check set." % len(MUTANTS))
lines.append("problems: %d" % bad)
lines.append("VERDICT: %s" % ("LEG BINARIES RESOLVE AND A NOBIN LEG READS UNFINISHED" if bad == 0
                              else "LEG BINARY GUARD NEEDS REPAIR"))
RECORD.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
rb = RECORD.read_bytes()
print("WROTE %s (%d B, CR %d, lines %d)" % (RECORD.name, len(rb), rb.count(b"\r"), rb.count(b"\n")))
print("VERDICT: %s" % ("LEG BINARIES RESOLVE AND A NOBIN LEG READS UNFINISHED" if bad == 0
                       else "LEG BINARY GUARD NEEDS REPAIR"))
sys.exit(1 if bad else 0)
