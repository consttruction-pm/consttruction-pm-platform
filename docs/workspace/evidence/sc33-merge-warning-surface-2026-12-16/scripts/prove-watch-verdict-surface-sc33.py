"""Prove that what the S15 witness lane exits with is the classifier's judgement, not node's habit.

The decision this file settles: `sc33-watch.py` used to end on `sys.exit(rc)`, the probe's own code. That is the weakest
number available — the probe has historically printed a failure row and exited 0, and a browser that dies under memory
pressure exits with whatever its top-level handler decided. The unit already owns `classify-sc33-e2e.py` as the single
source of truth for what a run means, and `stage-sc33-evidence.py` refuses anything but `PASS` from it hours after the
window closes. So the lane now passes `--probe-rc` and adopts the `EXIT_CODE` that file's table returns.

Measured from outside, on purpose: six planted lane folders (each in the `--live` shape the classifier expects:
`<root>/sc33-witness-build/{sc33-probe.log, sc33-watch.log, projects-scenario-evidence.json}`) run through the real CLI
as a subprocess, so the assertion covers the flags, the printed contract, and the process exit code the watcher reads —
not just the Python function. Two directions are asserted, because either one alone is passable by accident: a run that
proved nothing may never return 0, and a run that did prove the warning surface must not be punished for it. The last
case checks the plain invocation is undisturbed, since other callers read only the verdict line.

Run: py -X utf8 prove-watch-verdict-surface-sc33.py
"""
import json
import pathlib
import re
import subprocess
import sys

SCRIPTS = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33\docs\workspace\evidence"
                       r"\sc33-merge-warning-surface-2026-12-16\scripts")
CLF = SCRIPTS / "classify-sc33-e2e.py"
SCR = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe\verdict-scratch")
SCR.mkdir(parents=True, exist_ok=True)

SEVEN = "".join("  PASS S%d. ok\n" % i for i in range(1, 8))
GOOD = {"gitHead": "a" * 40, "scenarios": [{"id": "S15", "status": "pass"}],
        "screenshots": ["s15-warnings-in-english", "s15-warnings-in-persian"]}
LOW_WATCH = "".join("2026-12-16T12:%02d:00Z WAIT free=1.40GB load=80%% floor=2.66 streak=0\n" % i for i in range(15))

CASES = [
    # (folder, verdict, probe rc, adopted code, e2e log, watch log, evidence json or None)
    ("pass-clean", "PASS", 0, 0, SEVEN + "  PASS S15. warnings witnessed\n\nALL SCENARIOS PASSED\n",
     "2026-12-16T12:00:00Z WINDOW_OPEN free=2.70GB after 900s\n", GOOD),
    # PASS keeps the probe's code: the lane reports the conflict, the table does not bury it.
    ("pass-but-probe-nonzero", "PASS", 7, 7, SEVEN + "  PASS S15.\n\nALL SCENARIOS PASSED\n", "", GOOD),
    # The inversion the whole package exists to close: a red that exited 0 must not leave 0 behind.
    ("product-red-exited-zero", "PRODUCT RED", 0, 1,
     SEVEN + "  FAIL S15. expected 3 warnings, got 0\nE2E FAILED: expected 3 warnings, got 0\n",
     "2026-12-16T12:00:00Z WINDOW_OPEN free=2.90GB after 400s\n", None),
    ("environment-stop", "ENVIRONMENT STOP", 1, 10,
     "  PASS S1. ok\n--- S15 open the preview\nE2E FAILED: Target page, context or browser has been closed\n",
     LOW_WATCH, None),
    ("incomplete-mid-run", "INCOMPLETE", 0, 10, "  PASS S1. ok\n  PASS S2. ok\n--- S3 open the preview\n",
     LOW_WATCH, None),
]

results = []
for folder, want_v, prc, want_code, e2e, watch, data in CASES:
    lane = SCR / folder / "sc33-witness-build"
    lane.mkdir(parents=True, exist_ok=True)
    (lane / "sc33-probe.log").write_text(e2e, encoding="utf-8", newline="\n")
    (lane / "sc33-watch.log").write_text(watch, encoding="utf-8", newline="\n")
    (lane / "projects-scenario-evidence.json").write_text(
        json.dumps(data) if data else "{ this is not json", encoding="utf-8", newline="\n")
    if not data:
        (lane / "projects-scenario-evidence.json").unlink()
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(CLF), "--live", str(SCR / folder),
                        "--probe-rc", str(prc), "--exit-code"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    v = re.findall(r"^VERDICT: (\S.*)$", r.stdout or "", re.M)
    c = re.findall(r"^EXIT_CODE (\d+) ", r.stdout or "", re.M)
    checks = [("verdict line printed", bool(v), ""),
              ("verdict is %s" % want_v, bool(v) and v[-1] == want_v, v[-1] if v else "(none)"),
              ("EXIT_CODE line printed", bool(c), ""),
              ("EXIT_CODE is %d" % want_code, bool(c) and int(c[-1]) == want_code, c[-1] if c else "(none)"),
              ("process exits %d" % want_code, r.returncode == want_code, "rc=%d" % r.returncode),
              ("reasons accompany it", bool(re.findall(r"^  - \S", r.stdout or "", re.M)), "")]
    bad = [x[0] for x in checks if not x[1]]
    results.append((folder, "OK" if not bad else "FAIL",
                    "; ".join("%s=%s" % (x[0], "y" if x[1] else "n(%s)" % x[2]) for x in checks)))
    for b in bad:
        print("  ! %s: %s | stdout tail %r" % (folder, b, (r.stdout or "")[-120:]))

# The sixth state is the absence of all three files: a lane that never opened a browser has nothing to grade.
empty = SCR / "no-lane" / "sc33-witness-build"
empty.mkdir(parents=True, exist_ok=True)
r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(CLF), "--live", str(SCR / "no-lane"), "--exit-code"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
checks = [("verdict NOT RUN", "VERDICT: NOT RUN" in (r.stdout or ""), ""),
          ("exits 11", r.returncode == 11, "rc=%d" % r.returncode)]
results.append(("no-lane", "OK" if all(c[1] for c in checks) else "FAIL",
                "; ".join("%s=%s" % (c[0], "y" if c[1] else "n(%s)" % c[2]) for c in checks)))

# And the shape the other callers already depend on must be unchanged: no flags, verdict line only, 0 for PASS.
r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(CLF), "--live", str(SCR / "pass-clean")],
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
plain_pass = r.returncode == 0 and "VERDICT: PASS" in (r.stdout or "") and "EXIT_CODE" in (r.stdout or "")
r2 = subprocess.run([sys.executable, "-X", "utf8", "-B", str(CLF), "--live", str(SCR / "product-red-exited-zero")],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
plain_red = r2.returncode == 1 and "VERDICT: PRODUCT RED" in (r2.stdout or "")
results.append(("plain-invocation", "OK" if plain_pass and plain_red else "FAIL",
               "pass exits 0=%s, red exits 1=%s" % (plain_pass, plain_red)))

print("\n%-26s %-5s %s" % ("planted state", "verdict", "checks"))
for n, v, d in results:
    print("%-26s %-5s %s" % (n, v, d))
ok = all(v == "OK" for _n, v, _d in results)
print("\nVERDICT: %s" % ("WITNESS EXIT CODE IS THE CLASSIFIER'S" if ok else "WITNESS EXIT CODE NOT PROVEN"))
sys.exit(0 if ok else 1)
