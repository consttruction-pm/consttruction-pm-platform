"""Execute sc33-prebuild.py's post-window path for real, against a fake web tree, and check the log it writes.

The selftest proves the pure classifier; this proves the *call sites* — the only way a defect like `%.2f GB % None`
or a forgotten `sys.exit` after a verdict can be caught, because both live on the code that runs after the window
opens. Nothing here spends the host's scarce window: the tree is a temp directory, `tsc.cmd`/`esbuild.cmd` are batch
fakes, the memory read is scripted (the 2.66 floor is never lowered, it is simply met by a number the harness chooses),
and the "watcher" is a script that writes one line. The committed text is read from the branch, mutated only in
temp copies, and every anchor is asserted to hit once.

Run: py -X utf8 smoke-sc33-prebuild.py
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

SRC = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33\docs\workspace\evidence"
                   r"\sc33-merge-warning-surface-2026-12-16\scripts\sc33-prebuild.py")
BASE = pathlib.Path(tempfile.mkdtemp(prefix="sc33-prebuild-smoke-"))
text = SRC.read_text(encoding="utf-8")

SWAP = [
    (r'GATES = Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-witness-build")',
     'GATES = Path(os.environ["SMOKE_GATES"])'),
    (r'WEB = Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33\apps\web")',
     'WEB = Path(os.environ["SMOKE_WEB"])'),
    ("POLL_S = 45", "POLL_S = 0"),
    ("CEILING_S = 600 * 60", 'CEILING_S = int(os.environ.get("SMOKE_CEILING", "20"))'),
    ("def free_gb():", "def _host_free_gb():"),
    ("def census():", "def _host_census():"),
]
for a, _b in SWAP:
    if text.count(a) != 1:
        print("ABORT anchor hit %d times: %r" % (text.count(a), a[:70]))
        sys.exit(1)
for a, b in SWAP:
    text = text.replace(a, b)

FAKE_READ = '''

_calls = [0]


def census():
    """Stubbed for speed: a real powershell census costs seconds and is not what these cases judge. The log still
    carries a non-empty census field on every READ/WAIT line, because downstream readers count that shape."""
    return "census stub python=1 node=1 chrome=1 msedge=0"


def free_gb():
    """Scripted for the harness: the floor stays 2.66, the reading is what the case says it is."""
    _calls[0] += 1
    cf = os.environ.get("SMOKE_COUNT_FILE")
    if cf:
        with open(cf, "w") as fh:
            fh.write(str(_calls[0]))
    late = os.environ.get("SMOKE_FREE_LATE")
    if late and _calls[0] > int(os.environ.get("SMOKE_LOW_AFTER", "3")):
        return float(late)
    after = int(os.environ.get("SMOKE_NONE_AFTER", "0"))
    if after and _calls[0] > after:
        return None
    v = os.environ.get("SMOKE_FREE", "3.00")
    return None if v == "None" else float(v)
'''
anchor = "head = subprocess.run([\"git\", \"-C\", str(WEB.parent)"
if text.count(anchor) != 1:
    print("ABORT insertion anchor hit %d times" % text.count(anchor))
    sys.exit(1)
text = text.replace(anchor, FAKE_READ.strip("\n") + "\n\n\n" + anchor)
if "\nimport re\n" not in text:
    print("ABORT the committed file lost its re import")
    sys.exit(1)

CASES = [
    # name, SMOKE_FREE, tsc (rc, output file), esbuild (rc, output file), none-after, expect
    ("steady window, both steps build", "3.00", (0, "ok"), (0, "bundled"), 0,
     {"exit": 0, "reads_eq": 3, "has": ["WINDOW 3.00 GB", "TSC exit 0", "ESBUILD exit 0", "BUILD_OK landing",
                         "HANDOFF_CONFIRMED"], "not": ["BUILD_ENV", "VERDICT: SC33 PREBUILD INCOMPLETE"]}),
    ("tsc dies on the heap", "3.00", (134, "heap"), (0, "bundled"), 0,
     {"exit": 8, "late_free": "1.10", "late_free": "1.10", "late_free": "1.10", "reads_eq": 4, "has": ["BUILD_ENV tsc died on the host", "marker 'Allocation failed'",
                         "VERDICT: SC33 PREBUILD INCOMPLETE (environment)"],
      "not": ["ESBUILD exit", "HANDOFF", "BUILD_OK"]}),
    ("tsc fails on this unit's code", "3.00", (2, "tserr"), (0, "bundled"), 0,
     {"exit": 3, "late_free": "2.10", "late_free": "2.10", "late_free": "2.10", "reads_eq": 4, "has": ["BUILD_PRODUCT tsc failed with no memory marker", "error TS2345",
                         "VERDICT: SC33 PREBUILD RED (product)"],
      "not": ["INCOMPLETE", "HANDOFF", "ESBUILD exit"]}),
    ("esbuild dies on the heap", "3.00", (0, "ok"), (134, "heap"), 0,
     {"exit": 9, "late_free": "0.90", "reads_eq": 4, "has": ["TSC exit 0", "BUILD_ENV esbuild died on the host",
                         "VERDICT: SC33 PREBUILD INCOMPLETE (environment)"], "not": ["HANDOFF", "BUILD_OK"]}),
    ("window never opens", "1.20", (0, "ok"), (0, "bundled"), 0,
     {"exit": 2, "reads_min": 3, "has": ["CEILING after", "WAIT free 1.20 GB"],
      "not": ["WINDOW ", "TSC exit", "BUILD_ENV", "BUILD_PRODUCT", "HANDOFF"]}),
    ("read fails after the window opened", "3.00", (0, "ok"), (0, "bundled"), 2,
     {"exit": 0, "reads_eq": 3, "has": ["READ_FAILED at the window line", "WINDOW read failed", "BUILD_OK landing",
                         "HANDOFF_CONFIRMED"], "not": ["Traceback", "TypeError"]}),
]

bad = 0
# The harness runs fast (POLL_S 0, stubbed census), so a case that never sees a window polls hundreds of times. That
# speed belongs to the harness only: the shipped file must still poll every 45 s, or the queue becomes the load it is
# waiting out. Asserted from the committed text, not from the copy under test.
if not re.search(r"^POLL_S = 45$", SRC.read_text(encoding="utf-8"), re.M) or "POLL_S = 0" not in text:
    bad += 1
    print("WRONG the shipped poll interval, or the harness override, is not what this file claims")
else:
    print("shipped poll 45 s preserved, harness override in place")
print("committed source %d B | harness root %s" % (len(SRC.read_bytes()), BASE))
for name, free, (tsc_rc, tsc_out), (es_rc, es_out), none_after, want in CASES:
    d = BASE / re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    gates, web = d / "gates", d / "web"
    (gates / "logs").mkdir(parents=True, exist_ok=True)
    (web / "src").mkdir(parents=True, exist_ok=True)
    (web / "node_modules" / ".bin").mkdir(parents=True, exist_ok=True)
    (web / "src" / "scenario.ts").write_text("export const x = 1;\n", encoding="utf-8")
    for fn, rc, payload in (("tsc", tsc_rc, tsc_out), ("esbuild", es_rc, es_out)):
        (web / "node_modules" / ".bin" / ("%s.cmd" % fn)).write_text(
            "@echo off\r\ntype \"%%SMOKE_%s_OUT%%\"\r\nif not \"%%SMOKE_%s_MKDIR%%\"==\"\" (mkdir \"%%SMOKE_%s_MKDIR%%\" "
            "2>nul & echo x>\"%%SMOKE_%s_MKDIR%%\\landing-entry.js\" & echo x>\"%%SMOKE_%s_MKDIR%%\\main.bundle.js\")\r\n"
            "exit /b %d\r\n" % (fn.upper(), fn.upper(), fn.upper(), fn.upper(), fn.upper(), rc), encoding="utf-8")
    (gates / "sc33-watch.py").write_text("import pathlib, time\n"
                                         "pathlib.Path(r'%s').write_bytes(b'fake watcher first line ' + str(time.time())"
                                         ".encode() + b'\\n')\n" % (gates / "sc33-watch.log"), encoding="utf-8")
    for key in ("out-tsc", "out-esbuild"):
        which, payload = ("tsc", tsc_out) if key.endswith("tsc") else ("esbuild", es_out)
        (d / ("%s.txt" % key)).write_text({"ok": "%s: no errors\n" % which,
                                           "bundled": "%s: wrote 5 files\n" % which,
                                           "heap": "<--- Last few GCs --->\nFATAL ERROR: Reached heap limit "
                                                   "Allocation failed - JavaScript heap out of memory\n",
                                           "tserr": "src/scenario.ts(1,9): error TS2345: Argument of type 'string' "
                                                    "is not assignable to parameter of type 'number'.\n"}[payload],
                                          encoding="utf-8")
    work = gates / "prebuild.py"
    work.write_text(text, encoding="utf-8")
    dist = web / "dist" / "web" / "src"
    env = dict(os.environ)
    env.update({"SMOKE_GATES": str(gates), "SMOKE_WEB": str(web), "SMOKE_FREE": free,
                # The case that must time out is the only one on a short clock; the rest get a ceiling they never
                # reach, so a slow host can turn a case into a CEILING without the harness calling it a pass.
                "SMOKE_CEILING": "6" if want["exit"] == 2 else "120",
                "SMOKE_TSC_OUT": str(d / "out-tsc.txt"),
                "SMOKE_ESBUILD_OUT": str(d / "out-esbuild.txt"),
                "SMOKE_ESBUILD_MKDIR": str(dist), "PYTHONIOENCODING": "utf-8",
                "SMOKE_COUNT_FILE": str(gates / "reads.txt")})
    if want.get("late_free"):
        env["SMOKE_FREE_LATE"] = want["late_free"]
        env["SMOKE_LOW_AFTER"] = str(want.get("low_after", 3))
    if none_after:
        env["SMOKE_NONE_AFTER"] = str(none_after)
    t0 = time.time()
    try:
        r = subprocess.run([sys.executable, "-X", "utf-8", str(work)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env, timeout=150)
        out = (r.stdout or "") + (r.stderr or "")
        rc_used = r.returncode
    except subprocess.TimeoutExpired as e:
        rc_used = "TIMEOUT"
        out = (e.stdout or b"").decode("utf-8", "replace") + (e.stderr or b"").decode("utf-8", "replace")
        problems_late = None
    logf = gates / "sc33-prebuild.log"
    logtext = logf.read_text(encoding="utf-8", errors="replace") if logf.is_file() else ""
    reads = (gates / "reads.txt").read_text() if (gates / "reads.txt").is_file() else "?"
    problems = []
    if rc_used != want["exit"]:
        problems.append("exit %s, wanted %s" % (rc_used, want["exit"]))
    if "reads_eq" in want and reads != "?" and int(reads) != want["reads_eq"]:
        problems.append("%s memory reads, wanted exactly %s" % (reads, want["reads_eq"]))
    if "reads_min" in want and reads != "?" and int(reads) < want["reads_min"]:
        problems.append("%s memory reads, wanted at least %s" % (reads, want["reads_min"]))
    for h in want["has"]:
        if h not in logtext and h not in out:
            problems.append("missing %r" % h)
    for n in want["not"]:
        if n in logtext or n in out:
            problems.append("present but must not be: %r" % n)
    if "Traceback" in out:
        problems.append("the lane raised instead of logging")
    reads = (gates / "reads.txt").read_text() if (gates / "reads.txt").is_file() else "?"
    bad += 1 if problems else 0
    print("%-34s exit=%s in %.1fs reads=%s -> %s" % (name, rc_used, time.time() - t0, reads,
                                                     "OK" if not problems else "WRONG: " + "; ".join(problems)))
    print("   log %d B | verdict line: %s" % (len(logtext),
          (re.findall(r"^.*VERDICT:.*$", logtext, re.M) or ["(none)"])[-1][:110]))
    if problems:
        for l in logtext.splitlines()[-8:]:
            print("   | %s" % l[:150])

print("SMOKE-PREBUILD %s — %d cases, %d wrong" % ("PASS" if bad == 0 else "FAIL", len(CASES), bad))
print("parked: %s" % BASE)
if bad == 0:
    shutil.rmtree(BASE, ignore_errors=True)
sys.exit(0 if bad == 0 else 1)
