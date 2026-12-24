"""ADM-004n: let the booked rows cite the contract legs by their transcript, the way they already cite plants and typecheck.

`verify_head_claims.py` censuses every nine-hex token the three booked places print and requires each commit token to be
an ancestor of the head the PR merges. It is right to: `3cab9f6da` is the checkout the legs ran on, and rebase #14
rewrote that commit out of the branch, so the sha the row printed resolved to an object a reviewer cannot reach from
this PR - while the sentence beside it already promised the opposite rule for the typecheck and the plants ("cites
them by transcript rather than by sha"). The transcript is the durable citation here: `legs_head.log` ships in this
unit's evidence bundle and prints `head=3cab9f6da` beside the two exit codes, so the provenance stays checkable and
the row stops pointing at a commit that no longer belongs to it.

Applied by: `py -3 patch_legs_provenance.py`, before `rebook_docs.py`.
"""

from pathlib import Path

P = Path("D:/Temp/adm004n/rebook_docs.py")
t = P.read_text(encoding="utf-8")

OLD = (
    '    "apps/web/e2e/harness-selectors.test.mjs (`selectors_final.log`), both measured on this checkout at "\n'
    '    "$legs_run_head - `legs_head.log` keeps that record beside the two exit codes, $selector_legs_base selector "\n'
    '    "audits at the base too because this unit adds no audit of its own. The typecheck and the nine mutation "\n'
    '    "plants ran before the last rebase, on a head the rebased branch does not carry, so the row cites them by "\n'
    '    "transcript rather than by sha: '
)
NEW = (
    '    "apps/web/e2e/harness-selectors.test.mjs (`selectors_final.log`), both measured on a checkout the last "\n'
    '    "rebase rewrote: `legs_head.log` prints that head beside the two exit codes, so the row cites the "\n'
    '    "transcript rather than a sha this branch no longer carries. $selector_legs_base selector audits at the "\n'
    '    "base too because this unit adds no audit of its own, and the typecheck and the nine mutation plants ran "\n'
    '    "the same way before that rebase, cited by transcript too: '
)
assert t.count(OLD) == 1, t.count(OLD)
t = t.replace(OLD, NEW)
print("legs provenance moved onto its transcript")

# and a rewritten-out head must now fail the stale census rather than slip back in through a template
OLD_S = '    "unchanged product code moved", "count_marks.py prints",\n'
NEW_S = (
    '    "unchanged product code moved", "count_marks.py prints",\n'
    '    # heads this branch carried before rebase #14 rewrote them out: resolvable in the local object store, not\n'
    '    # from the PR, so the booked rows may name them only through a transcript that ships in the bundle\n'
    '    "3cab9f6da", "ae7d81b07", "268094f02", "116c56c39",\n'
)
assert t.count(OLD_S) == 1, t.count(OLD_S)
t = t.replace(OLD_S, NEW_S)
assert "$legs_run_head" not in t, "the placeholder still resolves into the row"
P.write_text(t, encoding="utf-8", newline="")
compile(P.read_text(encoding="utf-8"), str(P), "exec")
print("rebook_docs.py patched and compiles")
