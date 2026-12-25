"""Resolve the merged run-claim map: keep the union of `runs`, take the later capture.

main's HS-022 and this unit's booking each appended entries to `register-run-claims.json`. Git merged
the objects and conflicted only on the single `captured_at` scalar at the top - so the repair is to drop
the markers, keep one timestamp, and then re-read the whole file from the Actions API on the merged tree
so the scalar describes every entry rather than the newer half of them.
"""
import json
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"D:\CUBI\Documents\GitHub\cubi-line1-pub001\docs\qa\tools\v26-help-parity-audit\register-run-claims.json"

raw = open(PATH, "rb").read().decode("utf-8")
crlf = "\r\n" in raw
text = raw.replace("\r\n", "\n")
assert "<<<<<<<" in text, "nothing to resolve"

# Both sides' `captured_at` lines are candidates; the later capture wins, and the markers go away.
stamps = re.findall(r'^  "captured_at": "([^"]+)",$', text, re.M)
assert len(stamps) == 2, "expected one capture line per side, found %d" % len(stamps)
keep = max(stamps)
lines = [l for l in text.split("\n")
         if not l.startswith("<<<<<<<") and not l.startswith("=======") and not l.startswith(">>>>>>>")
         and not (l.startswith('  "captured_at"') and not l.startswith('  "captured_at": "%s"' % keep))]
out = "\n".join(lines)
data = json.loads(out)
assert data["captured_at"] == keep, "the surviving capture is not the later one"
before = len(data["runs"])
sys.stderr.write("")
open(PATH, "wb").write((out.replace("\n", "\r\n") if crlf else out).encode("utf-8"))
back = json.loads(open(PATH, "rb").read().decode("utf-8"))
assert "<<<<<<" not in open(PATH, "rb").read().decode("utf-8"), "markers survived the write"
print("RESOLVED register-run-claims.json: %d runs, captured_at %s, crlf=%s" % (before, keep, crlf))
