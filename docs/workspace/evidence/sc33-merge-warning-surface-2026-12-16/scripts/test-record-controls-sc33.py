"""Negative control for the transcript recorder: it must convict a tool whose verdict wording does not match its exit code.

The recorder's whole claim is that a parked transcript and a process exit code agree. If it can only ever say "ok", it is
decorative. So this makes two copies of the recorder under a scratch name and breaks one expectation in each: one copy is
told to expect a phrase the tool never prints, the other is told to expect it from a script that exits non-zero. Both
must return rc 1 and must name the reason, and a third untouched copy must still pass, which is what shows the refusals
come from the planted defect and not from the harness being broken.

Nothing is armed, no RAM is read, and no lane file is written: the copies live under %TEMP% and only ever re-run tools
that read files.

Run: py -X utf8 test-record-controls-sc33.py
"""
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
REC = HERE / "record-legbin-instruments-sc33.py"
SRC = REC.read_text(encoding="utf-8")
tmp = pathlib.Path(tempfile.gettempdir())
bad = 0


def run_copy(name, text):
    p = tmp / name
    p.write_text(text, encoding="utf-8", newline="\n")
    r = subprocess.run([sys.executable, "-X", "utf8", str(p)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=str(HERE))
    out = (r.stdout or "") + (r.stderr or "")
    p.unlink(missing_ok=True)
    return r.returncode, out


def verdict(name, want_rc, pattern, rc, out):
    global bad
    hit = re.search(pattern, out) is not None
    ok = rc == want_rc and hit
    if not ok:
        bad += 1
    print("  %-9s %-46s rc=%d want %d, reason matched: %s" % ("ok" if ok else "PROBLEM", name, rc, want_rc, hit))
    if not ok:
        for l in out.strip().split("\n")[-4:]:
            print("      | %s" % l[:120])


# 1. untouched copy must pass, otherwise the refusals below prove nothing
rc, out = run_copy("rec_control_clean.py", SRC)
verdict("control: unmodified recorder", 0, r"INSTRUMENT TRANSCRIPTS PARKED AS LF", rc, out)

# 2. expect a phrase no tool prints: the recorder must refuse while the underlying tools still exit 0
rc, out = run_copy("rec_control_phrase.py", SRC.replace("LEG BINARIES RESOLVE AND A NOBIN LEG READS UNFINISHED",
                                                        "THIS PHRASE IS NOT PRINTED ANYWHERE"))
verdict("planted wrong success phrase", 1, r"its verdict does not say", rc, out)

# 3. make one tool fail on purpose (an impossible target file) and require the recorder to report the nonzero exit
rc, out = run_copy("rec_control_red.py", SRC.replace('("smoke-sc33-runner-2.py", "instrument-legbin-smoke.txt", "SMOKE2 PASS"),',
                                                     '("no-such-tool-here.py", "instrument-legbin-red.txt", "NOT PRINTED"),'))
verdict("planted tool that cannot run", 1, r"the tool exited \d+|no verdict line", rc, out)
# Case 3 runs the recorder with a planted output name, and the recorder writes into the lane folder. Removing that
# scratch record here is what keeps "no stray repo files" true after a control has done its job.
stray = HERE / "instrument-legbin-red.txt"
if stray.exists():
    stray.unlink()
print("planted scratch record removed: %s" % (not stray.exists()))

print("controls: 3, problems: %d" % bad)
print("VERDICT: %s" % ("RECORDER CONVICTS A LYING VERDICT AND AN UNRUNNABLE TOOL" if not bad
                       else "RECORDER ONLY AGREES — IT CANNOT REFUSE"))
sys.exit(1 if bad else 0)
