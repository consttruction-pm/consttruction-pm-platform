"""ADM-004n: repair the calls that treat a CompletedProcess as its stdout.

`rebook_facts.py` grew its ledger block by copying the shape of the blob reads above it, and `git()` returns the
process, not the text - so the four sites that slice or split a `git(...)` result raise only when control actually
reaches them, which a rebase is what forces. This patcher is kept rather than run-and-delete because the same mistake
is one an later edit can repeat: the check at the end is what tells the next pass it did.
"""

from pathlib import Path

import re

p = Path("D:/Temp/adm004n/rebook_facts.py")
t = p.read_text(encoding="utf-8")
PAIRS = [
    ("LED}')[:9]", "LED}').stdout.strip()[:9]"),
    ('LED}")[:9]', 'LED}").stdout.strip()[:9]'),
    ("LED).split(),", "LED).stdout.split(),"),
    ('LED).split("', 'LED).stdout.split("'),
]
for a, b in PAIRS:
    if a in t:
        t = t.replace(a, b)
        print("applied:", a)
    else:
        print("absent (already repaired):", a)
p.write_text(t, encoding="utf-8", newline="")

BAD = re.compile(r"git\((?:[^()]|\"[^\"]*\"|'[^']*')*\)(?:\[:\d+\]|\.split\()")
left = [(i, l.strip()[:110]) for i, l in enumerate(t.split("\n"), 1) if BAD.search(l)]
print("sites still slicing a CompletedProcess:", left or "none")
raise SystemExit(1 if left else 0)
