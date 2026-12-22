# Unit 19 — HS-001: harness↔register census gate (2026-12-22)

Line 3's mandate over the coverage matrix includes the e2e register. Unit 18 (PUB-001w) found a harness
that had been on main for three weeks with no CI witness and no register row, and asked why nothing
compared the two lists. Nothing did. This unit installs the comparison.

Base: `origin/main` = `803dbd60a`. Branch: `feat/line3-harness-register-census`. PR: #2712. The branch was
then merged forward to `38686dd07` (ADM-004l, #2711), which is what put the second witnessed row in it; see
"Caught the same day".

## Measured before any edit

| Reading | Value | Where |
| --- | --- | --- |
| Files the CI would treat as harnesses | 127 | `apps/web/e2e/*-v26.mjs`, the pattern at `.github/workflows/line5-browser-witness.yml:124` |
| Rows in the register | 84 | `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` |
| Harnesses with no row | 45 | difference of the two sets |
| Rows naming a file outside the glob | 2 | `activities-v26-scenarios`, `launcher-reference-project` |
| `register row N` citations in the matrix | 1, and it was false | ADM-004k cited row 84 for `code-separator-ceilings-v26`; row 84 is `ws011-tab-groups-v26` and that harness had no row |
| Rows failing a `scenarios == passed+failed` triple | 27 of 84 | measured, and deliberately **not** gated (see Not claimed) |
| Harnesses writing evidence outside their own artifact directory | 5 | `adm006-industry-tab-v26`, `admin-time-abbreviations-v26`, `comparisons-window-v26`, `help-online-preference-v26`, `schedule-population-v26` |

The last row was confirmed live rather than inferred: dispatching `help-online-preference-v26.mjs`
(run 51046911795) completed the browser leg and then failed with
`VERDICT refused reason=no_evidence_json`, because the harness writes to
`join(artifactsDir, "help-online-preference")` (`:57`) while the verdict step judges
`apps/web/e2e/artifacts/<harness>`.

## What shipped

1. `tests/test_e2e_harness_register_census.py` — new gate, 15 tests, pure python (no node dependency, so it
   runs in the ConstructionPM CI python matrix). Universe derived from the directory; the gate also re-reads
   the workflow and goes red if its discovery glob changes, so it cannot certify a stale universe. Register
   integrity: header names, 11 columns per row, no duplicate `spec`. Pinned sets in both drift directions.
2. Register row for `code-separator-ceilings-v26` — created empty, then **written by the instrument** from a
   downloaded artifact: `VERIFIED 6 0 6+0-6 github-actions run 51048871541 (line5-browser-witness)`.
3. `scenario-register-row-sync.mjs` — the harness added to its list, and a real defect fixed: control mode
   scored `TARGETS[0]` whether or not that harness had an artifact in `--artifacts`, so an unscoped
   `CB53_SYNC_CONTROL=1` run crashed with `ERR_INVALID_ARG_TYPE` in `readFileSync` instead of printing the
   seven verdicts. It now selects the first harness that has one, and refuses with a stated reason if none does.
4. Matrix — ADM-004k's false citation rewritten to name the run, and a §2.1 head row `HS-001` recording the
   census, the ratchet rule, and the booked findings.

## Caught the same day

Merging `origin/main` into the branch, to keep #2712 away from a stale base, brought ADM-004l's
`apps/web/e2e/admin-preferences-three-tabs-v26.mjs` (landed by #2711, `38686dd07`) into the census universe.
The gate went red with exactly one name:

```
1 harness(es) differ from the pinned unregistered set - newly added without a register row:
['admin-preferences-three-tabs-v26']; now registered, so delete them from UNREGISTERED_BASELINE in this PR: []
```

That is the case this line was created for, arriving 24 hours after the instrument: a harness with a matrix
row claiming a served-browser witness and no register row, so nothing tied the claim to an artifact. ADM-004l
is another line's unit, so its files were not edited. What line 3 owns is the ledger, so the harness was
**registered rather than pinned**: a witness dispatched on this branch's ref (run 51054979471), its artifact
downloaded, and `scenario-register-row-sync.mjs` asked to score its row from that artifact. It was not certifiable at
first - the instrument compares `--head` as a full sha and refused `9cf7f5c04` against the artifact's
`9cf7f5c0473e...` with `gitHead ... is not the witnessed head` - which is the refusal working, not a bug: a
short sha cannot be matched against a pinned commit, so the run was re-issued with the 40-character head and
the row written.

Merging PUB-001w (#2709) into the same branch then fired the **other** half of the ratchet: it reported
`now registered, so delete them from UNREGISTERED_BASELINE in this PR: ['project-website-v26']`, because that
unit had given the harness a row while this PR was open. Both halves therefore ran on real cases inside one
day of the gate landing, and the pin was edited rather than the message ignored.

Net landed census: 128 harness files, 87 register rows, 43 unregistered, 2 phantom. The pin is 43 names, not
44, because two of the original 45 gained rows here and the arrival lost its chance to join.

## Witnesses

| Instrument | Result |
| --- | --- |
| `pytest tests/test_e2e_harness_register_census.py tests/test_matrix_row_shape.py -q` | **22 passed** |
| Citation test **before** the matrix repair | red: `['code-separator-ceilings-v26 cites row 84, which is ws011-tab-groups-v26']` — the gate catches a defect that already exists |
| `gh run view 51048871541` gate line | `FILE code-separator-ceilings-v26/witness.json verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=7da937e7c testedCodeSha=7da937e7c` |
| `scenario-register-row-sync.mjs --only=code-separator-ceilings-v26 --apply` | `APPLIED 1 rows`, `GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head` |
| `gh run view 51054979471` gate line (admin-preferences-three-tabs) | `FILE admin-preferences-three-tabs-v26/witness.json verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=9cf7f5c04 testedCodeSha=9cf7f5c04`, then `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=9cf7f5c04` |
| `scenario-register-row-sync.mjs --only=admin-preferences-three-tabs-v26 --apply` | `ROW admin-preferences-three-tabs-v26 line=87 status=VERIFIED scenarios=6+0-6 evidence=github-actions run 51054979471`, `APPLIED 1 rows`, `GREEN` (that line number was before the #2709 merge appended its row; the row is now data row 87) |
| refusal measured before the row existed | `REFUSE admin-preferences-three-tabs-v26: gitHead 9cf7f5c0473e is not the witnessed head 9cf7f5c04` for `--head=9cf7f5c04` - the instrument will not score a short sha |
| `gh run view 51065488462` gate line (project-delete) | `FILE project-delete-v26/witness.json verdict=GREEN status=passed scenarios=7 pass=7 fail=0 gitHead=fdd7d9150 testedCodeSha=fdd7d9150`, then `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=fdd7d9150` |
| `scenario-register-row-sync.mjs --only=project-delete-v26 --apply` | `ROW project-delete-v26 line=89 status=VERIFIED scenarios=7+0-7 evidence=github-actions run 51065488462`, `APPLIED 1 rows`, `GREEN` (data row 88) |
| `CB53_SYNC_CONTROL=1` (scoped and unscoped, re-run with all three new harnesses listed) | `CONTROL PASS: all 7 planted falsifications were refused` |

Dispatch detail that matters: the witness workflow groups runs per ref
(`concurrency: line5-browser-witness-${github.ref}`, `cancel-in-progress: false`), so two dispatches on
`main` cancel the queued one — measured, run 51046900023 came back `cancelled` with zero jobs. Witnessing
is therefore dispatched against the unit's own branch ref, which also keeps a line-3 dispatch from
displacing another line's queued run on `main`.

## Booking the two-way ratchet

`UNREGISTERED_BASELINE` shrank from 45 to 44 in this PR, which is the ratchet demonstrating it moves. Main then
grew two harnesses (`admin-preferences-three-tabs-v26` from #2711, `project-delete-v26` from #2708) and
PUB-001w landed a row for `project-website-v26`, so the pin travelled 45 -> 44 -> 45 -> 46 -> 43 while each case
was answered by writing a row rather than by widening the list. The 43 that remain stay unregistered because
witnessing each costs a CI dispatch and a green artifact, and a row without an artifact is precisely the
unproven claim this line was created to delete. Several of them already have CI artifacts on main; harvesting
those needs no dispatch, which is the next unit.

## Not claimed / not done

- No claim that any of the 43 remaining harnesses passes, or that any of them fails.
- The `scenarios` triple is **not** gated: 27 of the 84 rows measured on `803dbd60a` disagree with it for
  recorded reasons (a sentinel
  row counted in `fail`, a pre-convention `passed` counting spec files). Inventing the rule now would
  rewrite 27 evidence statements. `scenario-register-row-sync.mjs` owns that shape for rows it writes.
- The workflow's glob is not widened. `activities-v26-scenarios.mjs` and `launcher-reference-project.mjs`
  are real specs the CI cannot auto-discover, so a change to either runs no browser leg; that file is
  shared by every line and altering its matrix changes what other lines' PRs run. Booked here.
- The five renamed-output harnesses are not edited — their files belong to the line that authored them.
  The pinned set makes the count visible and stops it from growing.
- `enterprise/adm-004l-admin-prefs-three-tabs` was another line's live witness branch for the Admin
  Preferences tabs that line 3 had queued as a unit. It merged as #2711 while this unit was open, so no
  collision had to be arranged: this PR edits no e2e harness, and the only thing it took from ADM-004l is the
  register row its harness was missing.

## Pointers

- Gate: `tests/test_e2e_harness_register_census.py`
- Register: `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` data rows 86 (`code-separator-ceilings-v26`), 87
  (`admin-preferences-three-tabs-v26`) and 88 (`project-delete-v26`); `project-website-v26` took row 85 in #2709
- Matrix: §2.1 head row `HS-001`; ADM-004k's cell citation repaired
- Runs: https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51048871541
  (code-separator-ceilings) and https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51054979471
  (admin-preferences-three-tabs, witnessed on this branch's head `9cf7f5c04`)
- Previous units: `../line3-pub001w-witness-ledger-2026-12-22/register.md` (18), `../line3-pro003c-evm-default-2026-12-22/register.md` (17)
- Scratch: `D:/Temp/line3-hs001/` (three artifacts, deleted once #2712 lands)
