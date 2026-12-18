# -*- coding: utf-8 -*-
"""Clone `landing-proof-row60.py` into `landing-proof-row61.py` by counted, exact replacements.

Written as a patch script rather than a sed so every substitution carries its expected occurrence count: an anchor
that matches 0 or 2 times raises instead of silently producing a half-converted instrument. The one non-mechanical
change is called out below where it applies: the row-60 clone carried a self-comparison in
`registry_step_count_is_mains` (`landed_ends_at == landed_ends_at`), which is always true and therefore proves
nothing about the migration register; row 61 compares the landed end step against the pre-merge end step.
"""
from pathlib import Path

BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
SRC = BASE / "landing-proof-row60.py"
DST = BASE / "landing-proof-row61.py"
text = SRC.read_text(encoding="utf-8")

PAIRS = [
    ('"""Prove that PR #2524 (audit row 60 plus the #2521-cycle evidence carry) landed byte-for-byte.',
     '"""Prove that PR #2526 (audit row 61 plus the #2524-cycle evidence carry) landed byte-for-byte.', 1),
    # Order matters: rewrite the landed-row number before the pre-merge number, or the second rule eats the first.
    ('the pinned 60-row one', 'the pinned 61-row one', 1),
    ('the pinned 59-row one', 'the pinned 60-row one', 1),
    ("manifest's 64 digests", "manifest's 86 digests", 1),
    ('the 48 entries the earlier passes', 'the 64 entries the earlier passes', 1),
    ('HEAD = "fdd7f23a1"', 'HEAD = "8a36171e9"', 1),
    ('HEAD_FULL = "fdd7f23a15fdf316f30c704cc5d23a9253259a24"',
     'HEAD_FULL = "8a36171e90c4279ea09f5b685caabe5b960edcd7"', 1),
    ('LANDED_PATHS = 19                # 16 new artifacts',
     'LANDED_PATHS = 25                # 22 new artifacts', 1),
    ('DIR_FILES_AT_HEAD = 66           # 64 manifest entries',
     'DIR_FILES_AT_HEAD = 88           # 86 manifest entries', 1),
    ('MANIFEST_ENTRIES = 64\n', 'MANIFEST_ENTRIES = 86\n', 1),
    ('DOC_PIN = ("8d45709e284a6363e0946f80286d2fd7bb400023", 546647, 6299, 60)',
     'DOC_PIN = ("67505f984e7c3f96df96e58e08b8d71d82f141c7", 560217, 6458, 61)', 1),
    ('UNCHANGED_PIN = ("2e8e48e5e0c9596b38c799affeef1b2c7793da02", 537098, 6183, 59)',
     'UNCHANGED_PIN = ("8d45709e284a6363e0946f80286d2fd7bb400023", 546647, 6299, 60)', 1),
    ('ROW_HEADING = "## 2026-12-17 17:25Z"', 'ROW_HEADING = "## 2026-12-17 19:35Z"', 1),
    ('rec["evidence"]["history_blocks"] == 1', 'rec["evidence"]["history_blocks"] == 2', 1),
    ('rec["registry"]["landed_ends_at"] == rec["registry"]["landed_ends_at"]}',
     'rec["registry"]["landed_ends_at"] == rec["registry"]["pre_merge_ends_at"]}', 1),
]
for old, new, want in PAIRS:
    got = text.count(old)
    if got != want:
        raise SystemExit("anchor %r found %d times, wanted %d" % (old[:60], got, want))
    text = text.replace(old, new)

# Identifiers last: row60 appears in the usage strings, the instrument name, the manifest citation field and the
# artifact name, six places that must all move together.
n = text.count("row60")
if n != 6:
    raise SystemExit("expected 6 row60 identifiers, found %d" % n)
text = text.replace("row60", "row61")

# Refuse a clone that still carries the previous unit's identity anywhere. "#2524" survives legitimately as the
# cycle whose evidence this unit carries, so the ghost checked is the PR reference, not the number.
leftovers = [g for g in ("fdd7f23a1", "PR #2524", "row 60", "17:25Z", "2e8e48e5e0") if g in text]
if leftovers:
    raise SystemExit("clone still references the previous unit: %s" % leftovers)
if text.count('landed_ends_at"] == rec["registry"]["landed_ends_at') or text.count(
        'landed_ends_at"] == rec["registry"]["pre_merge_ends_at') != 1:
    raise SystemExit("registry comparator rewrite did not land as intended")
compile(text, str(DST), "exec")
DST.write_bytes(text.encode("utf-8"))
print("wrote %s: %d bytes, %d lines, row61 mentions %d" % (DST.name, len(text.encode("utf-8")),
                                                           text.count("\n") + 1, text.count("row61")))
