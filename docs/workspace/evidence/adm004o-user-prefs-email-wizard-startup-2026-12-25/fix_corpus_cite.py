"""Qualify the corpus cite in ADM-004o's booked matrix row.

The row named "(engineering-v26 pages.txt:30933-30955 ...)". `pages.txt` is a basename this checkout
holds six times, once per Help corpus, so that spelling cannot be resolved to a file at all - the
sentence is true but unverifiable, which is exactly what the booking instrument is supposed to refuse.
Writing the corpus directory into the cite makes it resolve, and then the span can be read back.
"""
import sys

sys.stdout.reconfigure(encoding="utf-8")

PATH = r"D:\CUBI\Documents\GitHub\cubi-line1-pub001\docs\workspace\architecture\v26-window-traceability-and-acceptance-matrix.md"
OLD = "(engineering-v26 pages.txt:30933-30955 for the three E-mail groups"
NEW = "(docs/reference/help/engineering-v26/pages.txt:30933-30955 for the three E-mail groups"

raw = open(PATH, "rb").read().decode("utf-8")
crlf = "\r\n" in raw
text = raw.replace("\r\n", "\n")
if text.count(NEW) == 1 and text.count(OLD) == 0:
    print("already qualified")
    raise SystemExit(0)
assert text.count(OLD) == 1, "the unqualified corpus cite appears %d time(s)" % text.count(OLD)
out = text.replace(OLD, NEW)
open(PATH, "wb").write((out.replace("\n", "\r\n") if crlf else out).encode("utf-8"))
back = open(PATH, "rb").read().decode("utf-8").replace("\r\n", "\n")
assert back.count(NEW) == 1 and back.count(OLD) == 0, "the rewrite did not land"
print("QUALIFIED the engineering corpus cite (crlf=%s)" % crlf)
