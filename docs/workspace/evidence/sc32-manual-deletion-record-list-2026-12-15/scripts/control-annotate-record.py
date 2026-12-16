"""Negative control for record-annotate-selftest.py: a mutant annotator must be refused, and by the guard that fits.

The record tool prints "VERDICT: ANNOTATOR RECORD PARKED" once it is green, which is the shape of claim this line has been
burned by before: an always-agreeing auditor. So the control builds a mutant copy of annotate-superseded.py whose ONLY
change is that its idempotence guard is gone — the second invocation appends a second `NOTE … superseded` line to the lane
log instead of leaving it alone — and points that mutant at a scratch copy of a real annotated lane. record-annotate-selftest.py
must then refuse: exit non-zero, write nothing at its output path, and name the touched-bytes guard rather than an unrelated
one. A control that passes for the wrong reason is not a control.

Nothing here touches the real merge-seq lane logs: the mutant's LANE constant is re-pointed into the scratch folder.

Run: py -X utf8 control-annotate-record.py
"""
import pathlib
import re
import subprocess
import sys

MS = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
SCR = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\annotate-mutant-control")
TOOL = MS / "annotate-superseded.py"
RECORD = MS / "record-annotate-selftest.py"
LOG = MS / "gates-2480-carried12.log"
PY = sys.executable

SCR.mkdir(parents=True, exist_ok=True)
for stale in SCR.glob("*"):
    stale.unlink()
if not TOOL.exists() or not RECORD.exists() or not LOG.exists():
    raise SystemExit("ABORT a source is missing: %s %s %s" % (TOOL.exists(), RECORD.exists(), LOG.exists()))

src = TOOL.read_text(encoding="utf-8")
# The mutant: drop the early return that keeps an annotated lane untouched, and send its writes to the scratch folder.
mutated = src.replace('LANE = pathlib.Path(r"C:\\Users\\SAAM FF\\AppData\\Local\\cubi-gates\\merge-seq")',
                      'LANE = pathlib.Path(r"%s")' % str(SCR).replace("\\", "\\\\"))
# Splice by line prefix rather than by a full literal: the guard's regex contains backslashes that a copied string here
# would have to double-escape, and a silently-mismatched anchor is how a mutant ends up being an unmodified copy.
guard = [l for l in mutated.split("\n") if l.startswith("if re.search(r\"^NOTE")]
if len(guard) != 1:
    raise SystemExit("ABORT found %d idempotence guard lines, expected exactly 1" % len(guard))
mutated = mutated.replace(guard[0], "if False:  # MUTANT: the idempotence guard was removed for this control")
MUT = SCR / "mutant-annotate.py"
MUT.write_text(mutated, encoding="utf-8", newline="\n")
if re.search(r"^LANE = pathlib\.Path", mutated, re.M).group(0) != "LANE = pathlib.Path":
    raise SystemExit("ABORT the mutant's LANE line did not survive re-pointing")
if mutated == src:
    raise SystemExit("ABORT the mutant is byte-identical to the source, so it cannot convict anything")
compile(mutated, str(MUT), "exec")

sh_log = SCR / ("gates-2480-%s.log" % "carried12")
sh_log.write_bytes(LOG.read_bytes())
real_before = LOG.read_bytes()

# The record under test: same code, mutant tool, scratch lane, and an output path that must stay absent on refusal.
out = SCR / "mutant-record.txt"
p = subprocess.run([PY, "-X", "utf8", str(RECORD), "--tool", str(MUT), "--lane", str(sh_log),
                    "--out", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(MS))
txt = (p.stdout or "") + (p.stderr or "")
print("--- mutant run: rc=%d ---" % p.returncode)
for l in txt.rstrip("\n").split("\n"):
    print("  | %s" % l[:150])

checks = [
    ("the record refused", p.returncode != 0),
    ("it wrote nothing at its output path", not out.exists()),
    ("it named the touched-bytes or the no-op guard", bool(re.search(r"CHANGED the lane log|idempotence probe", txt))),
    ("it did not blame an unrelated guard", not re.search(r"carriage return|misjudged|no state tally", txt)),
    ("the mutant really double-annotated the scratch lane",
     len(re.findall(r"^NOTE ", sh_log.read_text(encoding="utf-8", errors="replace"), re.M)) == 2),
    ("the real lane log was not touched", LOG.read_bytes() == real_before),
]
bad = [c for c, ok in checks if not ok]
for label, ok in checks:
    print("  %-9s %s" % ("ok" if ok else "PROBLEM", label))

# Then the honest pairing: the real tool under the same flags must be accepted, so the refusal is about the mutant.
p2 = subprocess.run([PY, "-X", "utf8", str(RECORD)], capture_output=True, text=True, encoding="utf-8",
                    errors="replace", cwd=str(MS))
txt2 = (p2.stdout or "") + (p2.stderr or "")
ok2 = p2.returncode == 0 and "ANNOTATOR RECORD PARKED" in txt2
# Echo the acceptance transcript, not just its verdict: a parked record that shows only the refusal cannot be checked for
# the pairing, and the pairing is what makes the refusal mean "the mutant", not "my inputs are wrong".
print("--- real-tool run: rc=%d ---" % p2.returncode)
for l in txt2.rstrip("\n").split("\n"):
    print("  | %s" % l[:150])
print("  %-9s the same record tool accepts the real annotator (rc %d)" % ("ok" if ok2 else "PROBLEM", p2.returncode))
bad += [] if ok2 else ["accepted-the-real-tool failed"]
print("checks: %d, problems: %d" % (len(checks) + 1, len(bad)))
print("VERDICT: %s" % ("RECORD AUDITOR CAN REFUSE" if not bad else "RECORD AUDITOR NOT PROVEN"))
sys.exit(1 if bad else 0)
