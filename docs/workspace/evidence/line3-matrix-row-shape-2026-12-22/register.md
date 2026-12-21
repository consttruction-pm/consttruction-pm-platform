# Line 3 - matrix row-shape gate and the one row it catches (unit 13, hygiene)

Date: 2026-12-22. Line 3 (Help v26 audit and coverage matrix). Branch `feat/line3-matrix-row-shape`,
based on `a2ed959c8` - the landed unit 11 (COST-001, PR #2672). Every figure below was run on this tree.

## Why this unit exists

The acceptance matrix at `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`
is machine-read by this line's own tools, and the one instrument that checks its shape is
`docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/ledger-verify-matrix.py`. On the base head it
prints:

```
main_rows=105 main_shape_problems=0
history_rows=200 history_shape_problems=0
TOTALS status_rows=105 open=87
VERDICT=GREEN
```

Both of its scans start at a named header (`| ID | Requirement |`, `| Date | ID |`) and `break` at the
first line that does not begin with a pipe, so it reads 305 rows out of the file's 386 and 2 of its 8
tables. A whole-file census (`D:/Temp/line3-hygiene/check_matrix_shape.py`, scratch) on the same tree
reports `matrix_lines=750 tables=8 row_shape_violations=1`, the one violation being:

```
BAD line=185 cells=3 expected=4 | 2026-12-20 | ADM-004d (Change the global code separator, Help-topic ...
```

That row is 3,474 characters long, ends `... No live-browser witness was run.` and carries four
unescaped pipes where a closed row of its table carries five - the row directly above it, line 184,
carries five. Its Evidence cell was written but never terminated.

## What the defect is, and what it is not

Measured rather than assumed, because the honest framing is narrower than the instinct:

- `ledger-verify-matrix.py` splits rows with `CELL.split(line.strip().strip("|"))`, which strips a
  leading pipe and needs no closing one. Run on the base head it returns **four** cells for line 185 -
  `2026-12-20`, the 87-character ID, the 110-character status, and the 3,256-character Evidence text
  intact in the last one. So no tool in the repo silently lost that column.
- `build-help-coverage-matrix.mjs` is not a consumer of this file at all. Its declared inputs are
  `outline.json`, the keyboard and context-menu matrices, the E2E suite TSV and
  `help-topic-verdicts.tsv` (`:38-45`), which is why the 974-topic ledger was never at risk here.
- `scripts/verify_help_traceability.py` and `scripts/generate_master_page_matrices.py` read
  `docs/traceability/*.json`, not this markdown.
- 57 code files name the matrix path - the line-3 evidence bundles and three `apps/web/e2e` specs - and
  none of them is changed by this unit. No committed test read the matrix before this unit: the three
  that mention it (`tests/test_tracking_layout_model.py`, `tests/test_tracking_layout_store.py`,
  `tests/test_witness_report_gate_contract.py`) carry the path in a docstring only.

So what ships is a shape invariant, not a data-recovery fix. It still matters: a reader written to the
closed-row convention - `line.split("|")` then drop the outer empty fields, the natural way to parse a
table whose separator has five pipes - loses this row's Evidence cell, and nothing in the repo would
have noticed.

## What ships

1. `tests/test_matrix_row_shape.py` (new) - a census of the whole file that derives each table's
   expected cell count from its nearest preceding separator row, resets on a blank line, and does not
   count an escaped `\|` inside a cell as a boundary. No table sizes, no row-count constant, no exception
   list. Three of its four tests are controls on the instrument: a planted unclosed row must be
   reported, an escaped pipe must not be, and the repair path must close an unclosed row while leaving a
   genuinely too-wide row flagged.
2. The repair - one appended ` |` on the ADM-004d row, by
   `D:/Temp/line3-hygiene/repair_adm004d_row.py`, which refuses to write unless the target is that row,
   is the only line that changes, grows by exactly two characters, and keeps the file's CRLF shape.
3. A section 2.1 row recording this unit, inserted by `D:/Temp/line3-hygiene/add_section_row.py`, which
   refuses to write unless the insertion point is the separator, the new row carries exactly five
   unescaped pipes and no escaped ones, and the repaired ADM-004d row is present and closed.

## Witnesses

- Repair, check mode: `PLAN line 185 chars=3474->3476 crlf=True lines_changed=[185]`.
- The matrix diff for the whole unit is `git diff --numstat` = **2 added, 1 deleted** - the ADM-004d line
  rewritten (+2 characters) and one new row - and `git diff --word-diff` on the repair alone is a single
  `+|`. File goes 779,255 -> 780,159 bytes (the 902-character row plus one CRLF).
- Gate against the unrepaired file in a sandbox copy of the matrix: `1 failed, 3 passed`, the failure
  being the real defect at line 185 and all three controls passing. Same copy repaired: `4 passed`.
- Committed run on this tree: `tests/test_matrix_row_shape.py` **4 passed**; with the three tests that
  name the matrix, **59 passed** in 2.39 s.
- No regression in the older instrument: after the repair and the inserted row it still prints
  `main_rows=105 main_shape_problems=0`, `history_rows=201 history_shape_problems=0`,
  `TOTALS status_rows=105 open=87`, `VERDICT=GREEN`.
- Derived ledger untouched: `build-help-coverage-matrix.mjs --check` -> `coverage ledger matches its
  inputs: 974 Help topics`.
- `git diff --name-only origin/main HEAD` lists three paths - this register, the matrix, the new test -
  so no client file and no `apps/web` file moves, and the client legs carry from `a2ed959c8` unchanged.

## Residuals and status

No requirement row changes status: this is instrument and document hygiene, not Help parity, and it
claims no window verification and runs no browser walk. Named residual -
`ledger-verify-matrix.py` still scans two of eight tables and stops at the first gap, so it remains
blind to the six tables this census now covers; retiring or widening it belongs to whichever unit next
reworks that evidence bundle, and this unit leaves it running so its other verdicts (status histogram,
the six watch-list rows) stay available.
