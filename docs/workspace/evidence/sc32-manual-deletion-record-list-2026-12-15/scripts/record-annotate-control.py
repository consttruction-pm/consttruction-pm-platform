"""Park the negative-control transcript for the annotator's record tool, with the bytes it judged pinned in the header.

Same rule as record-annotate-selftest.py: the file states which source produced it (normalised sha256 of the control
script and of the annotator it mutates), the record must be LF-only, and the transcript must contain both the mutant
refusal and the real-tool acceptance. A record that only shows green would prove nothing about the auditor.

Run: py -X utf8 record-annotate-control.py
"""
import datetime
import hashlib
import pathlib
import re
import subprocess
import sys

MS = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
CTRL = MS / "control-annotate-record.py"
TOOL = MS / "annotate-superseded.py"
OUT = MS / "annotate-superseded-record-control.txt"
PY = sys.executable


def norm(p):
    return p.read_bytes().replace(b"\r\n", b"\n")


dc, dt = hashlib.sha256(norm(CTRL)).hexdigest(), hashlib.sha256(norm(TOOL)).hexdigest()
p = subprocess.run([PY, "-X", "utf8", str(CTRL)], capture_output=True, text=True, encoding="utf-8",
                   errors="replace", cwd=str(MS))
txt = (p.stdout or "") + (p.stderr or "")
checks = len(re.findall(r"^  (ok|PROBLEM)\s", txt, re.M))
problems = len(re.findall(r"^  PROBLEM\s", txt, re.M))
verdicts = re.findall(r"^VERDICT: (.+)$", txt, re.M)
bad = []
if p.returncode != 0:
    bad.append("the control exited %d" % p.returncode)
if problems:
    bad.append("%d control checks failed" % problems)
if "RECORD AUDITOR CAN REFUSE" not in verdicts:
    bad.append("no refusal-capable verdict, last is %r" % (verdicts[-1:] or ["(none)"]))
if "ANNOTATOR RECORD PARKED" not in txt:
    bad.append("the transcript does not show the real annotator being accepted, so the refusal is unpaired")
if not re.search(r"the probe CHANGED the lane log", txt):
    bad.append("the transcript does not show the touched-bytes guard firing")
if checks < 7:
    bad.append("only %d judgement lines, expected at least 7" % checks)
if "\r" in txt:
    bad.append("a carriage return came back from the control")
print("control rc=%d | judgement lines %d | problems %d | verdicts %d" % (p.returncode, checks, problems, len(verdicts)))
for b in bad:
    print("  ! %s" % b)
if bad:
    print("ABORT (nothing written)")
    sys.exit(1)

text = "\n".join([
    "provenance: control-annotate-record.py sha256(normalised LF)=%s (%d B)" % (dc, len(norm(CTRL))),
    "provenance: mutates annotate-superseded.py sha256(normalised LF)=%s (%d B)" % (dt, len(norm(TOOL))),
    "provenance: run by record-annotate-control.py at %s, python %s, control rc %d"
    % (datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), sys.version.split()[0], p.returncode),
    "What the mutant changes: the idempotence guard line is replaced, and the copy's LANE constant points at the scratch",
    "folder %LOCALAPPDATA%\\cubi-gates\\annotate-mutant-control, so the real gates-2480-carried12.log is only ever read.",
    "The control asserts the real log's bytes are unchanged, that the scratch copy gained a second NOTE line, and that the",
    "same record tool still accepts the unmutated annotator - an auditor that refuses everything is as useless as one that",
    "accepts everything.",
    "", "=== control-annotate-record.py ===", txt.rstrip("\n"), "",
])
if "\r" in text:
    raise SystemExit("ABORT a carriage return entered the record")
OUT.write_text(text, encoding="utf-8", newline="\n")
back = OUT.read_text(encoding="utf-8")
print("wrote %s | %d B | CR %d | both digests quoted: %s"
      % (OUT.name, len(back.encode("utf-8")), back.count("\r"), dc[:12] in back and dt[:12] in back))
print("VERDICT:", "CONTROL RECORD PARKED" if dc[:12] in back and dt[:12] in back else "CONTROL RECORD INCOMPLETE")
sys.exit(0 if dc[:12] in back and dt[:12] in back else 1)
