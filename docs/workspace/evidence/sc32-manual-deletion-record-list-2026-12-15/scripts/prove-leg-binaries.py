"""Prove the carried-2480 runner can launch its own heavy legs in the environment a detached lane actually gets.

carried9 opened a window at 14:01:40Z, took legs A-D green, and died entering leg E on
`FileNotFoundError: [WinError 2] The system cannot find the file specified`. Legs A-D name an interpreter by absolute
path; legs E/F/G named `npm` and `npx`. On Windows a bare name reaches CreateProcess, which appends `.exe` and nothing
else — `npm` here is `npm.cmd`, so the call is not executable at all. That half is reproducible from any shell.

The half no shell can show is the PATH. The chain is spawned through `Win32_Process Create`, so its child is a child of
the WMI provider and inherits *that* environment, not the shell that asked for the launch. So this probe is also run
detached, through the launcher's own mechanism, and it decides between two shapes: resolve through PATH, or fall back to
the known Node install directory. Each leg is exercised with a cheap command (`npm --version`, `npx --no-install tsx
--version`) so the resolution is proven without spending the window on `tsc` or the client suite.

Run: python prove-leg-binaries-2480.py [label]      (label just names the output file)
"""
import importlib.util
import os
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).with_name("run-gates-2480-carried3.py")
WEB = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq\wt-2480\apps\web")
OUT = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq") / (
    "bin-probe-%s.txt" % (sys.argv[1] if len(sys.argv) > 1 else "local"))
lines = []


def say(s):
    lines.append(s)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(s, flush=True)


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

spec = importlib.util.spec_from_file_location("rgc", HERE)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

say("mode=%s pid=%s ppid_probe=parent=%s" % (sys.argv[1] if len(sys.argv) > 1 else "local", os.getpid(),
                                             "n/a"))
path = os.environ.get("PATH", "")
say("PATH entries=%d | nodejs in PATH: %s" % (len([p for p in path.split(os.pathsep) if p]),
                                              any("nodejs" in p.lower() for p in path.split(os.pathsep))))
say("which npm=%s | which npx=%s | which node=%s" % (mod.resolve(["npm"]), mod.resolve(["npx"]),
                                                    mod.resolve(["node"])))

# --- the control: the shipped call shape before the fix must fail the same way carried9 did.
control = "not-run"
try:
    subprocess.run(["npm", "--version"], cwd=str(WEB), capture_output=True, text=True, timeout=120)
    control = "bare name LAUNCHED (no WinError 2 here)"
except FileNotFoundError as e:
    control = "bare name raised FileNotFoundError winerror=%s" % getattr(e, "winerror", "?")
except Exception as e:
    control = "bare name raised %s" % type(e).__name__
say("control bare-npm: %s" % control)

# --- the fix: the runner's own `leg()` launches real cheap commands and writes its own markers.
scratch = OUT.with_suffix(".leglog")
mod.OUT = scratch
results = {}
for name, cmd in (("E", ["npm", "--version"]), ("F", ["npx", "--no-install", "tsx", "--version"]),
                  ("G", ["npm", "--version"]), ("X", ["npm-absent-for-test", "--version"])):
    results[name] = mod.leg(name, cmd, WEB, timeout=300)

leglog = scratch.read_text(encoding="utf-8", errors="replace") if scratch.is_file() else ""
checks = []


def tail_of(name):
    # `emit` writes "--- leg E <argv> start <ts>", so after the split each block begins with the bare letter.
    for blk in leglog.split("--- leg ")[1:]:
        if blk.startswith("%s " % name) or blk.startswith("%s_" % name):
            return blk
    return ""


ver = (tail_of("E").splitlines() or [""])[0]
say("leg E line: %s" % ver[:200])
say("leg E rc=%s out=%r" % (results["E"][0], results["E"][1].strip()[:60]))
say("leg F rc=%s out=%r" % (results["F"][0], results["F"][1].strip()[:80]))
say("leg X rc=%s (None means the leg reported it never started)" % (results["X"][0],))
checks.append(("npm resolves to a file", bool(mod.resolve(["npm"])) and os.path.isfile(mod.resolve(["npm"])), ""))
checks.append(("leg E exited 0", results["E"][0] == 0, "rc=%r out=%r" % (results["E"][0], results["E"][1][:80])))
checks.append(("leg E marker present", "legE_exit=0" in leglog, ""))
checks.append(("leg E command line names an absolute path", ".cmd" in ver.lower() or "nodejs" in ver.lower(), ver[:120]))
checks.append(("leg F exited 0", results["F"][0] == 0, "rc=%r out=%r" % (results["F"][0], results["F"][1][:120])))
checks.append(("leg F marker present", "legF_exit=0" in leglog, ""))
checks.append(("absent binary yields no exit marker", "legX_exit=" not in leglog, "marker would fake a finished leg"))
checks.append(("absent binary yields a NOBIN line", "legX_NOBIN" in leglog, ""))
checks.append(("bare-name control still fails", control.startswith("bare name raised FileNotFoundError"), control))

bad = [c[0] for c in checks if not c[1]]
for n, okd, why in checks:
    say("check %-45s %s %s" % (n, "OK" if okd else "FAIL", why if not okd else ""))

# --- stage 2: an unresolvable leg binary has to stop the chain *before* the queue, not after the window opens.
fresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fresh)
fresh.OUT = OUT.with_suffix(".census")
reached = []
fresh.resolve = lambda cmd: None if str(cmd[0]) in ("npm", "npx") else "/fake/bin"


def no_window():
    reached.append("wait_window")
    return 2.70


fresh.wait_window = no_window
rc2 = fresh.main()
clog = fresh.OUT.read_text(encoding="utf-8", errors="replace") if fresh.OUT.is_file() else ""
say("census stage rc=%s" % rc2)
say("census log tail: %s" % " /// ".join(clog.strip().splitlines()[-3:])[:400])
checks2 = [
    ("census line was written", "leg binaries:" in clog, clog[-200:]),
    ("census named the missing legs", "ABORT legs" in clog, ""),
    ("refused with rc 2 before queueing", rc2 == 2, "rc=%r" % rc2),
    ("no window was opened", not reached and "WINDOW_OPEN" not in clog, "reached=%s" % reached),
]
bad2 = [c[0] for c in checks2 if not c[1]]
for n, okd, why in checks2:
    say("check %-45s %s %s" % (n, "OK" if okd else "FAIL", why if not okd else ""))
bad = bad + bad2
say("VERDICT: %s" % ("LEG BINARIES RESOLVE DETACHED" if not bad else "LEG BINARIES NOT PROVEN: %s" % bad))
sys.exit(0 if not bad else 1)
