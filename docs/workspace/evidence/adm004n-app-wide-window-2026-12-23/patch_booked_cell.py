"""ADM-004n: ask the stamped register row for the stamp the tool writes, not for a transcript name I wrote by hand.

`scenario-register-row-sync.mjs --apply` owns the register's `evidence_source` cell: the moment the row is stamped it
rewrites that cell to `github-actions run 51328166350 (line5-browser-witness)`, which is the shape 82 other rows in
the same file carry. `verify_head_claims.py` was asking that cell for `witness_ci51328166350.log` - a sentence this
unit wrote before the stamp existed - so the gate failed on the row becoming *more* authoritative, and the next unit
that re-syncs the row would inherit the same false failure. The file citation belongs where prose is hand-written: the
matrix row, the decision entries and the harness header all name it. What belongs in the register cell is the lane's
own stamp, so that is what the verifier now requires, verbatim, lane included.

Applied by: `py -3 patch_booked_cell.py`, before `verify_head_claims.py`.
"""

from pathlib import Path

P = Path("D:/Temp/adm004n/verify_head_claims.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str) -> None:
    global t
    assert t.count(old) == 1, f"{tag}: {t.count(old)} matches"
    t = t.replace(old, new)
    print("applied", tag)


sub(
    r'''    NEEDS = {
        "v26-window-traceability-and-acceptance-matrix.md": list(quoted) + ["head", "witness", "run"],
        "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv": ["head", "witness", "run"],''',
    r'''    # the register's evidence cell is not hand-written prose: `scenario-register-row-sync.mjs --apply` rewrites it to
    # the lane stamp every other CI row in the file carries, so asking it for a transcript filename makes the gate
    # fail the moment the row becomes more authoritative. The stamp is the stronger claim, so ask for that instead.
    NEEDS = {
        "v26-window-traceability-and-acceptance-matrix.md": list(quoted) + ["head", "witness", "run"],
        "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv": ["head", "stamp", "run"],''',
    "register-needs-stamp",
)

sub(
    r'''            elif want == "witness":
                assert witness["booked_log"] in body, (name, witness["booked_log"])''',
    r'''            elif want == "witness":
                assert witness["booked_log"] in body, (name, witness["booked_log"])
            elif want == "stamp":
                lane = "github-actions run " + str(witness["booked_ci"])
                assert lane in body, (name, lane)
                assert "(line5-browser-witness)" in body, (name, "the stamp must name the lane")
                assert "CI stamp pending" not in body, (name, "the row is stamped; the placeholder must be gone")''',
    "stamp-branch",
)

P.write_text(t, encoding="utf-8", newline="")
compile(P.read_text(encoding="utf-8"), str(P), "exec")
print("verify_head_claims.py reads the register's stamped evidence cell")
