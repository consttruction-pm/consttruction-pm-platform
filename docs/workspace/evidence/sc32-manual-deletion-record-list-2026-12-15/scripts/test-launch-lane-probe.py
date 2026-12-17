"""Exercise the launcher's inconclusive branch without arming a second RAM gate.

The real `launch-carried.ps1` spawns the real runner, so it cannot be tested by running it while another chain queues —
that would arm a second gate, which is the one thing this host cannot survive. This file builds a copy whose *only*
difference is the runner path, pointed at a stub that sleeps and never writes a chain log. That reproduces carried10's
shape exactly: the child is alive, the stdout file exists (cmd.exe creates it at the redirect), and the log does not
appear within the probe window. The copy must therefore print ABORT-INCONCLUSIVE, name the live pid, and exit 3 rather
than telling the operator to launch again.

A control closes the other side: with the same stub writing a log, the copy must reach LAUNCHED.

Run: py -X utf8 test-launch-inconclusive.py
"""
import pathlib
import re
import subprocess
import sys
import time

# Its output is parked as committed evidence beside the launcher it tests; a redirected print() on Windows writes CRLF
# and the staging tool refuses a CR-carrying source, so the record is LF from the start.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(newline="\n")

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
SRC = (LANE / "launch-carried.ps1").read_text(encoding="utf-8")
PYEXE = r"C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe"

STUB_SILENT = LANE / "stub-chain-silent.py"
STUB_LOGGING = LANE / "stub-chain-logging.py"
STUB_SILENT.write_text("import sys, time\nsys.stdout.write('stub alive\\n')\ntime.sleep(140)\n",
                       encoding="utf-8", newline="\n")
STUB_LOGGING.write_text("import sys, time\nopen(sys.argv[1], 'a', encoding='utf-8').write("
                        "'2026-12-16T14:40:00Z WAIT free=1.20GB load=88%% floor=2.66 streak=0\\n')\ntime.sleep(90)\n",
                        encoding="utf-8", newline="\n")

results = []


def run_case(label, stub, write_log):
    name = "launchtest-%s" % label
    text = SRC.replace('$runner = Join-Path $dir "run-gates-2480-carried3.py"',
                        '$runner = Join-Path $dir "%s"' % stub.name)
    if text == SRC:
        raise SystemExit("ABORT the launcher's runner line changed shape; the test copy would not be a copy")
    # The copy must not spawn a second chain into the live carried10 queue, so its rival census is narrowed to its own
    # test name. The census itself is proven separately, unmodified, against the live carried10 chain.
    old_rival = '$_.CommandLine -match "run-gates-2480-carried|run-gates-sc33|sc33-prebuild"'
    if text.count(old_rival) != 1:
        raise SystemExit("ABORT the rival census line is not the one line the test expects to narrow")
    text = text.replace(old_rival, '$_.CommandLine -match "gates-2480-%s\\.log"' % name)
    if "run-gates-2480-carried3.py" in text.replace('$runner = Join-Path $dir "%s"' % stub.name, ""):
        raise SystemExit("ABORT some other line still names the real runner")
    ps1 = LANE / ("launch-carried-%s.ps1" % name)
    ps1.write_text(text, encoding="utf-8", newline="\n")
    for junk in (LANE / ("gates-2480-" + name + ".log"), LANE / ("nohup-" + name + ".out"),
                 LANE / ("launch-" + name + ".cmd")):
        if junk.exists():
            junk.unlink()
    if write_log:
        # The batch passes the log path as argv[1], and the stub writes it, so the success branch needs no fudge.
        pass
    t0 = time.time()
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1),
                        "-Name", name], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=600)
    out = (r.stdout or "") + (r.stderr or "")
    # whatever the branch decided, the stub must not outlive the test
    for pid in re.findall(r"pid=(\d+)", out) + re.findall(r"IS alive \(pid (\d+)\)", out):
        subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
    return out.strip(), r.returncode, time.time() - t0


out, rc, dur = run_case("silent", STUB_SILENT, False)
print("=== silent stub (no chain log) after %0.0fs, exit %d\n%s" % (dur, rc, out))
ok1 = "ABORT-INCONCLUSIVE" in out and rc == 3 and "Do NOT launch another name" in out
print("check inconclusive branch: %s" % "OK" if ok1 else "check inconclusive branch: FAIL")

out2, rc2, dur2 = run_case("logging", STUB_LOGGING, True)
print("=== logging stub after %0.0fs, exit %d\n%s" % (dur2, rc2, out2))
ok2 = "LAUNCHED" in out2 and rc2 == 0 and "ABORT" not in out2
print("check success branch: %s" % ("OK" if ok2 else "FAIL"))

for junk in (STUB_SILENT, STUB_LOGGING):
    if junk.exists():
        junk.unlink()

# Leave nothing behind: the test's own files are removed by name (never by glob), and a stub python that outlived its
# launcher would hold a queue lock nobody owns.
for label in ("silent", "logging"):
    for nm in ("gates-2480-launchtest-%s.log" % label, "nohup-launchtest-%s.out" % label,
               "launch-launchtest-%s.cmd" % label, "launch-carried-launchtest-%s.ps1" % label):
        p = LANE / nm
        if p.exists():
            p.unlink()
            print("removed test artifact", nm)
left = subprocess.run(["powershell", "-NoProfile", "-Command",
                       "@(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and "
                       "$_.CommandLine -match 'launchtest' } | ForEach-Object { [string]$_.ProcessId })"],
                      capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
nums = re.findall(r"\d+", left)
for pid in nums:
    subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
print("stub pythons left after cleanup: %s" % (nums or "none"))
if nums:
    print("NOTE cleanup killed %s" % ",".join(nums))
print("VERDICT: %s" % ("LAUNCHER PROBE BRANCHES PROVEN" if ok1 and ok2 else "LAUNCHER PROBE NOT PROVEN"))
sys.exit(0 if (ok1 and ok2) else 1)
