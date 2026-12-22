# Line 3 - THR-001a: Help's inclusive breach algorithm is the shipped one (unit 12)

Date: 2026-12-22. Line 3 (Help v26 audit and coverage matrix). Branch
`feat/line3-thr001a-threshold-breach`, based on `a2ed959c8` (landed unit 11, PR #2672) with the landed
row-shape gate (PR #2677, main `1978fa6fe`) folded as `9bc658457`.

## Help v26 basis

Engineering Guide `G57535-02`, Administration > Thresholds, printed p. 45 of 61 (the footer `Page 45 of
61` sits on `docs/reference/help/engineering-v26/pages.txt:16813`):

- `:16786-16788` - "In the Lower Threshold and/or Upper Threshold fields, type a numeric value. To
  identify issues, project data is evaluated using a less than or equal to algorithm for the lower
  threshold value and a greater than or equal to algorithm for the upper threshold value."
- `:16789-16791` - the worked example that follows it: a Start Date Variance issue is expected "if an
  activity starts one or more days early or three or more days late", specified as "a lower threshold of
  -1 and an upper threshold of 3". A reading of exactly -1 or exactly 3 is therefore an issue, not a
  normal value.

Two passages on the facing printed page (p. 44 of 61, footer at `:16761`) agree, and the second is the
most direct statement of the rule:

- `:16738-16741` - "After you define a threshold, you can monitor it to identify any issues associated
  with it. For example, you may set a threshold using the Total Float parameter. If the lower threshold
  value is 1d and the upper threshold value is 10d, an issue is generated for any activities that have a
  total float less than or equal to 1d or more than or equal to 10d."
- `:16752-16753` - "An issue is automatically generated when a threshold parameter is equal to or less
  than the lower threshold value, or equal to or greater than the upper threshold value."

One more, from the baseline-update options on printed p. 78 of 187 (footer at `:32085`):

- `:32062-32065` - "a UDF that describes an issue triggered by a deviation in a cost variance threshold".
  Help's own wording makes a deviation *trigger an issue*; nowhere in the corpus does a deviation land in
  a lesser state first.

Searched and absent, measured so the claim is checkable rather than asserted: a case-insensitive scan of
the `latin-1` corpus (43,090 lines, 2,947,363 bytes) finds `deviation` exactly once, at `:32064`. There is
no deviation level, warning level or severity ladder anywhere in the threshold text. `:16743` offers only
"assign priority levels to thresholds", which is a routing property, not a classification of a breach.

## What the shipped code did

`evaluate_threshold_level` in `src/construction_pm/threshold_persistence.py` compared strictly on both
sides (`observed < lower`, `observed > upper`), so a value sitting exactly on a bound read `normal`. It
also returned `"warning"` whenever `issue_level` was set below the deviation - and because `issue_level`
is optional, a threshold stored without it could breach forever without ever identifying an issue. That
second half is the state Help does not describe: `:16752-16753` says a threshold at or past the bound
*generates an issue*.

## What ships now

1. The predicate is inclusive on both bounds: `observed <= lower` / `observed >= upper`.
2. A breach of a threshold that carries no `issue_level` identifies an `issue`, matching `:32062-32065`
   and `:16752-16753`.
3. The `warning` band survives where `issue_level` is configured and the deviation is below it. That band
   is CUBI shipped state, not a Help claim, and deleting it would be a wider change than this clause
   needs. It stays a named residual: `warning_level` is validated (`issue > warning`,
   `threshold_persistence.py:136-138`) and still does not classify anything.

## Witnesses

- Predicate: `src/construction_pm/threshold_persistence.py:295-306`, whose docstring names the four Help
  passages it implements.
- `tests/test_threshold_sqlite_store.py` - two flipped expectations plus boundary cases: the row that used
  to read `normal` at exactly its upper bound now reads `warning` (`:94-98`), a lower-only threshold reads
  `warning` at exactly its bound (`:108`), and a band-free threshold reads `issue` both at and past the
  bound while a value strictly inside stays `normal` (`:115-117`).
- `tests/test_threshold_application.py` gains `test_monitor_reads_the_bound_itself_as_a_breach` (observed
  100 against `upper_threshold=100` is no longer a clear reading) and
  `test_monitor_identifies_an_issue_for_a_band_free_breach` (the first breach raises `THR-TH-1-R1`, the
  following breach raises nothing new - one issue per breach, not one per run).
- Runs on this tree: threshold suite **22 passed** in 15.58 s against a pre-change baseline of **20
  passed** - the difference is the two new monitor tests, and no pre-existing expectation had to be
  widened beyond the two deliberate flips. The derived set of every `tests/*.py` that mentions
  `threshold` (22 files, by grep not by hand) is **557 passed, 6 skipped** in 269.59 s.
- Mutation control (`D:/Temp/line3-thr001a/mutate_thr001a_control.py`): each mutant splices one clause
  back to its shipped-before form, runs the two witnessing files, and restores -
  `M1_strict_lower rc=1 1 failed, 14 passed`, `M2_strict_upper rc=1 3 failed, 12 passed`,
  `M3_band_free_back_to_warning rc=1 2 failed, 13 passed`, `RESTORED True sha=99a775e97`.
- The unit-11 lesson applied in advance: the local python gate greps `tests/*.py`, so
  `tests/integration/*postgres_live.py` never runs on this host, and CI is the only place those legs
  execute. All four Postgres monitor assertions were therefore read for strict-boundary premises before
  the flip, and every one sits inside its bound:
  `test_engineering_acceptance_postgres_live.py:764` (observed `750`, upper `1000.00`),
  `test_cubi_database_operationalization_postgres_live.py:1355` (observed `0`, upper `9`), `:1425`
  (observed `250`, upper `1000.00`) and `:5260` (observed `750`, upper `1000.00`), all asserting `normal`.
  `evaluate_threshold_level` is called directly by exactly one file,
  `tests/test_threshold_sqlite_store.py`.
- Fold and matrix. Main moved by three paths while this unit was in flight (PR #2677: the matrix, its
  register, the new census test), none of them a product file, so the threshold legs carry and only the
  shape instruments needed re-running on the merged tree - `tests/test_matrix_row_shape.py` **4 passed**
  with this unit's §2.1 row and its rewritten row 96 in place, and `ledger-verify-matrix.py`
  `main_rows=105 main_shape_problems=0`, `history_rows=202 history_shape_problems=0`, `VERDICT=GREEN`.
  `build-help-coverage-matrix.mjs --check` still reports `974 Help topics`. Requirement row THR-001 keeps
  `WIRED_WRITE`; its proof cell now states the inclusive bound rule with both citations and names the
  `warning_level` residual, and a dated §2.1 row carries the figures above.

## Residuals and status

`WIRED_WRITE` stays. This unit moves the level rule and its witnesses; it does not claim a browser walk
of the Thresholds window, and THR-001's live monitor witness belongs to whichever row takes one. Named
residuals: `warning_level` does not classify (Help defines no warning band at all, so this is CUBI state
beyond Help rather than a Help claim left unimplemented), and the manual-monitoring and three-parameter
limits of the row are untouched here.
