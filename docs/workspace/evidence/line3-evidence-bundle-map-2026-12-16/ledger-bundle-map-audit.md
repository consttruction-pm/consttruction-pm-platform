# Evidence-bundle traceability: naming the 29 witness directories no ledger row pointed at

Line 3, 2026-12-16. Branch `docs/line3-evidence-bundle-map-2026-12-16` from `origin/main` at
`f30c00432`, the squash-merge of PR #2492. Ownership is the audit documents and this line's audit
tools only: the change touches the acceptance matrix and this bundle, and no product file.

## 1. The gap, stated as a measurement

PR #2492 closed five ledger rows against merged reality and, in doing so, produced a list of witness
directories that sit on `main` with nothing in the matrix pointing at them. That list was never
carried into the file. This unit closes the traceability gap, not a capability gap: no status token
moves, and no row comes closer to `VERIFIED`.

Measured at `origin/main` `f30c00432` by `ledger-bundle-map.py --ref origin/main`
(`ledger-bundle-map-main.txt`):

```
bundles_dated_2026-12-10_or_later=48
named=19 absent=29
absent_by_owner=by matrix ids:2 command-bar line:6 governance ledger:1 line 5:7
                matrix row DOC-002:1 matrix row RES-007:1 scenario line:10 unattributed:1
absent_with_matrix_ids=6 of 29
absent_landing_commits_docs_only=5
```

## 2. How each bundle is dated, described and attributed

The census is derived from the repository, not from memory or from a hand-typed list:

  * the directory set comes from `git ls-tree -d` at the measured ref, so it is what is on `main`,
    and the bundle's own directory is excluded because it did not exist at that ref;
  * `git log --diff-filter=A --reverse` gives the commit that added each directory, its date, its
    subject, and the PR number in that subject;
  * `git show --name-only` for that commit gives the source paths touched, collapsed to three levels
    and reported as `docs-only` when the landing commit carried no code;
  * matrix row ids are collected from filenames and from markdown inside the bundle (capped at 60
    files and 40 KB per file) and then intersected with the ids that actually exist in section 2 of
    the matrix, so a stray `REF-999` in a log line cannot invent a row;
  * "named" means the directory name appears somewhere in the matrix text at that ref.

Attribution follows a strict evidence order (`attribute()` in the script): the directory's own name,
then the `scNN-` prefix that is the scenario fix log's unit numbering, then a `CB-` or `STR-` token
in the landing commit's subject (each prefix verified to exist in the register it is mapped to), then
the governance ledger's `register(...)` subject form, then a row id that opens the subject, then ids
found inside the bundle. Anything past that stays `unattributed`. One does:
`workbook-roundtrip-2026-12-14` (#2442, 3 files, `tests` and `src/construction_pm/importing`). Its
name, contents and landing commit say nothing a row or register can be matched to, so the appendix
lists it as unowned rather than smoothing the gap over.

Two bundles - `gantt-browser-witness-2026-12-14` (#2454) and
`workbook-browser-witness-2026-12-14` (#2464) - are attributed only by the ids inside them
(`REF-003`, and `REF-001`/`REF-002`/`REF-003`). Those rows belong to line 2. This unit names them and
their owner; it does not edit line 2's requirement rows, because a row's evidence cell belongs to the
line that owns it.

## 3. What was written

Section 2.2 (`### 2.2 Evidence bundles on `main` that no requirement row named`) is inserted before
the section 3 anchor, and carries the emitted table verbatim: 6 columns, 29 data rows, 4,834 bytes,
working-copy digest `069c99552ecb`. One section 2.1 history row records the entry. Both are produced
by `ledger-appendix-splice.py`, which builds the whole file in memory, asserts before it writes, and
refuses to run twice (`VERDICT=REFUSED`), the discipline recorded in the reconcile bundle's
`ledger-replay-note.txt` after an earlier tool truncated the file by rebuilding it from one block.

Against `origin/main` the diff is `64 0` - sixty-four added lines, none deleted, none replaced -
arriving as two insertion runs of 1 and 63 lines. The requirement table is byte-identical; the
history table is the base table with exactly one row at the top.

## 4. Controls

`ledger-map-gate.py` runs them in one transcript (`ledger-map-gate.txt`, `VERDICT=GREEN`, exit 0):

| Control | Instrument | Result |
|---|---|---|
| compile sweep, 4 instruments | gate step 1 | `COMPILE_SCANNED=4 COMPILE_FAILED=0` |
| matrix shape | `ledger-verify-matrix.py` from the reconcile bundle | `main_rows=104 main_shape_problems=0`, `history_rows=117 history_shape_problems=0`, `TOTALS status_rows=104 open=94`, GREEN, exit 0 |
| additive-only scope | `ledger-map-scope.py` | `deleted_or_replace_regions=0`, appendix block equals the emitted table, GREEN, exit 0 |
| planted mutations | same, five cases | `negative_controls_caught=5 of 5`; retoken, row deletion, appendix reword, anchor rename and a Persian insertion are each caught |
| control isolation | same | `matrix_untouched_by_controls=True` (byte compare after the mutations) |
| glyph hygiene | gate step 7 | zero script/Arabic-Indic codepoints in the eight authored files; `arabic_or_cjk_lines base=11 head=11 newly_added=0` |
| census pair | gate step 5 | `named=19 absent=29` at `origin/main`, `named=48 absent=0` in the spliced tree |
| determinism | gate step 6 | re-emit against `origin/main` reproduces `bundle-appendix.md` byte for byte (4,834 bytes) |
| comparator not blind | gate step 6 | one planted byte makes the re-emitted table differ |
| ownership | gate step 8 | the sixteen paths this branch authored, all of them the matrix or this bundle; `outside_line3_ownership=none`. Main moved twice while this unit was being gated - `de89f2420` (PR #2481, deployment registers) and `eb71f9b38` (PR #2484, CB-37) - and neither touches a ledger path: both leave the matrix blob at `44495558c226`, and neither adds a dated evidence bundle, so the census re-run against the newest main still reads `named=19 absent=29` with the same owner split. The ownership step therefore measures from the merge-base `f30c00432`, not from `origin/main`, so other lines' newer commits are not counted as this branch's edits. |

## 5. Disclosures

The counts count themselves. "Named" is a property of this file's text, so the same instrument
reports `absent=29` at `--ref origin/main` and `absent=0` in the spliced tree; both readings are
committed, each beside the ref it was taken at. The appendix therefore proves that every one of the
29 has a named owner and a landing PR, not that any new witness was produced.

The earlier unit's scope control now reports CHECK, and that is drift rather than a red.
`ledger-matrix-scope.py` assumes its own five history rows are the only ones above the copied tail;
this row sits above them, so its window misaligns (`history_tail=112 base=116`,
`history_content_preserved=False`) while still finding `main_rows_touched=0`. The verbatim re-run is
`ledger-reconcile-scope-rerun.txt` and the explanation is `ledger-scope-drift.txt`. Note also that
the tool exits 0 while printing CHECK: the verdict string is the signal, not the exit code, which is
why this gate greps for it.

Nothing here retires a blocker. The Chromium walk, the deployed click behind Vercel SSO, and the
owner decisions on TOOLS-006 and `resolve_site_launchable` are unchanged; `tests/test_v26_matrix_shape.py`
is still owed the owner's nod, since the product test tree is not line 3's to add.

## 6. What "landed" will mean here

`ledger-map-landing-proof.py` predicts the merge before it is claimed and proves it after, in five
checks, because the simple form of the claim is false on this branch: main moved twice, so a squash
merge lands a tree that is strictly larger than `5c50444e5`'s. The instrument therefore asserts that
the landed tree equals the `merge-tree` prediction taken immediately before the merge, that the matrix
blob on landed main is the `b1220a79a56c` the gate recorded, that all seventeen authored paths carry
identical blob digests, that main's own delta since the merge-base touches none of them, and that the
matrix delta on landing is `+64 -0`. Its control compares the landed blob against the superseded
`44495558c226`: the check must report a mismatch there, or it is not a check. The head is read live
from `gh pr view --json headRefOid` rather than pinned in the file, which is the correction recorded in
the reconcile bundle's `ledger-landing-prediction.txt`. Post-merge transcripts cannot be committed to a
merged branch, so they travel as a PR comment.

