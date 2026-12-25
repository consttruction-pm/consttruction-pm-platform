# HS-022 — witness: a cause closed mid-sentence stops gaining a second "(fixed)", and `workspace-responsive-v26` is booked from a CI leg

Line 3 / Help-and-coverage audit. Date 2026-12-24. Branch `feat/line3-hs022-workspace-responsive` (based on
`origin/main` = HS-020's landing `64e010d9e`), witnessed head `98d5b61488858eb65fcf70232bf07c4e76445d2f`, Actions run
**51566995802** (`line5-browser-witness`, dispatched, never modified).

## What the row said before

```
workspace-responsive-v26  PARTIAL  1  0  0+1-1  spec re-run (isolated runtime)  11/11  11/11  needs-review (fixed) — env-blocked: headless Chrome refuses the full-screen transition: …
    Harness fix re-run headcheck on 2026-12-02T14:10:53+03:30 at head 1cc7b4d (169 files dirty in the worktree):
    exit 0, "Scenarios: 11 passed, 0 failed" from docs/qa/tools/v26-help-parity-audit/logs/headcheck-workspace-responsive-v26.log. Previous status FAILED
```

## Finding A — no leg this harness ever committed produced those cells

Six artifacts for this spec are tracked under `docs/workspace/evidence`:

| leg | head | passed / failed | scenarios | Full Screen (07) |
| --- | --- | --- | --- | --- |
| `workspace-responsive-v26-2026-11-13` | `cb9e931f6` | 11 / 0 | 11 | pass |
| `…-audit-2026-12-01-qoder` | `e7840f424` | 0 / 1 | 1 | not reached |
| `…-audit-2026-12-01-qoder-iso` | `535a915ab` | 0 / 1 | 1 | not reached |
| `…-audit-2026-12-02-qoder-headcheck` | `1cc7b4d72` | 11 / 0 | 11 | pass |
| `…-audit-2026-12-02-qoder-stage70` | `d7103703d` | 11 / 0 | 11 | pass |
| `…-ci-51566995802` (this unit) | `98d5b6148` | 11 / 0 | 11 | pass |

The `0+1-1` cell is a real reading of one of the two December-1 legs — both stopped after scenario 01 with
`ASSERTION_FAILED: 1280x720 should not need a workspace scroller`. The note's *"11 passed, 0 failed"* is a real
reading of the other four. The `passed 1 / failed 0` columns are a reading of none: no tracked leg records one
scenario that passed. So the row carried a tally from a red leg, a count from a green one, and a column pair that
nothing says — HS-021's shape, one class worse, because that row at least matched an artifact on two of three cells.

The cause is the same story in prose. It states the Full Screen transition is *BLOCKED in this environment*
(`requestFullscreen … rejects with TypeError: not granted`), and every leg that ran scenario 07 recorded it passing:
the November walk, both December-2 walks, and this CI leg, where the artifact records
`capability {enabled:true, api:"function"}`, `probe {called:1, resolved:true, error:null}` and
`entered:"Return to Main View"`. The environment that typed the cause was the local preview, not the product, so the
`(fixed)` in that cell was honest and this witness changes nothing about it.

## Finding B — the booking instrument stacked a second "(fixed)" onto this row

Running the booking for real was what found it. `rootCauseFor` decided a cause was already closed with
`/\(fixed[^)]*\)$/` — a **suffix** test — so a cause that closes its clause mid-sentence and then keeps explaining
read as open, and the clean re-score appended a dangling ` (fixed)`:

```
needs-review (fixed) — env-blocked: … scenarios pass. (fixed)
```

One closed cause, published as two claims. Measured on the landed register (138 rows, 40 causes mentioning
`(fixed`, 36 ending in it exactly), exactly **two** rows have a non-suffix `(fixed)`: `dialog-open-state-v26`
(`PRODUCT: … (fixed by the per-family *ReadResult rules, CB-37); the green witness was re-run …`) and this one. In
both, the tail after the marker is explanation rather than a second unfixed cause — `;`-splitting the causes finds
the same two rows with some parts marked and some not.

The conservative reading, documented rather than asked: a cause that says `(fixed` anywhere has already stated that
the defect does not reproduce on the witnessed leg, so the sync leaves the cell byte-identical. `rootCauseFor` now
tests `had.includes("(fixed")`. The alternative — keep the suffix test and rewrite those two cells first — would have
this unit editing a `PRODUCT:` cause it has no witness for, which is the thing HS-018's census exists to avoid.

## Finding C — how wide the recorder's spread actually is

HS-020 and HS-021 both came from `scenarios.push({ id, name, status, at, ...details })` letting a scenario body
overwrite the register's own fields. `id` collided twice; the same spread over `status` turns a leg's HTTP code into a
scenario verdict. Measured on this head across `apps/web/e2e/*-v26.mjs` (140 harnesses, 137 with a scenario recorder,
1203 `await scenario(...)` bodies parsed):

| recorder shape | harnesses | what a body's reserved key does |
| --- | --- | --- |
| `…details` spread last | 72 | the body wins — this is the exposure |
| `…details` spread first | 52 | the recorder wins |
| no `…details` spread at all | 13 | the detail never lands |
| no recorder | 3 | — |

23 harnesses return a reserved key at the top level of a scenario body (13 details-first, 5 details-last, 5 with no
spread). 15 of them shadow `status` across 31 bodies, and only **one** — `comparisons-window-v26` (S2) — is in the
exploitable details-last shape. On the artifact side, re-measured recursively over every tracked file under
`docs/workspace/evidence` on this tree — 449 reports with a non-empty scenario list, 3,970 scenarios: **one**
directory publishes a scenario status that is neither `pass` nor `fail`
(`assistant-native-browser-witness-2026-12-17`, 5 instances — a different recorder, not one of these harnesses) and
none is missing a name. Wide exposure, no realised hit yet; this unit closes the class in the instrument instead of
waiting for a row to be scored off it.

So the sync now refuses `scenario 01 publishes status 200 - a scenario body returned the recorder's own status key`
before it scores anything, `workspace-responsive-v26.mjs` gained the same `REPORT_SHAPE` guard its two siblings got,
and the control mode planted two new falsifications — the shadowed status and the stacked cause — taking it from nine
to eleven, floor raised with it.

## Finding D — a refetch during a network blip repinned the whole map as errors

Measured while pinning this unit's leg: `register-run-claims.mjs --fetch` ran while the API was unreachable, wrote
115 of 119 entries as `status: "error"`, and left the previous map gone. `--check` against it reported
`14 claims, 89 rows refusing` — 89 rows of "register defect" that lived in TLS. The map was reverted; the tool now
exits 2 and leaves the tracked file byte-identical when any run comes back unreadable
(`CUBI_GATE_FETCH_ALLOW_ERRORS=1` writes it anyway), and a bare `--fetch` refreshes the map `--check` reads instead of
writing a file named `true` — the parser's boolean was being used as a path.

## The booked row

```
workspace-responsive-v26  VERIFIED  11  0  11+0-11
  github-actions run 51566995802 (line5-browser-witness)  11/11  11/11  needs-review (fixed) — env-blocked: …
  Scenario conversion witnessed in CI on 98d5b6148: 11 scenarios, 11 pass / 0 fail (2026-12-24T10:39:14.171Z);
  ids 01,02,03,04,05,06,07,08,+3. Previously: Harness fix re-run headcheck on 2026-12-02T14:10:53+03:30 … Previous status FAILED
```

`root_cause` is byte-identical to the pre-booking cell — the fix demonstrated on the row that needed it. The witness
is committed as JSON only (`docs/workspace/evidence/workspace-responsive-v26-ci-51566995802/`), byte-identical to the
bundle's own staged copy; no screenshots.

## Evidence census after the booking

| kind | before (main) | after |
| --- | --- | --- |
| resolvable | 25 | 24 |
| phrase-only | 23 | 23 |
| ci | 89 | **90** |
| dir-only | 1 | 1 |
| rows | 138 | 138 |

Re-measured with the tally script on the booked tree: 135 rows carry an `A+B-C` scenarios cell, **19** contradict
their own `passed`/`failed` columns (20 before this row was re-scored), and 3 carry prose
(`activity-shortcuts-v26`, `dialog-open-state-v26`, `monitor-thresholds-v26`). Of the 90 CI rows, 3 now have a tracked
witness artifact (`activity-relationships-v26`, `workspace-responsive-v26`, `edit-replace-v26`); `activity-network-v26`
joins them when #2814 lands.

One correction to HS-021's witness, found here: it says *"All 20 were VERIFIED rows whose cell claims a failed
scenario while `failed` says 0"*. Measured on the shared base, 19 of the 20 are VERIFIED and one is PARTIAL —
`workspace-responsive-v26`, which is the row this unit books.

## Verification

```
node --check apps/web/e2e/workspace-responsive-v26.mjs                                          OK
node --check docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs                 OK
node --check docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs                        OK
node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs \
    --artifacts=docs/workspace/evidence/workspace-responsive-v26-ci-51566995802 \
    --register=docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv \
    --head=98d5b61488858eb65fcf70232bf07c4e76445d2f --run=51566995802 --only=workspace-responsive-v26 --apply
  UNIVERSE named=81 tree=140 union=141 dir=apps/web/e2e
  ROW workspace-responsive-v26 line=79 status=VERIFIED scenarios=11+0-11 evidence=github-actions run 51566995802 …
  harnesses=1 (only) rows_ready=1 refusals=0
  APPLIED 1 rows to docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv (written)
  GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head
  (replayed against a temp copy afterwards: `APPLIED 1 rows … (no byte change)`)
CB53_SYNC_CONTROL=1 … --only=workspace-responsive-v26
  CONTROL shadowed_scenario_status caught=true problems=4 first=scenario 01 publishes status 200 - a scenario body returned the record
  CONTROL dangling_fixed_suffix caught=true tail="stale bundle"
  CONTROL PASS: all 11 planted falsifications were refused
node docs/qa/tools/v26-help-parity-audit/register-evidence-resolve.mjs --json=…/register-evidence-kinds.json
  PROPOSED only - 0 rows would change citation columns
  GREEN: every named citation resolves to exactly one tracked file
CI=true py -3.11 -X utf8 -m pytest tests/test_workspace_responsive_booking.py -q
  6 passed in 34.07s
CI=true py -3.13 -X utf8 -m pytest tests/test_workspace_responsive_booking.py tests/test_activity_relationships_booking.py \
    tests/test_register_evidence_citations.py tests/test_register_run_claim_gate.py \
    tests/test_e2e_harness_register_census.py tests/test_matrix_row_shape.py -q
  68 passed in 308.63s (0:05:08)
```

`tests/test_activity_network_booking.py` is absent from that list because it lives on HS-021's branch, which had not
landed when this unit was witnessed; the seven-suite set runs again on the merged tree after `#2814` lands, and the
count is recorded in the merge note below.

## What this branch carries of main

This branch was cut from `64e010d9e` (HS-020's landing), so it did not yet hold `#2814` when the numbers above were
taken. `#2814` landed first, and this branch then took a real `git merge origin/main` — the lesson HS-021 recorded the
hard way, where a conflict resolved and committed with **one** parent made the tree right and the ancestry wrong, and
GitHub answered `CONFLICTING` to a pull request whose every leg was green. The merge, the regenerated pins, the
re-booked row and the re-measured census are recorded in the next section; everything above stays attributable to the
tree it was measured on.

The staged artifact is byte-identical to the bundle's own copies: `md5sum` gives
`a53443550ce40da19b0b92f45b8a7267` for `docs/workspace/evidence/workspace-responsive-v26-ci-51566995802/…json` on this
branch, for the bundle's staged `docs/workspace/evidence/…` copy, and for its `apps/web/e2e/artifacts/…` copy
(bundle `workspace-responsive-v26.mjs-witness-ci-51566995802`, 24 files, downloaded with
`gh run download 51566995802`).

## The merge, and what the merged tree re-measured

`#2814` landed as `8338edb7d`, and this branch takes it with a real `git merge origin/main` (`04eef63ee`, parents
`5e644f4f6` and `8338edb7d`), so `git merge-base --is-ancestor origin/main HEAD` answers YES rather than merely
looking like main. Two files conflicted, both of them derived pins, and both were resolved by *regenerating* rather
than hand-merging:

* `register-run-claims.json` — take main's file, then `--fetch` the whole map against the merged register. Main's map
  had 121 runs and did not know about 51566995802, because that run is only cited once row 79 is booked here.
* `register-evidence-kinds.json` — take main's file, then re-run `register-evidence-resolve.mjs` on the merged tree.

The register itself auto-merged: line 14 kept HS-021's `activity-network-v26` booking, line 138 kept main's re-worded
`admin-privilege-v26` note, and row 79 was then re-booked onto that file. Measured on the merged tree:

```
scenario-register-row-sync.mjs … --only=workspace-responsive-v26 --apply
  ROW workspace-responsive-v26 line=79 status=VERIFIED scenarios=11+0-11 evidence=github-actions run 51566995802 …
  APPLIED 1 rows   →   replayed against a temp copy: APPLIED 1 rows … (no byte change), `cmp` says identical
CB53_SYNC_CONTROL=1 … --only=workspace-responsive-v26
  CONTROL PASS: all 11 planted falsifications were refused
register-run-claims.mjs --check
  register 138 rows, 127 citations, 122 distinct runs, 44 rows cite no run, 0 cited runs absent from the map
  14 claims, 0 rows refusing
  evidence 47 non-CI rows, 0 relocate, 23 resolve as written, 1 cite a directory, 23 phrase-only against a baseline
  of 23, 0 unresolvable, 0 ambiguous
register-evidence-resolve.mjs --json=…
  rows 138 kinds {"resolvable":23,"phrase-only":23,"ci":91,"dir-only":1} … 0 relocate, 0 unresolvable, 0 ambiguous
py -3.11 -X utf8 -m pytest tests/test_workspace_responsive_booking.py tests/test_activity_network_booking.py \
    tests/test_register_evidence_citations.py tests/test_register_run_claim_gate.py -q
  25 passed in 140.77s (0:02:20)
py -3.13 -X utf8 -m pytest tests/test_workspace_responsive_booking.py tests/test_activity_network_booking.py \
    tests/test_activity_relationships_booking.py tests/test_register_evidence_citations.py \
    tests/test_register_run_claim_gate.py tests/test_e2e_harness_register_census.py tests/test_matrix_row_shape.py -q
  74 passed in 187.81s (0:03:07)
```

The tally census was then counted on both sides of this booking, same script, same tree pair: `origin/main`
(`8338edb7d`, i.e. after #2814 landed) carries 138 rows, 135 `A+B-C` scenarios cells, **19** of them contradicting
their own `passed`/`failed` columns, 3 prose cells and 90 CI rows; this head carries the same 138 rows and 135 cells
with **18** contradictions and 91 CI rows. So this unit settles exactly one of the 19 that #2814's tree still had —
its own `0+1-1` against columns `1 / 0` — and leaves 18 behind, which are readings no committed artifact can arbitrate.
Of the 91 CI rows, four now carry a tracked witness artifact — `activity-relationships-v26`,
`workspace-responsive-v26`, `edit-replace-v26` and, from `#2814`, `activity-network-v26`.

The only commit after the merge is this witness file, so the head the green Actions rollup certifies is the head that
lands - the pins and the booked row are already in the merge commit above. (That was true for the first certification;
`d62dd47cb` is the head it measured, and the second merge below supersedes it.)

Both interpreters now take the seventh file: `tests/test_activity_network_booking.py` is on this tree because `#2814`
landed, which is the sentence the section above had to leave open.

## The second merge, and the CI cycle it took

The PR's first CI run (51700002724, head `d62dd47cb`) failed all three test legs on one test:
`tests/test_register_run_claim_gate.py::test_a_fetch_that_cannot_read_the_api_leaves_the_pin_alone` died with
`FileNotFoundError: 'node'` before the tool could refuse anything (1 failed / 12773 passed on each leg; the same
single test behind three differently named legs). `_no_api_env` strips PATH to an empty bin dir to take away both the
token and the `gh` binary, and on POSIX Python resolves a subprocess executable through the *child's* PATH, so the
interpreter went with them. Windows' CreateProcess searches the parent's PATH, which is why every local rehearsal
stayed green and CI found what rehearsal could not. The interpreter is not an API fallback, so `31a944926` re-exposes
`node` as a sh shim inside the stripped bin dir (`exec '<real node>' "$@"`, shlex-quoted); the shim was proven to
resolve under a bare PATH (`/bin/sh -c 'command -v node && node --version'` found it and printed v26.10.0 with a
path containing a space), and both interpreters take the file locally (py3.13: 7 passed in 34.73s; py3.11: 7 passed
in 37.01s).

While that fix was being committed, main moved twice, and this branch takes both with real merges:

* `#2816` (line 5's `page-setup-v26` booking) landed as `79a1e9198`; merged as `e8886e517` (parents `31a944926`,
  `79a1e9198`). The same two derived pins conflicted and were resolved by the same procedure - take main's file,
  then regenerate. `--fetch` re-wrote the run map against the merged register (123 runs; `51566995802` and
  `51573673805` both completed|success) and `register-evidence-resolve.mjs` re-wrote the kinds pin, which now reads
  `{"resolvable":23,"phrase-only":23,"ci":92,"dir-only":1}` - page-setup's citation counts as CI here because the
  booking that cites run 51573673805 is in this register, while main's committed pin (line 5's regeneration, taken
  before its own booking) still read `resolvable:24, ci:91`. The `register` field inside the pin records the
  regenerating workspace, as it did for line 5's own regeneration before it. The register itself auto-merged: row 79
  kept its booking and `page-setup-v26`'s row joined it.
* `#2818` (witness-harness teardown, `apps/web/e2e` only) landed as `d0fa8343a`; merged as `9b07519f1` - a clean
  auto-merge with no line-3 file overlaps.
* `#2822` (COV-03: the Help coverage ledger becomes checkable) landed as `1f3f2725f`; merged as `13a190d57` - and
  its own guard caught this branch on arrival. The ledger derives from the E2E register, and this branch's row-79
  booking makes its committed `help-coverage-matrix.tsv` stale: `--check` refuses, exactly the shape COV-03's
  docstring documents for HS-020's and HS-021's bookings on main. Regenerated with `build-help-coverage-matrix.mjs`:
  the tsv diff is 30 lines, every one the same substitution `workspace-responsive-v26:PARTIAL` →
  `workspace-responsive-v26:VERIFIED` inside the derived shell/windows/laystate area strings, and the matrix md is
  byte-identical. `tests/test_help_coverage_matrix_check.py` + `tests/test_matrix_row_shape.py`: **12 passed in
  12.56s** on the merged tree.
* `#2823` (row 95 re-scored from CI run 51695123792, with a census pin guarding its count) landed as `8b3ecf29e`;
  merged as `a961c8d83`. The register and the sync auto-merged (its sync change is comment-only); the run map
  conflicted once more and took the same procedure - re-fetched against the merged register, now **124 runs**
  (`51695123792` completed|success joins), `--check` reading 139 rows, 129 citations, 0 rows refusing. The kinds
  pin re-resolved; the coverage ledger regenerated and came back **byte-identical** (global-change's row appears
  in no derived cell). Row 79 re-booked `(no byte change)`; `CONTROL PASS: all 11 planted falsifications were
  refused`, exit 0.

Re-measured on the merged head:

```
scenario-register-row-sync.mjs … --only=workspace-responsive-v26 --apply
  APPLIED 1 rows to docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv (no byte change)   GREEN
CB53_SYNC_CONTROL=1 … --head=000…000 --only=workspace-responsive-v26
  CONTROL PASS: all 11 planted falsifications were refused   (exit 0)
register-run-claims.mjs --check
  register 139 rows, 129 citations, 124 distinct runs, 44 rows cite no run, 0 cited runs absent from the map
  14 claims, 0 rows refusing
  evidence 47 non-CI rows, 0 relocate, 23 resolve as written, 1 cite a directory, 23 phrase-only against a baseline
  of 23, 0 unresolvable, 0 ambiguous
CI=true py -3.13 -X utf8 -m pytest tests/test_help_coverage_matrix_check.py tests/test_matrix_row_shape.py -q
  12 passed in 12.56s      (build-help-coverage-matrix.mjs --check: the regenerated ledger follows this register)
```

The tally census was counted with the same script as the first merge - re-validated first against `d62dd47cb`,
where it reproduces the recorded 138 rows / 135 cells / **18** contradictions / 3 prose / 91 CI rows - and then on
both sides of the merge round: `origin/main` (`8b3ecf29e`, after #2816 + #2823) carries **139** rows, 136 `A+B-C`
cells, **19** contradictions, 3 prose cells and 91 CI rows; this head carries 139 rows, 136 cells, **18**
contradictions, 3 prose cells and 92 CI rows. #2816's `page-setup-v26` row and #2823's re-scored `global-change-
v26` row are consistent on both sides, so the deltas stay exactly this unit's own: one contradiction settled, one
CI row gained.

The two full local legs were measured on the final merged tree (`a961c8d83` plus this witness text): py3.13
eight suites **79 passed in 297.40s** (the seven-suite set plus `test_help_coverage_matrix_check.py`), py3.11
four suites **25 passed in 234.51s**.

## What this does not claim

It re-runs nothing itself: the leg is line 5's workflow, dispatched with the fixed harness and never modified. The run
map records `head_sha 64e010d9e` for 51566995802 — the ref the workflow lives on — while the artifact records
`gitHead == testedCodeSha == 98d5b6148`, which is what was tested. After a squash merge `98d5b6148` is not an ancestor
of `main`, so the row cites the run plus the committed artifact rather than implying a reader can `git show` it.

The status refusal is proved with a planted falsification, not a committed artifact, because no tracked leg of this
harness ever published a shadowed status — that is the difference between this unit and HS-021's, and the reason the
class is closed in the instrument rather than in a row.

The 19 remaining tally contradictions, the 3 prose cells, the 23 harnesses that still return a reserved key from a
scenario body (5 of them into a `…details`-last recorder), and the fact that only 3 of the 90 CI rows carry a
committed artifact stay as measurements. The gate still returns as soon as a run is green
(`judgeRow` → `harvest: "not-applicable"`), so no drift check runs for any of those 90 rows.
