# ADM-004o evidence bundle — the user tier of the User Preferences dialog, witnessed in a served browser

Branch `enterprise/adm-004o-user-prefs-email-wizard-startup`, PR #2817, cut from main `2fe1a78e4`, and it merged
main eleven times over its life — `git rev-list --first-parent --merges 2fe1a78e4..3f2b08212 | wc -l` reads 11, and
the heads those merges brought in are `99be4d844` (#2819), `8338edb7d` (#2814), `1f3f2725f` (#2822),
`8b3ecf29e` (#2823), `424adfa55` (#2821 HS-022), `769dcc66f` (#2825, whose parent `4e31187a0` is #2824),
`dc20863bd` (#2827), `ffd2daa5b` (#2831 CB-68, with #2828 HS-023 inside), `4a01bd6db` (#2830), `76f788487` (#2832)
and `a377b993a` (#2834 HS-024, which also carries #2829 `fe43dfda4` and #2826 `00136a7fe`); `3f2b08212` is the head
after the eleventh. Those merge commits are branch-local and a squash landing retires them, so nothing below leans
on one: the durable identifiers are main heads, Actions run ids, and the artifacts retained here. Main took one
move after that, `6ab00fa31` (CB-68f #2833), and the squash carries it rather than the branch merging it — the
measurement behind that choice, and the landing proof, are in the last section. It books four places, and every
figure in them comes out of a file in this directory:

- register row `adm004o-user-prefs-email-wizard-startup-v26` in `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`
  — VERIFIED, 6 / 0, `6+0-6`, evidence `github-actions run 51713107562 (line5-browser-witness)`, root_cause
  `unknown (fixed)`;
- help-topic rows 113 (GAP → PARTIAL), 114 (GAP → MATCH) and 116 (GAP → MATCH) in
  `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`, and the coverage ledger
  `help-coverage-matrix.tsv` regenerated over them (974 topics, `--check` clean);
- the census pin `"adm004o-user-prefs-email-wizard-startup-v26": "6"` in `line5-closure-census.mjs`;
- decision register **D-723** and the ADM-004o change-log row of §2.1 in
  `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`.

## The dispatches, read off their own artifacts

Eight `line5-browser-witness` dispatches have their artifacts carried here; five went red before the sixth held,
and the last two are confirmations of the same six scenarios against merged heads rather than new bookings. Each
row below is the artifact in this directory: `witness_ci<run>.json` for the tally, `harness_ci<run>.log` for the
first failure, and `preview_ci<run>.log` for what the served preview actually answered.

| run | head | capturedAt | pass / fail | first failure, verbatim | what it turned out to be |
|---|---|---|---|---|---|
| 51686401799 | `f787e5e7a` | 2026-12-24T23:30:39.303Z | 1 / 5 | `WAIT_TIMEOUT: the server fields opening under an SMTP protocol` | product — `syncUserPreferencePanels` was reachable only at dialog open, so switching the protocol later painted nothing |
| 51689913644 | `ae608c489` | 2026-12-24T23:57:46.436Z | 1 / 5 | `ASSERTION_FAILED: the dialog did not close on an accepted save` | product — an accepted OK left the dialog standing behind the render that reopened it |
| 51697010928 | `5de68d5f3` | 2026-12-25T00:52:38.065Z | 2 / 4 | `TypeError: assert.deepEqual is not a function` | harness — scenario 03 compared submitted names against a count typed into the file and called `deepEqual` on the harness's own two-argument `assert` |
| 51702908198 | `b4fcbb106` | 2026-12-25T01:38:03.181Z | 4 / 2 | `ASSERTION_FAILED: the guide created 6 times: [.../p6/layouts/project/activity, ...` | harness — the write filter tested the URL for `activit`, which the layout publish path contains: five publishes plus one real `/p6/activities` create read as six creates |
| 51710082632 | `6f1ee66f5` | 2026-12-25T02:34:29.741Z | 4 / 2 | `ASSERTION_FAILED: click target not found: [data-window-tab="resources"]` | harness — a window-strip tab is a claim about state, not a control: the strip paints one tab per already-open window and nothing while the workspace is tiled |
| 51713107562 | `d192c9710` | 2026-12-25T02:58:14.913Z | 6 / 0 | — | the booked walk: `gitHead == testedCodeSha == d192c97100d8c478d86e2c6bb1df49bce13593f4`, 9 screenshots, 0 exceptions / consoleErrors / apiFailures |
| 51734996438 | `8d89b2b63` | 2026-12-25T05:54:50.819Z | 6 / 0 | — | confirmation, not a booking: the same six scenarios on the head that stood just before main's fourth move was taken, `gitHead == testedCodeSha == 8d89b2b63` |
| 51738676493 | `798dc517b` | 2026-12-25T06:22:34.983Z | 6 / 0 | — | confirmation on the head just before the fifth move; `prove_walked_surface.py` takes this sha as the witnessed head and proves the seven walked paths unchanged to the landing head |

Two more run ids appear in the booking and contribute no `witness.json`: 51734442536 was refused by the workflow's
own guard with `HARNESS_NOT_ON_TARGET` because the `harness` input lacked its `.mjs` suffix
(`dispatch_refused_51734442536.log` is carried as proof the guard binds a dispatch to the named file), and
51742144152 is the Actions run whose `repro` leg died on a census block this branch had misplaced, repaired by
`fix_census_union.py` and convicted by `prove_merge4.py`'s `node --check` on the pre-fix blob.

The two product fixes ship on this branch; the three harness faults are closed by shipped guards, not by
editing the walk: `apps/web/e2e/harness-selectors.test.mjs` forbids the two-argument-`assert` shape, the
nonexistent-`deepEqual` shape and the substring write filter statically.

## What the booked walk establishes

From `witness_ci51713107562.json`, scenario by scenario:

- **01** — the E-mail tab paints Help's three groups (`protocol`, `login`, `config`, legends *E-mail
  Protocol / Mail Server Login / Mail Configuration*) over 12 register controls, with `emailCredentialControls: 0`
  and the three password-tab controls painted disabled; 0 writes during the read and 0 register keys before
  any save.
- **02** — a profile persists to `cubi:workspace-user-preferences:v1:preview-admin` and reads back as
  `smtp.witness.invalid:587 (tls)`, with `credentialKeysInRecord: 0` and `writesOnPreferenceRoutes: 0`.
- **03** — the payload boundary, three ways and non-vacuously: the submitted payload carries 8 register
  entries over 12 form-control names (and `declaredNameCount: 12`, derived from
  `USER_PREFERENCE_FIELD_NAMES` rather than typed in), with `payloadCredentialEntries: 0` and 4 boxes
  absent-from-payload stored off as evidence; then a planted `userPrefs.mail.password` input the product
  does not ship is seen by the same instrument while the write is refused — `recordMovedByRefusedWrite: false`,
  and the notice reads *"Nothing was stored: a mail password is not a preference this product keeps, so no field
  of this dialog accepts one."*
- **04** — the port is mandatory once a server is named (`The SMTP Port field is mandatory once a server is
  named.`), Security moves the port it suggests (`none 25 / ssl 465 / tls 587`), and a refusal moves no record.
- **05** — the Assistance boxes choose the form: unmarked opens the flat form (1 submit button, 4 required
  marks), marked opens the 4-panel guide (`Step 1 of 4: Identity`, 0 submit buttons), an empty page is refused
  (`name must be filled before the next step.`), and Finish creates exactly one activity through exactly one
  write — `activityCreates: 1`, `/p6/activities`, typed id `ADM004O-GUIDED` landing in the register. The
  resource guide pages 3 panels and its Cancel writes 0.
- **06** — the Application tab decides the next three boots: boot 1 opens the chosen window with both dialogs,
  boot 2 loses the Welcome dialog, boot 3 loses the issue navigator too, and the stored record reads
  `{"startupWindow":"resources","showIssueNavigatorAtStartup":false,"showWelcomeAtStartup":false}`.

The write census, named rather than promised empty: `acceptedPresses: 8`, `layoutPublishes: 8`,
`activityWrites: 1` — 9 writes on the P6 routes plus 4 session opens = `totalApiWrites: 13`, with
`unaccountedWrites: 0`, `prefWrites: 0` and 42 preference reads. `allWrites` in the artifact carries each of
the 9 with the scenario that issued it.
An accepted personal-preference press legitimately publishes the shared activity layout — the route stores the
register, does not return, and falls through to the layout patch the same dialog owns. That fall-through is
pre-existing (it is on the merge base `8338edb7d`), it is not a preference write, and it is left standing as a
residual rather than changed here.

## The booking instruments

| file | what it measures |
|---|---|
| `fetch_ci.py`, `read_marks.py` | pull the retained artifact and transcribe the per-scenario marks the register quotes |
| `append_register_row.py`, `apply_booking.py` | create the ledger row empty (WS-009/WS-010), then re-score rows 113/114/116 with exact old-text anchors |
| `apply_census_pin.py` | inserts the census pin block and its scenario count next to `global-change-v26` |
| `apply_docs.py`, `fix_d723.py`, `check_entry_matches.py` | write D-723 and the §2.1 row; correct the two remembered counts and the classifier run id; then prove the instrument's `ENTRY` still reproduces the landed entry line for line |
| `fix_row_position.py`, `fix_corpus_cite.py`, `fix_row116_cite.py` | move the change-log row below the table separator; qualify the contested corpus cite; repair the bare span that continued the wrong module |
| `pin_cites.py`, `pin_booked_cites.py` | span-check every `path:line` in the shipped code comments, and then in the four booked passages (77 lines: 20 code cites, 2 located doc/corpus cites, 17 bare continuations, 0 unresolved) |
| `resolve_union.py`, `resolve_runmap.py`, `repin_evidence_kinds.py` | prove the merge of `register-run-claims.json` as a set relation, re-capture the map, and re-pin `register-evidence-kinds.json` from the live census |
| `resolve_guard_conflict.py`, `prove_merge2.py` | strip the second merge's append-append conflict in `harness-selectors.test.mjs` only after proving no side's line is lost and none was invented, then audit every file main changed since the base as carried, unioned, or left behind |
| `probe*.py`, `header_walk.py` | the read-only served probes that turned the fall-through, the tab-painting rule and the route census into measured facts |
| `frames-index.txt`, `digests.txt`, `make_bundle.py` | sha256 + byte count of every screenshot in each retained run artifact and of every file here; `.gitattributes` (`* -text`) keeps the digests meaningful, and the assembler refuses to finish on an incomplete source or a booked name with no carrier |
| `gates_merged.log`, `pin_booked_cites.log`, `pytest_merged8.txt`, `typecheck-2.log` | the merged tree's own gate transcripts: run-claim `--check` exit 0, census GREEN over 140 ledger rows, coverage `--check` clean over 974 topics, the booked-prose scan with its 8 falsifications firing, and 76 pytest passes |
| `gates_merge2.log`, `gates_merge2_identity.log`, `harness_selectors_merge2.log`, `pin_cites_merge2.log`, `pytest_merged8_move2.txt`, `keymat_legs.log` | the same instruments on the second merged tree (60/60 guard suite, 38/38 and 9/9 identity, clean typecheck, 76 pytest passes in 3:47), plus the keyboard-matrix repro legs re-run after this branch's own shell edit is repaired |
| `prove_merge4.py`, `prove_merge5.py`, `gates_merge7.sh`, `gates_merge7.log`, `legs_124286a6a.tsv` | the merge-as-relation instrument carried forward to main's later moves (a line multiset is order-blind, so it is paired with `node --check` on every merged script and a `compile()` sweep over every merged `.py`, and it refuses on 9 planted falsifications), and the full sequential re-read of every booking gate on the tree that landed |
| `prove_walked_surface.py`, `walked_surface.log` | the claim that no third browser walk is owed: all 7 paths the walk drove are byte-identical from the witnessed head `798dc517b` to the landing head, with a negative control on `src/construction_pm/mcp_server.py` that must see real movement or the instrument refuses |
| `fix_d723_landing.py`, `prove_landing.py`, `landing_proof.log` | amend D-723 in place with the landing booking (refusing unless the anchor is unique, the `### D-` count stays 53 and every newline stays CRLF), then prove the landed main tree equals the pre-merge `merge-tree` prediction with every branch and main blob surviving, selftested against two planted falsifications first |
| `gates_docs_landing.sh`, `gates_docs_landing.log`, `gates_docs_final.log`, `patch_readme_final.py` | the paperwork's own fifteen-leg batch (every booked-passage instrument, the generated caches, `make_bundle.py --check` and the twelve-file pytest) and the nine-leg re-read on the final register wording; `patch_readme_final.py` corrects this file's two remaining unmeasured ordinals, and the register's one-line correction it evidences - "Main's tenth move" to "Main's next move" - is the only register line this commit changes |

## Gates

On the booked head `d192c9710`: `harness-selectors` 59/59, `witness-teardown` 14/14, `witness-boot` 12/12,
`workspace-preference-live-wiring` 6/6 (`npx --yes tsx --test`), `workspace-user-preferences` 17/17,
`workspace-create-wizard` 13/13, typecheck clean.

On the first merged tree (main `424adfa55` inside): `line5-closure-census` GREEN over 140 ledger rows,
`build-help-coverage-matrix.mjs --check` clean over 974 topics, `register-run-claims.mjs --check` and
`--control` exit 0, and `pytest -q` over `test_e2e_harness_register_census`, `test_help_coverage_matrix_check`,
`test_register_evidence_citations`, `test_register_run_claim_gate`, `test_witness_ci_boot_contract`,
`test_workspace_responsive_booking`, `test_activity_network_booking` and
`test_activity_relationships_booking` answers **76 passed / 0 failed in 7:49** (`pytest_merged8.txt` here).

One leg needed a repeat: `witness-teardown` answered 13/14 on its first merged-tree run, next to an
`gh api` fetch on a 2-core host, and 14/14 on the two runs after it. That is recorded as contention, not
as a passing retry.

main then moved three more times under the branch (`4e31187a0` #2824, `769dcc66f` #2825, `dc20863bd`
#2827), and every gate above was re-read on the merged tree rather than carried: `harness-selectors`
60/60 — 59 from this head plus line 4's row-98 guard, both names present at
`apps/web/e2e/harness-selectors.test.mjs:2592` and `:2649` — `identity-source` 38/38,
`identity-environments` 9/9, typecheck clean, `register-run-claims --check`/`--control` exit 0 over
`140 rows, 129 citations, 125 distinct runs, 0 cited runs absent from the map`, census GREEN over the
same 140 rows, coverage `--check` clean over 974 topics, `pin_cites` ok over 46 code cites with 9
planted negatives firing, `pin_booked_cites` ok over 77 booked lines with 8 plants firing, and the eight
pytest files at **76 passed / 0 failed in 3:47**. `prove_merge2.py` reads the merge as a relation: of the
17 files main changed since the base `424adfa55`, 14 are byte-identical to main, 3 are documented unions
(the guard suite, the ledger, the run-claim map), and 0 were left behind; `register-evidence-kinds.json`
needed no second re-pin because the live census still reads `rows 140 / ci 93`.

## The one red tracked leg was this branch's own doing

`Line 5 keyboard matrix reproducibility` (`repro`) went red on Actions run 51732388986 while main's push of the
same workflow was green. The cause is here, not in line 5's instrument: ADM-004o adds 104 lines to
`apps/web/src/workspace-desktop-shell.ts` above the shortcut catalogue, so every generated cite below it
moves by a uniform +34 (the generated cell reads `shortcut.new (…workspace-desktop-shell.ts:2503)` where a clean regeneration writes `:2537`). That is 19 rows of K115–K136 in both
`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` and the `.md`, with no line-count or byte-count
change and no verdict moving. It was repaired by the tool's own generate path, not by editing the
register: `--check` then reads `CHECK RESULT GREEN written=0 compared=3`, the census reads GREEN over 140
register rows, and its control leg reads `CONTROL PASS: all 6 planted falsifications were refused`
(`keymat_legs.log`).

What is *not* repaired here is line 5's to decide: main reads `overrides: … premise moved 0` and this
head reads `premise moved 3`, because `key-matrix-overrides.tsv` pins three dispositions (K130, K133,
K134) by a fingerprint of a span in the file this unit moved. Re-capturing authored evidence against a
different tree is that line's booking, so those rows are left exactly as they were and the number is
recorded here instead.

## The last merged tree, and the landing

Main moved eight more times after the third merge; the eleventh merge is the head that was gated and landed,
`3f2b08212` (main `a377b993a` inside). Every instrument ran again over that tree, sequentially on a 2-core host
that also carried a sibling line's legs (`gates_merge7.log`):

    line5-closure-census                      GREEN, register=140 rows, line-5 verified=30 partial=1 zero-scenario=1
    LINE5_CENSUS_CONTROL=1                    CONTROL PASS: all 7 planted falsifications were refused
    build-help-coverage-matrix --check        exit 0 over 974 Help topics
    register-run-claims --check / --control   140 rows, 131 citations, 127 runs, 0 refusing / exit 0
    build-key-matrix --check                  CHECK RESULT GREEN written=0 compared=3 eol_only=1
    row-sync dry over run 51713107562         line=141 status=VERIFIED scenarios=6+0-6, then `git status
                                              --porcelain -- <register>` prints nothing
    CB53_SYNC_CONTROL=1                       CONTROL PASS: all 13 planted falsifications were refused
    harness-selectors 61/61   witness-boot 12/12   witness-teardown 14/14   identity-source 38/38
    tsc --noEmit -p apps/web                  exit 0
    pin_cites / pin_booked_cites (+selftest)  46 code cites ok, 77 booked lines ok, 5+4 and 4+4 plants refused
    pytest over twelve files                  119 passed in 5:02

76 → 89 → 119 pytest passes is the guard set growing because of main (#2834's
`tests/test_monitor_thresholds_booking.py` and #2826's `tests/test_mcp_project_context.py` joined it), not drift.
The control floors moved with the same merges: 12 → 13 planted falsifications for the row-sync instrument, because
HS-024 added `scopeHeld()`, and 6 → 7 for the census.

`gh pr view 2817 --json statusCheckRollup` on that head reads 11 checks, 10 COMPLETED SUCCESS, 0 failed and one
Vercel StatusContext external; the four workflows are runs 51749412939, 51749412876, 51749412816 and 51749412825.

The squash landed at 2026-12-25T08:09:04Z as `26cb0e4b449cca89cde1defd3ff8f9a2c8587ad2` with the single parent
`6ab00fa31215c8bd46d3a6fbb1a9e368d415bcdc`, and `prove_landing.py` (selftested over two planted falsifications
before use, `landing_proof.log` here) reads the landed tree as
`17afb244ec6fc6d8773884a50211f5d93fd2d576` — byte-equal to the
`git merge-tree --write-tree origin/main HEAD` prediction taken before the merge — with 0 mismatches over this
unit's 120 paths and 0 over main's 2.

That last merge carried main's next move (`6ab00fa31`, CB-68f #2833) rather than merging it, and the reason is
measured: from the merge-base
`a377b993a`, main changed 2 paths against this branch's 120 with an empty intersection, no `.py` path among them,
and `global-change-v26.mjs` holding 18 `await scenario(` before and after — so no scenario pin this unit booked
re-reads, and the Python collection the legs graded is byte-identical to the one that ships. A twelfth branch merge
would have restarted the three-runner matrix only to re-measure unchanged blobs.

### The docs-only batch, and which legs read which wording

`gates_docs_landing.sh` is this paperwork's own gate: no `src/` or `apps/` path moves in it, so the code legs are not
re-bought; what runs instead is every instrument that reads a booked passage, the generated caches, and the
twelve-file pytest set whose guards parse the register's citations. Fifteen legs, all exit 0
(`gates_docs_landing.log`): census + `LINE5_CENSUS_CONTROL=1`, `build-help-coverage-matrix.mjs --check`,
`register-run-claims.mjs --check` and `--control`, `build-key-matrix.mjs --check`, row-sync dry over run 51713107562
then `git status --porcelain -- <register>` then `CB53_SYNC_CONTROL=1`, `make_bundle.py --check`,
`pin_cites.py` + `--selftest`, `pin_booked_cites.py` + `--selftest`, and last the twelve files under pytest —
`119 passed in 219.22s (0:03:39)`.

One register sentence changed while that batch was in flight. D-723's landing paragraph opened "Main's tenth move
(`6ab00fa31`, CB-68f #2833)" — the same ordinal-from-a-commit-message fault that had already made it say "nine
merges" — and it now opens "Main's next move". That is a single line of prose with no citation in it, so the code
cites, the corpus cites and the pytest guards are unaffected by it; but instrument immutability says a leg that read
a text other than the shipped one cannot be booked as reading the shipped one. So the register-reading legs were run
again against the final bytes, in `gates_docs_final.log`: `line5-closure-census` GREEN with the same
register=140 rows / verified=30 / partial=1 / zero-scenario=1 figures and `CONTROL PASS: all 7 planted
falsifications were refused`; row-sync dry printing `ROW adm004o-user-prefs-email-wizard-startup-v26 line=141
status=VERIFIED scenarios=6+0-6` followed by `PROPOSED only` and a clean `git status --porcelain -- <register>`,
then `CONTROL PASS: all 13 planted falsifications were refused`; `pin_cites` -> `PIN-CITES ok`, `pin_booked_cites`
-> `BOOKED-CITES ok`, and both `--selftest` legs (7 resolver cases + 5 primitive negatives; 4 locator + 4 check
plants). Nine legs therefore read the shipped wording; the six that read the pre-fix text —
`build-help-coverage-matrix.mjs --check`, `register-run-claims.mjs --check` and `--control`,
`build-key-matrix.mjs --check`, `make_bundle.py --check` and the twelve-file pytest — are unaffected by a sentence
that carries no citation, and `make_bundle.py --check` runs again on the tree this commit ships.

`pr_body_v4.md`, carried here, is the PR body as it was published, so it still recites "nine merges of main
later" and heads its carry section "Main's tenth move". Those are the two ordinals this section corrects from
`git rev-list --first-parent --merges 2fe1a78e4..3f2b08212` = 11; the body was left as shipped because it is the
record of what the review was shown, and the measurement is here instead.

## Not claimed

Row 113 stays PARTIAL for want of a delivery, not for want of a field: Help's steps 4 and 8 press a Password
button, and the platform ships no mail transport to give it a job — the server's own consent recorder says so
(`src/construction_pm/administration_persistence.py:3406-3415`). And whether a personal preference press should
be able to move a shared project presentation at all is left standing: the fall-through is real, pre-existing
and now measured, and changing it touches the layout contract other lines book against.
