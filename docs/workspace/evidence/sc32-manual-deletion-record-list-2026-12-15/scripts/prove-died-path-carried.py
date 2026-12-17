"""Negative control for the two launcher/runner repairs: a planted crash must reach the log, not the void.

carried7 died between two WAIT lines and nothing in its 170-line file says why, because its stdout was discarded. This builds a
mutant of the shipped runner — one line replaced, everything else byte-identical, mutant named in the log it writes — and
requires the crash handler added to `run-gates-2480-carried3.py` to convict itself: the log must end with `EXIT rc=9`, must
carry a `DIED` line and the traceback, and must still hold its WAIT line. Then it checks the launcher's spawn path produces a
real stdout file, which is the other half of the same blind spot.

Run: py -X utf8 prove-died-path-carried.py
"""
import pathlib
import re
import subprocess
import sys

# Redirected into a parked record; the staging tool refuses CR-carrying sources and a Windows print() emits CRLF there.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(newline="\n")

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
RUNNER = LANE / "run-gates-2480-carried3.py"
MUT = LANE / "mutant-died-carried8.py"
LOG = LANE / "scratch-died-path.log"
OUT = LANE / "scratch-died-path.out"
SRC = RUNNER.read_text(encoding="utf-8")

src = SRC.replace("        time.sleep(POLL_S)\n",
                  "        raise RuntimeError('planted: the queue died here')\n")
if src == SRC or "planted: the queue died here" not in src:
    raise SystemExit("ABORT the sleep line is not where the crash was planted, so this mutant proves nothing")
if src.count("planted: the queue died here") != 1:
    raise SystemExit("ABORT the planted line is not unique")
# The mutant is a copy of the runner, and the runner refuses to queue while another chain is live. That refusal is
# correct for a real lane and fatal for this proof: while carried12 holds the queue the mutant exits 2 before it can
# reach the planted crash. So the census is neutered *here*, and the second-arm refusal it would have exercised is
# proven by smoke-carried-runner.py instead, where the held lock is the thing under test.
if src.count("    rivals = other_lane()\n") != 1:
    raise SystemExit("ABORT the rival-census call is no longer a single line, so this mutant cannot be isolated from it")
src = src.replace("    rivals = other_lane()\n",
                  "    rivals = []  # mutant: census neutered so a live lane cannot mask the death path\n", 1)
MUT.write_text(src.replace("LANE = Path(r\"C:\\Users\\SAAM FF\\AppData\\Local\\cubi-gates\\merge-seq\")",
                           "LANE = Path(r\"C:\\Users\\SAAM FF\\AppData\\Local\\cubi-gates\\merge-seq\")  # mutant of "
                           "run-gates-2480-carried3.py: the queue's sleep is replaced by a raise"), encoding="utf-8",
               newline="\n")
for p in (LOG, OUT):
    if p.exists():
        p.unlink()

rc = subprocess.run([sys.executable, "-X", "utf-8", str(MUT), str(LOG)], capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=300, cwd=str(LANE))
if not LOG.is_file():
    print((rc.stdout or "") + (rc.stderr or ""))
    raise SystemExit("ABORT the mutant never created its log")
txt = LOG.read_text(encoding="utf-8")
checks = [("log holds a WAIT line", bool(re.search(r" WAIT ", txt)), ""),
          ("DIED line written", "DIED " in txt, ""),
          ("traceback in the log", "Traceback (most recent call last)" in txt, ""),
          ("the planted frame is named", "planted: the queue died here" in txt, ""),
          ("EXIT closes the log", txt.rstrip("\n").split("\n")[-1].startswith("EXIT rc=9"), txt.rstrip("\n").split("\n")[-1][:40]),
          # The handler records rather than re-raises, so stderr is not the authority here; stdout is, because the
          # launcher redirects it into the lane's .out file.
          ("stdout carries the DIED line", "DIED " in (rc.stdout or ""), (rc.stdout or "")[-60:])]
ok = True
for label, cond, detail in checks:
    print("%-28s %s%s" % (label, "OK" if cond else "FAIL", "  (%s)" % detail if detail and not cond else ""))
    ok = ok and cond
if rc.returncode != 9:
    print("FAIL python exit code is %d, not 9" % rc.returncode)
    ok = False
else:
    print("%-28s OK" % "python exit code 9")

# The launcher half: cmd.exe must honour the redirect that CreateProcess silently swallowed.
bat = LANE / "scratch-redirect.cmd"
py = r"C:\Users\SAAM FF\Documents\cubi-ci-tools\Python313\python.exe"
bat.write_text('@echo off\r\n"%s" -c "print(\'redirect probe\')" > "%s" 2>&1\r\n' % (py, OUT), encoding="ascii")
r = subprocess.run(["cmd.exe", "/c", str(bat)], capture_output=True, text=True, timeout=120)
captured = OUT.is_file() and OUT.read_text(encoding="utf-8").strip()
print("%-28s %s%s" % ("cmd.exe honours the redirect", "OK" if captured == "redirect probe" else "FAIL",
                      "" if captured == "redirect probe" else "  file=%r rc=%d" % (captured, r.returncode)))
ok = ok and captured == "redirect probe"
raw = OUT.read_bytes() if OUT.exists() else b""
# The raw child file is CRLF because cmd.exe's redirect carries the child's own text-mode newline; the committed record
# states that in prose instead of shipping carriage returns, which the staging tool refuses and autocrlf hides.
transcript = ("redirect-probe transcript, written LF by prove-died-path-carried.py at %s\n"
              "raw bytes of scratch-died-path.out: %r (%d CR, %d LF)\n"
              "decoded and stripped: %r\n"
              "meaning: `> file 2>&1` written on a cmd.exe child line really produces the file, which is the half the "
              "launcher needed; the CRLF is the child's own newline, not a defect, and is recorded here rather than "
              "committed as raw bytes.\n" % (
                  __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  raw, raw.count(b"\r"), raw.count(b"\n"), captured))
(OUT.with_name("died-path-selftest-stdout.txt")).write_text(transcript, encoding="utf-8", newline="\n")
print("transcript written LF: %d B from %d raw B" % (len(transcript.encode("utf-8")), len(raw)))
bat.unlink()
print("VERDICT: %s" % ("DEATH IS NOW ATTRIBUTABLE" if ok else "DEATH PATH STILL BLIND"))
sys.exit(0 if ok else 1)
