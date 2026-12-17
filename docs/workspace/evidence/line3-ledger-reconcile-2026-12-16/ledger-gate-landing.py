"""Gate transcript for the landing-proof commit of the reconcile bundle.

Runs the instruments already committed with this bundle from the repo root, then adds the
three checks that belong to this specific commit: the matrix blob must not have moved, the
files this commit adds must be free of CJK, Arabic and literal backslash-u escapes, and the
landing-proof instrument must still discriminate (its planted wrong-target control has to
report RED).

  py -3 docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/ledger-gate-landing.py

Read-only: git rev-parse and diff, subprocess calls to the bundle's own instruments, no ref
moved and nothing sent to GitHub. The landing instrument is invoked with --head so this gate
never needs the network.
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(os.path.join(HERE, *[os.pardir] * 4))
BUNDLE = "docs/workspace/evidence/line3-ledger-reconcile-2026-12-16"
NAME = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
LEDGER_BLOB = "44495558c2264b5e6cabb742ae12352a7ae94d90"
BS = chr(92)
PREV = "ee921483a8824be208914e8023df8ce7efb24312"
CONTROL_TARGET = "e4fdeb522cddf9f36d01431b92a66b2b0bd8d845"
ADDED = ("ledger-landing-proof.py", "ledger-landing-prediction.txt", "ledger-gate-landing.py")


def sh(args):
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def run(label, rel, args=()):
    code, out = sh([sys.executable, os.path.join(BUNDLE, rel)] + list(args))
    print("### %s  exit=%d" % (label, code))
    print(out.rstrip())
    print()
    return code, out


print("# gate for the landing-proof commit, line 3, 2026-12-16")
print("# repo root=%s" % ROOT)
print()

now = sh(["git", "rev-parse", "HEAD:" + NAME])[1].strip()
print("ledger_blob_in_head=%s expected=%s matches=%s" % (now, LEDGER_BLOB, now == LEDGER_BLOB))
out = sh(["git", "diff", "--numstat", PREV])[1]
print("numstat %s..working tree:" % PREV[:9])
print(out.rstrip() or "(no changes)")
matrix_touched = any(NAME in l for l in out.splitlines())
print("matrix_touched_since_that_head=%s" % matrix_touched)
out2 = sh(["git", "diff", "--numstat", "origin/main", "HEAD"])[1]
print("numstat origin/main..HEAD:")
print(out2.rstrip() or "(no changes)")
print()

run("compile sweep", "ledger-compile-gate.py")
run("shape verifier", "ledger-verify-matrix.py")
run("scope control", "ledger-matrix-scope.py")
run("glyph delta", "ledger-glyph-delta.py")
run("determinism rerun", "ledger-rerun-control.py")

print("### landing instrument, discrimination control (must be RED)")
code, out3 = sh([sys.executable, os.path.join(BUNDLE, "ledger-landing-proof.py"),
                 "--prove", CONTROL_TARGET, "--head", PREV])
print(out3.rstrip())
print("control_exit=%d (1 is the required value)" % code)
control_ok = code == 1 and "VERDICT=RED" in out3
print("control_fires=%s" % control_ok)
print()

CJK = [(0x3040, 0x30FF), (0x4E00, 0x9FFF), (0x3400, 0x4DBF)]
AR = [(0x0600, 0x06FF), (0x0750, 0x077F), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)]


def scan(path):
    t = io.open(path, encoding="utf-8").read()
    esc = t.count(BS + "u")
    bad = sorted({c for c in t if any(a <= ord(c) <= b for a, b in CJK + AR)})
    return esc, bad


print("### glyph scan of the files this commit adds")
leaks = 0
for f in ADDED:
    esc, bad = scan(os.path.join(HERE, f))
    leaks += esc + len(bad)
    print("%s backslash_u=%d cjk_or_arabic=%d %s"
          % (f, esc, len(bad), "CLEAN" if not esc and not bad else "RED"))
print("files_with_leaks=%s" % ("none" if leaks == 0 else "SEE ABOVE"))
ok = now == LEDGER_BLOB and not matrix_touched and control_ok and leaks == 0
print("VERDICT=" + ("GREEN" if ok else "RED"))
raise SystemExit(0 if ok else 1)
