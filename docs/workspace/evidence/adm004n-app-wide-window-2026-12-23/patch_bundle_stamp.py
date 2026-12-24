"""ADM-004n: book the row-sync stamp in the bundle that has to explain it.

The register's evidence cell stopped being this unit's prose the moment `scenario-register-row-sync.mjs --apply`
re-scored the row from the booked artifact: it now reads `github-actions run 51328166350 (line5-browser-witness)`,
the shape 82 other CI rows in that file carry, and root_cause reads `verified-ci-witness`. A reviewer holding only
the bundle would otherwise find a transcript name in the matrix row and none in the register row and assume one of
them drifted. So the bundle says which instrument wrote which cell, ships the verifier patch that changed the
question, and keeps `scenario-register-row-sync.mjs`'s own output where it was printed.

Applied by: `py -3 patch_bundle_stamp.py`, before `bundle.py`.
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
    r'''    "patch_stdout.py", "patch_legs_provenance.py", "patch_verify_claims.py", "patch_bundle_extras.py",''',
    r'''    "patch_stdout.py", "patch_legs_provenance.py", "patch_verify_claims.py", "patch_booked_cell.py",
    "patch_bundle_extras.py", "patch_bundle_stamp.py",''',
    "keep-the-stamp-patchers",
)

sub(
    r'''  written at, and main landed under this branch repeatedly while the row was being booked.''',
    r'''  written at, and main landed under this branch repeatedly while the row was being booked.
  The register's evidence cell is the one booked place this unit does not own: once the witness run existed,
  `scenario-register-row-sync.mjs --apply` re-scored the row from `witness_ci51328166350.json` and rewrote that cell
  to `github-actions run {f['booked_ci']} (line5-browser-witness)` with root_cause `verified-ci-witness`, which is
  what every other CI-stamped row in the file reads. `verify_head_claims.py` was asking the cell for a transcript
  filename, so `patch_booked_cell.py` re-points that one question at the stamp the tool writes - a stronger claim
  than a filename - while the matrix row and the harness header keep naming `{f['booked_log']}` and
  `{f['booked_artifact']}` where prose is hand-written.''',
    "stamp-sentence",
)

P.write_text(t, encoding="utf-8", newline="")
compile(P.read_text(encoding="utf-8"), str(P), "exec")
print("bundle.py accounts for the row-sync stamp")
