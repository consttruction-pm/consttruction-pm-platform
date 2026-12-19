"""Prove the two-state selftest in mk-sc37-records.py actually discriminates.

Each mutant changes one thing about how the paragraph is chosen. A selftest that passes on all three is judging
prose it never varies, so every mutant has to come back red, and the untouched copy has to come back green in the
same run.
"""
import pathlib
import subprocess
import sys

SRC = pathlib.Path(sys.argv[1])
DST = pathlib.Path(sys.argv[2])
base = SRC.read_text(encoding="utf-8")
MUTANTS = [
    ("the row-present branch is unreachable", "    if has_row:", "    if False:"),
    ("the clause is written unconditionally", "    if has_row:\n", "    if True:\n"),
    ("one of the two numbers is dropped", ' "%s blind. The ledger row is measured' , ' "blind. The ledger row is measured'),
]
fails = 0
for name, old, new in MUTANTS:
    if old not in base:
        print("BROKEN CONTROL %s: the anchor %r is not in the file, so nothing was planted" % (name, old[:30]))
        fails += 1
        continue
    text = base.replace(old, new, 1)
    if text == base:
        print("BROKEN CONTROL %s: the replacement did not change the text" % name)
        fails += 1
        continue
    DST.write_text(text, encoding="utf-8", newline="")
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", str(DST), "--root", ".", "--scratch", ".",
                        "--selftest"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    verdict = [l for l in out.splitlines() if "VERDICT" in l or "ABORT" in l]
    if p.returncode == 0:
        print("BAD %s -> the mutant still released (rc=0) %s" % (name, verdict[-1:] or [""]))
        fails += 1
    else:
        print("OK  %s -> convicted (rc=%d) %s" % (name, p.returncode, verdict[-1] if verdict else out.strip()[:70]))
DST.write_text(base, encoding="utf-8", newline="")
p = subprocess.run([sys.executable, "-X", "utf8", "-B", str(DST), "--root", ".", "--scratch", ".", "--selftest"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
if p.returncode != 0:
    print("BAD the restored copy is red too, so the controls prove nothing about the mutants")
    fails += 1
else:
    # A CRLF checkout makes a raw byte compare lie about the same text, and the old line printed that lie next to
    # an "OK". Normalise, and make an unrestored copy a failure.
    same = DST.read_bytes().replace(b"\r\n", b"\n") == SRC.read_bytes().replace(b"\r\n", b"\n")
    print("%s the restored copy is green again and holds the source's text once line endings are normalised (%s)"
          % ("OK " if same else "BAD", same))
    if not same:
        fails += 1
print("VERDICT: %s" % ("RECORDS SELFTEST CONTROLS PASS" if not fails else "RECORDS SELFTEST CONTROLS RED (%d)" % fails))
sys.exit(1 if fails else 0)
