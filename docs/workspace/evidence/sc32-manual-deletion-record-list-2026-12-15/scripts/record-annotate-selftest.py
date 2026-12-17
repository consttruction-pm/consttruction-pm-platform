"""Park a transcript of the superseded-lane annotator's own selftest, with provenance that names the bytes it judged.

Why this exists: the bundle ships `annotate-superseded.py`, the tool that writes `NOTE … superseded` lines into lane logs
that a reader will trust as the lane record. That tool told a lie once (it claimed a lane "never met the floor" for a log
whose own readings reached 2.70 GB, and blamed a stale tree for a lane whose header says main was inside its head), so the
shipped evidence has to show the guard that now convicts that shape — not merely assert that one exists. A reader can
reproduce this record exactly: the header pins the annotator's normalised sha256, so a different byte sequence of the tool
cannot be quoted by this file's name.

The transcript is generated, never retyped: it runs the annotator with --selftest, plus a live idempotence probe against
`gates-2480-carried12.log` (a log that already carries a note must be left byte-identical), and refuses to write anything
unless both are green, the counts add up, and no carriage return is anywhere in the result.

Run: py -X utf8 record-annotate-selftest.py
"""
import datetime
import hashlib
import pathlib
import re
import subprocess
import sys

MS = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
PY = sys.executable


def arg(flag, default):
    """Override a path so a mutant copy of the instrument can be judged by the same code that judges the real one."""
    return pathlib.Path(sys.argv[sys.argv.index(flag) + 1]) if flag in sys.argv else default


TOOL = arg("--tool", MS / "annotate-superseded.py")
OUT = arg("--out", MS / "annotate-superseded-selftest.txt")
LANE = arg("--lane", MS / "gates-2480-carried12.log")

if not TOOL.exists():
    raise SystemExit("ABORT no annotator at %s" % TOOL)
src = TOOL.read_bytes().replace(b"\r\n", b"\n")
digest = hashlib.sha256(src).hexdigest()


def run(args):
    p = subprocess.run([PY, "-X", "utf8", str(TOOL)] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=str(MS))
    return p.returncode, (p.stdout or "") + (p.stderr or "")


rc_st, st = run(["--selftest"])
states = len(re.findall(r"^  (ok|PROBLEM)\b", st, re.M))
problems = len(re.findall(r"^  PROBLEM\b", st, re.M))
verdict_st = re.findall(r"^VERDICT: (.+)$", st, re.M)

# Idempotence is proved against the real lane log, not a fixture: sizes before and after must match.
before = LANE.read_bytes() if LANE.exists() else b""
rc_id, idem = (run(["carried12", "idempotence probe; this reason must never be written"])
               if before else (9, "no lane log to probe\n"))
after = LANE.read_bytes() if LANE.exists() else b""

bad = []
if rc_st != 0:
    bad.append("the selftest exited %d" % rc_st)
if problems:
    bad.append("%d planted states were misjudged" % problems)
if verdict_st[-1:] != ["ANNOTATOR STATES ONLY WHAT THE LOG SUPPORTS"]:
    bad.append("no support verdict, last VERDICT is %r" % (verdict_st[-1:] or ["(none)"]))
if rc_id != 0 or "already annotated, nothing written" not in idem:
    bad.append("the idempotence probe did not leave the lane alone (rc %d): %s" % (rc_id, idem.strip()[:90]))
if before and after != before:
    bad.append("the probe CHANGED the lane log: %d B -> %d B" % (len(before), len(after)))
if "\r" in st or "\r" in idem:
    bad.append("a carriage return came back from the tool")
# Count the lines the tool actually printed rather than trusting its own summary line.
summary = re.search(r"selftest states: (\d+)(?: \((\d+) clause \+ (\d+) controls\))?, problems: (\d+)", st)
if not summary:
    bad.append("the selftest printed no state tally")
elif int(summary.group(4)) != 0:
    bad.append("the selftest declares %s problems" % summary.group(4))
clause_cases = len(re.findall(r"clauses agree with the log", st))
# Two of the six clause states are logs the tool must refuse outright, so they print a different tail; counting only the
# agreeing ones is what made this record's own arithmetic fail on its first run.
refused = len(re.findall(r" refused: ", st))
drift_lines = len(re.findall(r"claims-audit=", st))
if "accepted a log it should have refused" in st:
    bad.append("a log the tool must refuse was accepted")
if clause_cases + refused + drift_lines != states:
    bad.append("emitted judgement lines %d+%d+%d do not add to the %d ok/PROBLEM lines"
              % (clause_cases, refused, drift_lines, states))
if summary and states != int(summary.group(1)):
    bad.append("the tool printed %d judgement lines but declares %s states" % (states, summary.group(1)))
# The tool's own decomposition is checked against what it emitted, so a summary line that counts a loop it did not run
# (or forgets one it did) is caught here rather than quoted into the bundle as fact.
if summary and summary.group(2) and (int(summary.group(2)) != clause_cases + refused
                                      or int(summary.group(3)) != drift_lines):
    bad.append("the tally decomposes to %s clause + %s controls but emitted %d + %d"
               % (summary.group(2), summary.group(3), clause_cases + refused, drift_lines))
if drift_lines < 8:
    bad.append("only %d number/sentence controls ran, expected at least 8" % drift_lines)

print("selftest rc=%d | judged lines %d (clause %d + refused %d + controls %d) | problems %d | verdict %s"
      % (rc_st, states, clause_cases, refused, drift_lines, problems, verdict_st[-1] if verdict_st else "(none)"))
print("idempotence rc=%d | lane log untouched: %s (%d B)" % (rc_id, before == after and bool(before), len(before)))
for b in bad:
    print("  ! %s" % b)
if bad:
    print("ABORT (nothing written)")
    sys.exit(1)


lines = [
    "provenance: annotate-superseded.py sha256(normalised LF)=%s (%d B, %d lines)"
    % (digest, len(src), src.count(b"\n") + 1),
    "provenance: run by record-annotate-selftest.py at %s, python %s"
    % (datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), sys.version.split()[0]),
    "selftest: %d judged lines = %d clause states + %d refused logs + %d number/sentence controls, %d misjudged, rc %d"
    % (states, clause_cases, refused, drift_lines, problems, rc_st),
    "idempotence: the same tool on gates-2480-carried12.log (%d B) printed '%s' and left the bytes identical"
    % (len(before), idem.splitlines()[0].split(":")[0]),
    "", "=== annotate-superseded.py --selftest ===", st.rstrip("\n"), "",
    "=== the idempotence probe ===", idem.rstrip("\n"), "",
]
text = "\n".join(lines)
if "\r" in text:
    raise SystemExit("ABORT a carriage return entered the record")
OUT.write_text(text, encoding="utf-8", newline="\n")
back = OUT.read_text(encoding="utf-8")
print("wrote %s | %d B | CR %d | digest quoted: %s | verdict quoted: %s"
      % (OUT.name, len(back.encode("utf-8")), back.count("\r"), digest[:12] in back,
         "ANNOTATOR STATES ONLY WHAT THE LOG SUPPORTS" in back))
print("VERDICT: ANNOTATOR RECORD PARKED" if digest[:12] in back else "VERDICT: RECORD MISSING ITS PROVENANCE")
sys.exit(0 if digest[:12] in back else 1)
