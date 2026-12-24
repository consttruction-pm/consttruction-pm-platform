"""ADM-004n: fold the contract-leg provenance into the two rows it describes, and stop naming a rewritten head.

The measured table printed the legs twice: rows 40-41 carried the counts and a fifth row carried the same two figures'
provenance, "re-run on this checkout at 3cab9f6da". That row is wrong twice over - a reader meets the counts before
the caveat, and `3cab9f6da` is the head rebase #14 rewrote out of the branch, so the PR would point at a commit that
cannot be opened from it. `verify_head_claims.py` now fails any *booked* place that prints such a token, and the same
rule belongs here: the row names `legs_head.log`, which ships in the bundle and prints that head beside the exit codes.

Applied by: `py -3 patch_prbody2.py`, before `pr_body.py`.
"""

from pathlib import Path

P = Path("D:/Temp/adm004n/pr_body.py")
t = P.read_text(encoding="utf-8")


def sub(old: str, new: str, tag: str) -> None:
    global t
    assert t.count(old) == 1, f"{tag}: {t.count(old)} matches"
    t = t.replace(old, new)
    print("applied", tag)


sub(
    '''| contract legs, `workspace-administration.test.ts` | {f["dialog_legs"][0]} pass / {f["dialog_legs"][2]} fail ({f["legs_before"]} at the base, so this unit's commit added {f["legs_added"]}) |
| selector audits, `harness-selectors.test.mjs` | {f["selector_legs"][0]} pass / {f["selector_legs"][2]} fail (unchanged from the base's {f["selector_legs_base"]}: this unit adds no audit) |''',
    '''| contract legs, `workspace-administration.test.ts` | {f["dialog_legs"][0]} pass / {f["dialog_legs"][2]} fail ({f["legs_before"]} at the base, so this unit's commit added {f["legs_added"]}) - measured on the checkout `legs_head.log` prints at its head, which the last rebase rewrote out of the branch |
| selector audits, `harness-selectors.test.mjs` | {f["selector_legs"][0]} pass / {f["selector_legs"][2]} fail (unchanged from the base's {f["selector_legs_base"]}: this unit adds no audit) - same transcript, same checkout |''',
    "leg-rows-merged",
)

sub(
    '''| contract legs + selector audits | re-run on this checkout at {f["legs_run_head"]} (`legs_head.log` records the head beside the two exit codes) |
''',
    "",
    "drop-duplicate-row",
)

P.write_text(t, encoding="utf-8", newline="")
compile(P.read_text(encoding="utf-8"), str(P), "exec")
print("pr_body.py carries one provenance per figure")
