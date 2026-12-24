"""ADM-004n: close the bundle's own accounting - three patchers, two transcripts, and four files that are not evidence.

`bundle.py` refuses to finish while a file sits in the scratch directory unaccounted for, because silence and a gap
look identical from the outside. Six names arrived after the list was written: the three patchers that moved the
booking onto the Actions lane (`patch_drift.py`, `patch_header_walk.py`, `patch_stdout.py`), the anchor audit's print
(`audit_anchors.log`, which is the measurement `audit_anchors.py` describes) and rebase #14's own conflict transcript
(`rebase14.log`, the record of which hunks collided and which resolver took them). Four more stay out on purpose -
two driver stdouts, this instrument's own log, and the 1.5 MB runner log of the rollup pass, whose figures the
register row already carries - and each gets its reason written down rather than a silent omission.

Applied by: `py -3 patch_bundle_extras.py`, before `bundle.py`.
"""

from pathlib import Path

P = Path("D:/Temp/adm004n/bundle.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str) -> None:
    global t
    assert t.count(old) == 1, f"{tag}: {t.count(old)} matches"
    t = t.replace(old, new)
    print("applied", tag)


sub(
    r'''    "patch_prbody.py", "patch_prbody2.py", "patch_drift_docs.py", "patch_legs_provenance.py",
    "patch_verify_claims.py", "patch_bundle_extras.py",
''',
    r'''    "patch_prbody.py", "patch_prbody2.py", "patch_drift.py", "patch_drift_docs.py", "patch_header_walk.py",
    "patch_stdout.py", "patch_legs_provenance.py", "patch_verify_claims.py", "patch_bundle_extras.py",
    # the anchor audit's own print, and the rebase that moved every number the row had to re-measure
    "audit_anchors.log", "rebase14.log",
''',
    "keep-the-rest",
)

sub(
    r'''    (r"ram_watch_live\.log",
     "the host-memory reading that decided when a pass could start, which measures the machine rather than the unit"),
]
''',
    r'''    (r"ram_watch_live\.log",
     "the host-memory reading that decided when a pass could start, which measures the machine rather than the unit"),
    (r"(bundle|pr_body_check|docs-final-stdout)\.log",
     "stdout of an instrument this bundle ships: the file each one wrote is the record (`bundle.py` writes the "
     "README and `digests.txt`, `pr_body.py` writes the PR text, `docs_final.py` writes `docs-final.log`)"),
    (r"rollup_sample\.log",
     "the raw runner log of the suite rollup pass, kept in the scratch directory for the run: its counts are booked "
     "in the register row and the per-suite prints, and a megabyte and a half of runner chatter is not evidence"),
]
''',
    "reasons-for-the-rest",
)

sub(
    r'''  `audit_anchors.py` opens every anchor the two decision entries cite and prints the line it points at, which is
  the only check that catches a citation whose file moved underneath it.''',
    r'''  `audit_anchors.py` with `audit_anchors.log` opens every anchor the two decision entries cite and prints the line it
  points at, which is the only check that catches a citation whose file moved underneath it.''',
    "anchor-log-cited",
)

sub(
    r'''- The three rebase conflict resolvers keep a hunk from silently deleting a booking.''',
    r'''- `rebase14.log` is that rebase's own transcript: which files collided at each of the four stops, and which
  resolver was called for each. The booking crossed fourteen rebases, so the record of a stop where main's restamp
  and this unit's row met in one hunk is evidence rather than recollection.
- The three rebase conflict resolvers keep a hunk from silently deleting a booking.''',
    "rebase-log-bullet",
)

P.write_text(t, encoding="utf-8", newline="")
compile(P.read_text(encoding="utf-8"), str(P), "exec")
print("bundle.py accounts for every scratch file")
