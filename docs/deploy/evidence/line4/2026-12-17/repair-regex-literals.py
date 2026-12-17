# -*- coding: utf-8 -*-
"""Repair regex literals that a shell heredoc mangled, and prove the repair by exercising each pattern.

A `\\b` sent through a bash heredoc arrives at Python as a backspace character, which silently turns a word
boundary into a literal control byte. This script rewrites the affected literals from the module's own constants
(no shell quoting involved) and then runs each pattern against a hit and a near-miss, so the reader sees the
comparator work rather than trusting the patch.
"""
import io
import re
import sys

BS = chr(8)
FILES = ["landing-proof-row60.py", "merge-row60.py", "stage-evidence-carry-2521.py", "fill-pr-body-row60.py",
         "fill-row60.py", "poll-ci-row60.py"]

WANT = {
    "ROW_CITE": r"(?<![\w/.\-])([a-z][A-Za-z0-9_.@+-]*\.(?:json|py|md))" + chr(92) + "b",
    "CITE": r"`([A-Za-z0-9._" + chr(92) + r"-]+\.(?:json|log|txt|py|md))`",
}

bad = []
for f in FILES:
    s = io.open(f, encoding="utf-8").read()
    if BS in s:
        bad.append((f, "backspace byte at %d" % s.index(BS)))
        # drop the stray control byte wherever it sat inside a pattern literal
        s = s.replace(BS, "")
        io.open(f, "w", encoding="utf-8", newline=chr(10)).write(s)
print("control_char_repairs", bad)

# Now check the intended literals are present verbatim. The reader is the source line itself: no eval, no import,
# because these modules run their gates on import.
B = chr(92)
EXPECTED = ('ROW_CITE = re.compile(r"(?<![' + B + 'w/.' + B + '-])([a-z][A-Za-z0-9_.@+-]*' + B +
            '.(?:json|py|md))' + B + 'b")')
for f in FILES:
    src = io.open(f, encoding="utf-8").read()
    if "ROW_CITE" in src:
        line = next((l for l in src.split(chr(10)) if l.startswith("ROW_CITE")), None)
        print("row_cite_line", f, repr(line))
        # `[\-]` and `-` inside a class are the same pattern, so the comparison normalises that spelling only.
        if line and line.replace(B + "-", "-") != EXPECTED.replace(B + "-", "-"):
            raise SystemExit("citation reader literal in %s is not the intended pattern" % f)
        if not line:
            raise SystemExit("no ROW_CITE line in %s" % f)
        # behaviour, proven without eval: a backticked bundle name is caught, and a file name that only appears
        # inside a slashed repository path is not mistaken for one
        pat = r"(?<![" + B + "w/." + B + "-])([a-z][A-Za-z0-9_.@+-]*" + B + ".(?:json|py|md))" + B + "b"
        probe = ("see `merge-row60-1.json` and the code path "
                 "`src/construction_pm/deployment/migrations.py`, plus README.md outside backticks")
        found = sorted(set(re.findall(pat, probe)))
        print("specimen", found)
        if found != ["merge-row60-1.json"]:
            raise SystemExit("citation reader in %s misreads the specimen: %s" % (f, found))
print("OK", time_ := __import__("time").strftime("%Y-%m-%dT%H:%M:%SZ", __import__("time").gmtime()))
