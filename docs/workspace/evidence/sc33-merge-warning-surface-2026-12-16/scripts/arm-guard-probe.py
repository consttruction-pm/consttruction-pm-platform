"""SC-33 — prove the arm script's order guard from its committed text, across the states a queue actually leaves behind.

The guard is three lines of PowerShell inside a script that otherwise arms heavy legs, so it cannot be exercised by
running the script. Instead this extracts the committed block by its own markers — the test runs the text that ships, not
a transcription of it — and drives it over planted log directories:

  S1 no carried log at all                -> refuse (the old version skipped the guard when its pinned file was absent)
  S2 newest log has no terminal line      -> refuse
  S3 newest log ends in CEILING           -> refuse (a ceiling is the lane still running, not a verdict)
  S4 newest-by-mtime ends VERDICT: PASS   -> release, and it must name carried5 rather than the older carried4
  S5 newest log ends in a RED verdict     -> refuse
  S6 a stale PASS behind a fresh CEILING  -> refuse
  S7 inner gate PASS with four legs run   -> refuse (this is what a live queue looks like, and the old guard released on it)
  S8 chain PASS after six leg lines       -> refuse (a verdict cannot stand in for a leg that printed nothing)

Each case runs `powershell -File` on the extracted block and checks the exit code and the line it prints.
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import time

ARM = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33\docs\workspace\evidence"
                   r"\sc33-merge-warning-surface-2026-12-16\scripts\arm-sc33.ps1")
src = ARM.read_text(encoding="utf-8").split("\n")
start = [i for i, l in enumerate(src) if l.startswith("$seqDir = ")]
red_start = [i for i, l in enumerate(src) if l.startswith('if ($lastLine -notmatch')]
if len(start) != 1 or len(red_start) != 1:
    raise SystemExit("guard markers found %d/%d times" % (len(start), len(red_start)))
end = next(i for i in range(red_start[0], len(src)) if src[i] == "}")
block = "\n".join(src[start[0]:end + 1])
if "$prior[0].FullName" not in block or "carried*" not in block:
    raise SystemExit("the extracted block is not the newest-by-mtime guard")
print("extracted the committed guard block: %d lines" % len(block.split("\n")))

SEVEN = "".join("leg%s_exit=0\n" % k for k in "ABCDEFG")
SIX = "".join("leg%s_exit=0\n" % k for k in "ABCDEF")
CASES = [
    ("S1 no carried log", [], None, 1),
    ("S2 no terminal line", [("gates-2480-carried4.log", "2026-12-16T03:00Z WAIT free=1.2GB\n")], None, 1),
    ("S3 ceiling only", [("gates-2480-carried4.log", "CEILING reached without a window\n")], None, 1),
    ("S4 newest passes", [("gates-2480-carried4.log", SEVEN + "VERDICT: CARRIED GATES RED: B\n"),
                          ("gates-2480-carried5.log", SEVEN + "VERDICT: CARRIED GATES PASS\n")], "carried5", 0),
    ("S5 red verdict", [("gates-2480-carried5.log", SEVEN + "VERDICT: CARRIED GATES RED: F\n")], None, 1),
    # The shape this host actually produced: an older lane passed into the file, then the relaunched lane hit its
    # ceiling. A guard that reads the newest must refuse here; a guard that greps the folder for any PASS would release.
    ("S6 stale pass behind a ceiling", [("gates-2480-carried4.log", "VERDICT: CARRIED GATES PASS\n"),
                                        ("gates-2480-carried5.log", "CEILING reached without a window of 2.66 GB free\n")],
     "carried5", 1),
    # The state a live queue really produces: leg A's own static gate prints a PASS verdict near the top of the chain
    # log, then the chain keeps running. The guard before this fix read that line as the prior lane finishing.
    ("S7 inner pass mid-flight", [("gates-2480-carried5.log",
                                   "VERDICT: FINAL GATES PASS\n" + "".join("leg%s_exit=0\n" % k for k in "ABCD")
                                   + "--- leg E npm run typecheck start 2026-12-16T04:53:34Z\n")], "carried5", 1),
    ("S8 chain pass six legs", [("gates-2480-carried5.log", SIX + "VERDICT: CARRIED GATES PASS\n")], "carried5", 1),
]

work = pathlib.Path(tempfile.mkdtemp(prefix="arm-guard-"))
harness = work / "guard.ps1"
failures = []
for label, files, expect_named, expect_rc in CASES:
    d = work / label.replace(" ", "-")
    d.mkdir(parents=True, exist_ok=True)
    for n, (name, body) in enumerate(files):
        f = d / name
        f.write_text(body, encoding="utf-8")
        st = time.time() - 600 + n * 120          # mtime order is what the guard sorts on
        os.utime(f, (st, st))
    harness.write_text('$ErrorActionPreference = "Stop"\n$seqDir = "%s"\n%s\nWrite-Output "RELEASED"\nexit 0\n'
                       % (str(d), "\n".join(block.split("\n")[1:])), encoding="utf-8")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(harness)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "").strip().replace("\r", "")
    named = expect_named in out if expect_named else True
    print("%-22s rc=%d (want %d) | %s | names the newest: %s"
          % (label, r.returncode, expect_rc, out.replace("\n", " / ")[:110], named))
    if r.returncode != expect_rc:
        failures.append("%s: rc %d, want %d" % (label, r.returncode, expect_rc))
    if not named:
        failures.append("%s: the guard did not name %s" % (label, expect_named))
    if r.returncode != 0 and "RELEASED" in out:
        failures.append("%s: refused but printed RELEASED" % label)

print("\nfailures: %d %s" % (len(failures), failures if failures else ""))
print("VERDICT: %s" % ("ARM GUARD PROBE PASS" if not failures else "ARM GUARD PROBE FAIL"))
sys.exit(1 if failures else 0)
