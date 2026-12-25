"""Qualify the dialog cite in booked verdict row 116.

The row read "... at workspace-user-preferences.ts:472) ... (:314), and the two dialog checkboxes
follow at :1289-1290". That bare span continues the file named before it, which is the 555-line
preferences module - so as written the sentence points at a range that does not exist. The two
checkboxes are rendered in the dialog builder, so the cite says so.
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"D:\CUBI\Documents\GitHub\cubi-line1-pub001\docs\qa\tools\v26-help-parity-audit\help-topic-verdicts.tsv"
OLD = "and the two dialog checkboxes follow at :1289-1290;"
NEW = "and the two dialog checkboxes follow at workspace-dialogs.ts:1289-1290;"

raw = open(PATH, "rb").read().decode("utf-8")
crlf = "\r\n" in raw
text = raw.replace("\r\n", "\n")
if text.count(NEW) == 1 and text.count(OLD) == 0:
    print("already qualified")
    raise SystemExit(0)
assert text.count(OLD) == 1, "the bare span appears %d time(s) in the ledger" % text.count(OLD)
out = text.replace(OLD, NEW)
open(PATH, "wb").write((out.replace("\n", "\r\n") if crlf else out).encode("utf-8"))
back = open(PATH, "rb").read().decode("utf-8").replace("\r\n", "\n")
assert back.count(NEW) == 1 and back.count(OLD) == 0, "the rewrite did not land"
lines = back.split("\n")
assert lines[116].count("\t") == 5, "row 116 lost its six-column shape"
print("QUALIFIED row 116's dialog cite (crlf=%s)" % crlf)
