"""Park the body tool's own selftest output next to the bytes it judged.

Why: `patch-2480-body-2.py` ships in the bundle as `scripts/patch-2480-body-2.py`, and its Actions sentence changed shape
tonight (it now names the failing checks and cites the attribution record instead of printing `fail x3`). A parked
"28 states, 0 wrong" that names no version is quotable for a tool that no longer exists, which is the failure class this
lane already archived once for the annotator record. So the record carries the LF-normalised sha256 of the file it ran,
the head it measured, and the transcript itself, written by this process with newline="\n" — a shell `>` on this host
turns every line into CRLF and the staging guard refuses a CR-carrying source.

Nothing here publishes, pushes, or touches a lane log.

Run: py -X utf8 record-body-selftest.py
"""
import hashlib
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timezone

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")
TOOL = LANE / "patch-2480-body-2.py"
WT = LANE / "wt-2480"


def norm_sha(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")).hexdigest()


def gg(*args):
    return (subprocess.run(["git", "-C", str(WT)] + list(args), capture_output=True, text=True,
                           timeout=60).stdout or "").strip()


# The record's name is bound to the head the bundle pins, not to whatever HEAD happens to be: while the worktree sits on
# the bundle's own unpushed evidence commit, HEAD is a sha no instrument measured and no record should claim. Both
# constants are read out of the staging tool so this recorder cannot drift from the rule that tool applies.
_SRC = (LANE / "stage-2480-evidence.py").read_text(encoding="utf-8")
BRANCH = (re.search(r'^BRANCH = "([^"]+)"', _SRC, re.M) or [None, ""])[1]
EVIDENCE_SUBJECT = (re.search(r'^EVIDENCE_SUBJECT = "([^"]+)"', _SRC, re.M) or [None, ""])[1]
tip = gg("rev-parse", "HEAD")
par, origin = gg("rev-parse", "HEAD^"), gg("rev-parse", "origin/%s" % BRANCH) if BRANCH else ""
head = par if (EVIDENCE_SUBJECT and origin and par == origin
               and gg("show", "-s", "--format=%s", "HEAD").startswith(EVIDENCE_SUBJECT)) else tip
head = (head or "unreadable")[:40]
if head != tip[:40]:
    print("worktree head %s is the bundle's own evidence commit; the record binds to %s" % (tip[:9], head[:9]))
r = subprocess.run([sys.executable, "-X", "utf8", str(TOOL), "--selftest"], capture_output=True, text=True,
                   encoding="utf-8", errors="replace", timeout=600)
out = (r.stdout or "") + (("\nSTDERR\n" + r.stderr) if r.stderr.strip() else "")
lines = out.splitlines()
tail = [l for l in lines if re.match(r"^\d+ states, \d+ wrong$", l.strip())]
verdict = [l for l in lines if l.startswith("VERDICT:")]
if not tail or not verdict:
    print("ABORT the selftest printed no tally or no verdict, so there is nothing to certify")
    print(out[-500:])
    sys.exit(1)
if "0 wrong" not in tail[0] or verdict[0] != "VERDICT: BODY RE-DERIVATION PROVEN":
    print("ABORT refusing to park a red selftest as evidence: %r / %r" % (tail[0], verdict[0]))
    sys.exit(1)
if r.returncode:
    print("ABORT the selftest exited %d while printing a pass line; the exit code is the contract" % r.returncode)
    sys.exit(1)

rec = LANE / ("body-selftest-%s.txt" % head[:9])
body = [
    "Selftest transcript of `patch-2480-body-2.py`, recorded %s, bound to head %s (the head this bundle pins)."
    % (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), head[:9]),
    "The file it judged has LF-normalised sha256 %s; the tool ships in this bundle as `scripts/patch-2480-body-2.py`."
    % norm_sha(TOOL),
    "The Actions branch of the tool was rewritten after the carried head `%s` came back with three failing "
    "checks: the old sentence printed `%s` (a bucket count formatted onto itself) and named nothing. The new sentence "
    "names each failing check, and may call the red the runner's only when the attribution record states the verdict, "
    "the step-equality line and real marker rows, and the staging tool ships that record; otherwise it falls back to "
    "attributing by owner. Two of the eleven new planted states were convicted by the code before either was fixed: the "
    "mixed-bucket formatter crashed on a str/dict order, and a record with no marker row was still trusted because the "
    "parser harvested the word `True` from the equality line." % (head[:9], "sit in fail x3"),
    "Exit code of the recorded run: %d. Tally line: %s. Verdict line: %s." % (r.returncode, tail[0], verdict[0]),
    "",
    "== transcript",
]
rec.write_text("\n".join(body) + "\n" + "\n".join(lines) + "\n", encoding="utf-8", newline="\n")
raw = rec.read_bytes()
print("WROTE %s (%d B, CR %d, lines %d)" % (rec, len(raw), raw.count(b"\r"), raw.count(b"\n")))
print("tool sha %s" % norm_sha(TOOL))
print("VERDICT: SELFTEST RECORDED WITH ITS BYTES" if raw.count(b"\r") == 0 else "VERDICT: RECORD NEEDS LF REPAIR")
sys.exit(0 if raw.count(b"\r") == 0 else 1)
