"""Mutant control for sc33-prebuild.py --selftest: the exit code must go red when a planted expectation is wrong.

Two mutants, because the trap has two halves. The first flips one planted expectation (a product case demanded as ENV)
and must print WRONG and exit non-zero. The second reproduces the historical bug in the return line itself
(`0 if bad else 1`) and must exit non-zero too — a file that prints FAIL while exiting 0 is the failure this guard
exists to catch, so it is judged on the number a shell sees, not on the word.
"""
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

SRC = pathlib.Path(r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc33\docs\workspace\evidence"
                   r"\sc33-merge-warning-surface-2026-12-16\scripts\sc33-prebuild.py")
text = SRC.read_text(encoding="utf-8")
tmp = pathlib.Path(tempfile.mkdtemp(prefix="sc33-prebuild-mutant-"))
bad = 0


def run_it(p):
    r = subprocess.run([sys.executable, "-X", "utf8", str(p), "--selftest"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def check(label, cond, detail=""):
    global bad
    bad += 0 if cond else 1
    print("%-58s %s %s" % (label, "OK" if cond else "WRONG", detail[:120]))


base_rc, base_out = run_it(SRC)
check("as-is selftest exits 0", base_rc == 0, "rc=%d" % base_rc)
check("as-is prints PASS", "BUILD VERDICT SELFTEST PASS" in base_out)

m1 = tmp / "mutant_expectation.py"
a = '("PRODUCT", "the word killed inside a path", 2,'
if text.count(a) != 1:
    print("ABORT anchor hit %d times" % text.count(a))
    sys.exit(1)
m1.write_text(text.replace(a, '("ENV", "the word killed inside a path", 2,'), encoding="utf-8")
rc, out = run_it(m1)
check("mutant expectation exits non-zero", rc != 0, "rc=%d" % rc)
check("mutant expectation names the WRONG case", "WRONG" in out and "the word killed inside a path" in out)
check("mutant expectation prints FAIL", "BUILD VERDICT SELFTEST FAIL" in out)

m2 = tmp / "mutant_exit_line.py"
b = "sys.exit(0 if (f is not None and bad == 0) else 1)"
if text.count(b) != 1:
    print("ABORT anchor hit %d times" % text.count(b))
    sys.exit(1)
m2.write_text(text.replace(b, "sys.exit(0 if bad else 1)"), encoding="utf-8")
rc, out = run_it(m2)
check("inverted-return mutant exits non-zero", rc != 0, "rc=%d" % rc)
check("inverted-return mutant still prints PASS", "BUILD VERDICT SELFTEST PASS" in out,
      "the point: the word was green, only the number can be trusted")

m3 = tmp / "mutant_regex.py"
c = "r\"(was|been|being|process) killed|killed by the (system|OS)|OOMKilled|\""
if text.count(c) != 1:
    print("ABORT anchor hit %d times" % text.count(c))
    sys.exit(1)
m3.write_text(text.replace(c, '"killed|'), encoding="utf-8")
rc, out = run_it(m3)
check("bare-word `killed` mutant exits non-zero", rc != 0,
      "rc=%d | loosening the phrase to a word must convict the path control" % rc)

print("parked: %s" % tmp)
print("VERDICT: PREBUILD MUTANT CONTROL %s (%d checks, %d wrong)" % ("PASS" if bad == 0 else "FAIL", 8, bad))
if bad:
    shutil.rmtree(tmp, ignore_errors=True)
sys.exit(0 if bad == 0 else 1)
