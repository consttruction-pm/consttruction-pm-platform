# -*- coding: utf-8 -*-
"""Clone `post-landing-witness-row60.py` into `post-landing-witness-row61.py` by counted, exact replacements.

Same discipline as `patch-landing-61.py`: every substitution carries its expected occurrence count and the script
raises on 0 or 2 matches rather than shipping a half-converted instrument. Nothing unit-specific lives here that
is not replaced: the document pin, the row heading and the branch head are imported from `landing-proof-row61.py`
at module load, so the witness and the landing proof cannot drift apart, and the production baseline is loaded
from the newest passing witness artifact rather than typed.
"""
from pathlib import Path

BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
SRC = BASE / "post-landing-witness-row60.py"
DST = BASE / "post-landing-witness-row61.py"
text = SRC.read_text(encoding="utf-8")

PAIRS = [
    ('"""Post-landing witness for #2524 (audit row 60): what the alias that follows main serves now.',
     '"""Post-landing witness for #2526 (audit row 61): what the alias that follows main serves now.', 1),
    ('  * main carries row 60 as the exact document blob', '  * main carries row 61 as the exact document blob', 1),
    ('one that document cites - 64 entries,', 'one that document cites - 86 entries,', 1),
    ('MANIFEST_ENTRIES = 64\n', 'MANIFEST_ENTRIES = 86\n', 1),
    ('for the row-60 document', 'for the row-61 document', 1),
    ('# able to disagree with the expected 64.', '# able to disagree with the expected 86.', 1),
    ('# row 60 published, the served sign-in page', '# row 61 published, the served sign-in page', 1),
    ('ROW_CITATIONS = 7', 'ROW_CITATIONS = 11', 1),
    ('"pr": "2524"', '"pr": "2526"', 1),
]
for old, new, want in PAIRS:
    got = text.count(old)
    if got != want:
        raise SystemExit("anchor %r found %d times, wanted %d" % (old[:60], got, want))
    text = text.replace(old, new)

n = text.count("row60")
if n != 14:
    raise SystemExit("expected 14 row60 identifiers, found %d" % n)
text = text.replace("row60", "row61")

leftovers = [g for g in ("PR #2524", "row 60", "row-60", "2524 (audit") if g in text]
if leftovers:
    raise SystemExit("clone still references the previous unit: %s" % leftovers)
if "fdd7f23a1" in text:
    raise SystemExit("witness must not pin the previous branch head; it imports HEAD_FULL from the landing proof")
compile(text, str(DST), "exec")
DST.write_bytes(text.encode("utf-8"))
print("wrote %s: %d bytes, %d lines, row61 mentions %d" % (DST.name, len(text.encode("utf-8")),
                                                           text.count("\n") + 1, text.count("row61")))
