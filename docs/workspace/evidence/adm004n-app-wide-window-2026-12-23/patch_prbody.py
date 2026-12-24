"""ADM-004n: make the PR body say what the booking actually is, and where each figure was measured.

The body still describes the pre-rebase state of its own prose ("it now names `witness_final.log`") and prints two
rows - typecheck and plants - as if they were measured on the head the walk served. Neither is true once the booking
moves to an Actions witness: the header names `witness_ci<run>.log` beside its artifact, and the plant/typecheck
transcripts are byte-identical copies from a head the rebased branch does not carry. Both facts are already in
`rebook_facts.json` (`booked_log`, `booked_artifact`, `legs_run_head`, `typecheck_twins`), so the body reads them
instead of retyping them, and the table says which head each row was taken at.

Applied by: `py -3 patch_prbody.py`.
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
    "## Measured on this head\n",
    "## Measured, each figure at the head it was taken at\n",
    "table-heading",
)
sub(
    "| `npm run typecheck` | clean |\n| mutation plants | {f[\"plants\"][\"red\"]} RED / {f[\"plants\"][\"still_green\"]} STILL GREEN / {f[\"plants\"][\"skip\"]} SKIP |\n",
    "| `npm run typecheck` | clean, `tsc --noEmit` printing no diagnostics - byte-identical to the "
    "{f[\"typecheck_twins\"]} earlier transcripts in the bundle; taken before the last rebase, and this PR's own "
    "Actions Typecheck leg re-measures the merged tree |\n"
    "| mutation plants | {f[\"plants\"][\"red\"]} RED / {f[\"plants\"][\"still_green\"]} STILL GREEN / "
    "{f[\"plants\"][\"skip\"]} SKIP, taken at the same pre-rebase head; `plants_final.log` prints the three product "
    "blobs it reddened ({f[\"plant_blob_line\"]}), which are the three this tree carries |\n"
    "| contract legs + selector audits | re-run on this checkout at {f[\"legs_run_head\"]} (`legs_head.log` records "
    "the head beside the two exit codes) |\n",
    "table-provenance",
)
sub(
    "header named a walk and a head that several rebases had rewritten out of the branch, so it now names `witness_final.log` and its artifact in the evidence\ndirectory;",
    "header named a walk and a head that several rebases had rewritten out of the branch, so it now names "
    "`{f[\"booked_log\"]}` beside `{f[\"booked_artifact\"]}` in the evidence directory - the Actions witness of run "
    "{f[\"booked_ci\"]} - and keeps the local walk that found the defects beside it as an earlier pass;",
    "header-sentence",
)
sub(
    "Both sides of the comparison ship here - the CI witness in\n`witness_ci{f[\"ci_run\"]}.json`, the local walk in `witness_final.json`, and `read_marks.py` printing the two out of\nthose files into `marks-census.log`",
    "Both sides of the comparison ship here - the booked witness in\n`{f[\"booked_artifact\"]}`, the pass that disagrees with it in `{f[\"other_artifact\"]}`, and `read_marks.py`\nprinting the two out of those files into `marks-census.log`",
    "pairmove-sentence",
)
P.write_text(t, encoding="utf-8", newline="")
compile(t, str(P), "exec")
print("pr_body.py retargeted")
