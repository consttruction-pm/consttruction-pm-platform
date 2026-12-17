"""Normalise CRLF bytes inside a lane log, and park the proof that only line endings moved.

Why: `stage-2480-evidence.py` refuses any source carrying a carriage return, because a committed blob with CRLF is
unreadable as evidence on another host. The dry run found the blocker at 21:40Z — `gates-2480-carried2.log`, the 7/7-marker
lane that ships as the record of a lane whose head was never declared, holds 8 `\r\n` pairs because pytest wrote its
progress bar with the platform line separator into a captured stream. Discovering this *after* a RAM window is the exact
cost this lane has been avoiding all day, so the fix runs now, on a log no window is needed for.

The guard is what makes it safe rather than convenient: every CR must be part of a CRLF (a lone CR inside content is a
different claim and this tool refuses it), the text lines must be identical before and after, and the parked record names
both sha256 values, the byte offsets, and the exact size delta. No text changes; 8 bytes go away.

Nothing here stages, commits, pushes, or touches a live lane.

Run: py -X utf8 normalize-lane-log-cr.py gates-2480-carried2.log
     py -X utf8 normalize-lane-log-cr.py <name> --check      # measure only, write nothing
"""
import hashlib
import pathlib
import sys
from datetime import datetime, timezone

LANE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\merge-seq")

if len(sys.argv) < 2 or not sys.argv[1].endswith(".log"):
    raise SystemExit("usage: normalize-lane-log-cr.py <lane-log-name> [--check]")
CHECK = "--check" in sys.argv
TARGET = LANE / pathlib.Path(sys.argv[1]).name
if not TARGET.is_file():
    raise SystemExit("ABORT no such lane log: %s" % TARGET)
if TARGET.name == "gates-2480-carried15.log":
    raise SystemExit("ABORT refusing to rewrite a lane that is still queueing; annotate a dead lane, never a live one")

raw = TARGET.read_bytes()
cr_offsets = [i for i, b in enumerate(raw) if b == 13]
if not cr_offsets:
    print("%s already carries no CR (%d B); nothing to normalise" % (TARGET.name, len(raw)))
    sys.exit(0)
bad = [i for i in cr_offsets if raw[i:i + 2] != b"\r\n"]
if bad:
    print("ABORT %d CR byte(s) are not part of a CRLF pair: %s — a lone CR is content, not an autocrlf accident"
          % (len(bad), bad[:6]))
    sys.exit(1)

before_sha = hashlib.sha256(raw).hexdigest()
lines_before = raw.replace(b"\r\n", b"\n").decode("utf-8", "replace").split("\n")
fixed = raw.replace(b"\r\n", b"\n")
after_sha = hashlib.sha256(fixed).hexdigest()
lines_after = fixed.decode("utf-8", "replace").split("\n")
print("%s: %d B -> %d B | CR %d -> 0 | lines %d -> %d | text identical: %s"
      % (TARGET.name, len(raw), len(fixed), raw.count(b"\r"), len(lines_before), len(lines_after),
         lines_before == lines_after))
print("before sha256 %s\nafter  sha256 %s\nCR offsets %s" % (before_sha, after_sha, cr_offsets))
if lines_before != lines_after or len(fixed) != len(raw) - len(cr_offsets):
    print("ABORT the normalisation changed more than line endings; refusing to write")
    sys.exit(1)
if CHECK:
    print("VERDICT: NORMALISATION MEASURED (not written, --check)")
    sys.exit(0)

TARGET.write_bytes(fixed)
back = TARGET.read_bytes()
ok = (back == fixed and back.count(b"\r") == 0
      and back.decode("utf-8").split("\n") == lines_before
      and hashlib.sha256(back).hexdigest() == after_sha)
print("wrote and re-read: %d B, CR %d, text lines unchanged: %s, sha matches prediction: %s"
      % (len(back), back.count(b"\r"), back.decode("utf-8").split("\n") == lines_before,
         hashlib.sha256(back).hexdigest() == after_sha))

rec = LANE / ("cr-normalization-%s.txt" % TARGET.name.replace(".log", ""))
body = [
    "Carriage-return normalisation of `%s`, %s."
    % (TARGET.name, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")),
    "The staging tool refuses a CR-carrying source because a committed blob with CRLF is unreadable as evidence on "
    "another host. This lane's pytest progress lines were written with the platform separator, so %d bytes of `\\r\\n` "
    "sat inside a log that ships as the record of the only 7/7-marker lane whose head was never declared."
    % len(cr_offsets),
    "Guard: every CR had to be part of a CRLF pair (a lone CR is content and would have aborted the run), the split on "
    "`\\n` had to yield the identical list of text lines, and the size delta had to equal the CR count exactly.",
    "- before: %d B, sha256 %s" % (len(raw), before_sha),
    "- after:  %d B, sha256 %s" % (len(fixed), after_sha),
    "- CR byte offsets: %s" % cr_offsets,
    "- text lines before/after: %d / %d, identical: %s" % (len(lines_before), len(lines_after), lines_before == lines_after),
    "- re-read from disk matches the predicted bytes: %s" % ok,
    "The log's claims are untouched by this: the `legX_exit=0` markers, the missing `head` line and the missing ISO "
    "stamps are the same rows before and after, which is why the lane still ships as a record and still cannot be used "
    "as the gate.",
    "",
    "VERDICT: %s" % ("LINE ENDINGS NORMALISED, TEXT UNCHANGED" if ok else "NORMALISATION NEEDS REPAIR"),
]
rec.write_text("\n".join(body) + "\n", encoding="utf-8", newline="\n")
rb = rec.read_bytes()
print("WROTE %s (%d B, CR %d)" % (rec, len(rb), rb.count(b"\r")))
print("VERDICT: %s" % ("LINE ENDINGS NORMALISED, TEXT UNCHANGED" if ok and rb.count(b"\r") == 0
                       else "NORMALISATION NEEDS REPAIR"))
sys.exit(0 if ok and rb.count(b"\r") == 0 else 1)
