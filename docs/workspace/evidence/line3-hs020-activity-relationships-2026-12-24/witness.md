# HS-020 — witness: `activity-relationships-v26`'s row is booked from a CI leg, and the booking instrument no longer needs asking

Line 3 / Help-and-coverage audit. Date 2026-12-24. Branch `feat/line3-hs020-activity-relationships`,
witnessed head `5b5266761bd23ee91108c3d2de31ec597c5f1adc`, Actions run
**51548641410** (`line5-browser-witness`, dispatched, never modified).

## What the row said before

```
activity-relationships-v26  PARTIAL  1  1  1+1-2  isolated-log  1/2  1/2  test-side:runtime-start
    managed preview runtime never became healthy on its port
    FAILED: Error: ASSERTION_FAILED: the drag did not start on the bar edge
```

That is a true sentence about a local run in November and nothing at all about the tree. The register's own instrument
could not correct it: `scenario-register-row-sync.mjs --only=activity-relationships-v26` exited 2 with
*"harnesses this sync does not know"*.

## Finding 1 — the instrument kept a hand-written universe

| measure | value |
| --- | --- |
| harnesses annotated in `HARNESS_NAMED` | 81 |
| …of which have a matching `apps/web/e2e/*-v26.mjs` | 80 (`launcher-reference-project` names no such file) |
| `apps/web/e2e/*-v26.mjs` on disk | 140 |
| union after derivation | 141 |
| **register rows naming a harness the sync refused to score** | **56 of 138** |

So 56 rows could only be re-scored by a human retyping numbers — the shape CB-65b refused to leave in the register and
HS-019 found in the keyboard matrix's carry file. The universe is now derived from the directory and the list is kept
for its annotations. Widening what is bookable did not widen what is accepted: a typo still exits 2 and the message
names both sources it checked (`--only names harnesses this sync cannot book: …  universe is 81 listed witnesses + 140
files matching apps/web/e2e/*-v26.mjs`). The default batch (`--only` absent) still walks the annotated list only, so no
unreviewed harness gets rewritten by an unattended run.

The two refusals, verbatim, from an empty artifact directory:

```
--only=activity-scale-v26-typo  exit 2  ABORT --only names harnesses this sync cannot book: activity-scale-v26-typo
                                      - universe is 81 listed witnesses + 140 files matching apps/web/e2e/*-v26.mjs
--only=activity-scale-v26       exit 1  REFUSE activity-scale-v26: no scenario-bearing report found under
                                      D:/Temp/line3-hs020-scratch/noart - this sync will not write a row from memory
```

The second is the honest answer for one of the 56: the harness exists, the row exists, the witness does not.

## Finding 2 — the harness published relationship ids as scenario ids

Run 51546048968 was green: 11 scenarios, 11 pass, 0 exceptions, 0 console errors, 0 API failures. The sync still
refused it:

```
REFUSE activity-relationships-v26: duplicate scenario ids in the artifact
```

`record()` spread the scenario's return value *after* the record's own fields —
`scenarios.push({ id, name, status, at: …, ...details })` — and 8 of the 11 bodies return the relationship they had
just drawn, so scenario `02` was published as `REL-MY1AZOA8-W5B2OT` and scenario `07`, which edits that same
relationship, published the identical id again. A row whose ids change on every run cannot be re-scored against
anything, and the `ids 01,02,…` list the note column carries was fiction for those eight.

Fix: the bodies return `relationshipId`, and `record()` throws `REPORT_SHAPE` naming the scenario if a reserved key
(`id`, `name`, `status`, `at`) is shadowed again.

## How wide that shape is, measured

Scanned every scenario-bearing artifact tracked under `docs/workspace/evidence` (424 files):

- **7 publish a duplicated scenario id**, **8 publish a runtime-shaped one** — all from two harnesses:
  `activity-network-v26` (`REL-RPS-100` twice, 5 artifacts) and `activity-relationships-v26` (`REL-MW…`, the
  2026-11-13 and 2026-11-15 legs of this very harness).
- 76 harnesses spread `...details` **after** the reserved keys, 53 spread it first so the ids win, 34 have no such
  recorder. The exposure is therefore wide; the realised hits are two. `activity-network-v26` is the next unit
  (HS-021) and it is queued with the two `return { id: edge.id, … }` sites already located.

The control mode now carries this as its own falsification: the ninth mutant collides `scenarios[1].id` with
`scenarios[0].id` and must be refused.

```
CONTROL shadowed_scenario_id caught=true problems=1 first=duplicate scenario ids in the artifact
CONTROL PASS: all 9 planted falsifications were refused
```

Raising the shipped count to nine made HS-013's floor stale — the tool closed on `planted >= 8`, so a control that
quietly lost one falsification still passed. The floor tracks the shipped count now (9), and HS-013's two mutants
(exit-below-sentence, lost-falsification) both fail as designed.

## Finding 3 — `root_cause` was copied through, so a green row could advertise an open defect

`buildRow` wrote `existing[8] || "verified-ci-witness"`, which is how `test-side:runtime-start` survived becoming
false. The new `rootCauseFor` closes a bare cause with the register's own `(fixed)` suffix on a clean re-score and is
byte-identical for a cause that already says so or already speaks the green vocabulary — so a lane that re-scores as
artifacts arrive cannot stack text into the column. Measured on this head: 37 rows carry a `test-side:`/`PRODUCT:`
cause, 32 already wear `(fixed)`; this row's cause was the one that contradicted its own status.

Note that a `PRODUCT:` cause closes the same way. That is the register's existing convention (32 rows already use it),
not a claim that the product is finished: the cause text stays readable under the suffix.

## The booked row

```
activity-relationships-v26  VERIFIED  11  0  11+0-11
  github-actions run 51548641410 (line5-browser-witness)  11/11  11/11
  test-side:runtime-start (fixed)
  Scenario conversion witnessed in CI on 5b5266761: 11 scenarios, 11 pass / 0 fail
  (2026-12-24T08:47:48.180Z); ids 01,02,03,04,05,06,07,08,+3. Previously: managed preview runtime never became
  healthy on its port
```

`first_failure` is empty because the leg recorded zero failures. The witness is committed as JSON only —
`docs/workspace/evidence/activity-relationships-v26-ci-51548641410/activity-relationships-v26.json` (7,505 bytes) — no
screenshots, and it is a byte-identical copy of the artifact's own staged file (verified by parsing both).

## Finding 4 — the row leaves HS-018's phrase-only class, and the baseline follows it

| kind | before | after |
| --- | --- | --- |
| resolvable | 25 | 25 |
| phrase-only | 24 | **23** |
| ci | 88 | **89** |
| dir-only | 1 | 1 |
| rows | 138 | 138 |

`register-run-claims.mjs --fetch` now carries 118 runs, including 51548641410 (`completed` / `success`).

## The gap this unit does not close

`judgeRow` returns as soon as a run is green, so `harness-drifted-from-cited-head` is computed only for red runs that
disclose a byte-identity claim. 89 rows cite an Actions run and 88 of them conclude success; for **46** of those the
harness file has commits after the map's `head_sha`. That number overstates the exposure and it is recorded as a
measurement, not a defect count: for a `workflow_dispatch` leg `head_sha` is the ref the workflow lives on (ours says
`58b0d9ce2`), not the code that was tested — the artifact's `gitHead`/`testedCodeSha` is (ours says `5b5266761`, and
that commit is not an ancestor of `main` after a squash merge, which HS-019 states for its own leg). A drift check
that reads the artifact can only run where the artifact is committed, and only **2 of the 89** CI rows have one.
Closing that properly means staging witnesses for the other 87, which is a unit of its own.

## CI note — the instrument's head was red on 3.11 and 3.12, green on 3.13

The first head (`b3804698a`) failed `test (3.11)` and `test (3.12)` on two tests of the new file with
`TypeError: Path.read_text() got an unexpected keyword argument 'newline'` and passed `test (3.13)`; the register
census, gate and control tests were green on every version. The cause was in the test, not the instrument:
`Path.read_text(newline=…)` is 3.13+ and the workspace interpreter is 3.13, so the LF-preserving read of the register
looked portable until CI said otherwise. Both new test files now read through `path.open(..., newline="")`, which is
what the pre-existing `rows()` helper already did. Re-run on the lowest version CI uses before pushing:
`CI=true py -3.11 -X utf8 -m pytest tests/test_activity_relationships_booking.py -q` → `7 passed in 30.77s`, and the
same file on 3.13 → `7 passed in 74.43s`. (3.12 has no pytest in this workspace, so that leg is CI's own.)

## Verification

```
node --check docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs   OK
node --check apps/web/e2e/activity-relationships-v26.mjs                          OK
node docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs --artifacts=… --run=51548641410 --only=…
  UNIVERSE named=81 tree=140 union=141 dir=apps/web/e2e
  APPLIED 1 rows (read back byte-for-byte by tests/test_activity_relationships_booking.py)
CB53_SYNC_CONTROL=1 … --only=activity-relationships-v26
  CONTROL PASS: all 9 planted falsifications were refused
node docs/qa/tools/v26-help-parity-audit/register-evidence-resolve.mjs --json=register-evidence-kinds.json
  GREEN: every named citation resolves to exactly one tracked file (unresolvable 0 ambiguous 0)
node docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs --check
  register 138 rows, 123 citations, 118 distinct runs, 46 rows cite no run, 0 cited runs absent from the map
  14 claims, 0 rows refusing
  evidence 49 non-CI rows, 0 relocate, 25 resolve as written, 1 cite a directory,
  23 phrase-only against a baseline of 23, 0 unresolvable, 0 ambiguous
  exit 0
CI=true py -3 -X utf8 -m pytest tests/test_activity_relationships_booking.py tests/test_register_evidence_citations.py \
    tests/test_register_run_claim_gate.py tests/test_e2e_harness_register_census.py tests/test_matrix_row_shape.py -q
  61 passed in 505.64s (7 new)
```

Seven new tests in `tests/test_activity_relationships_booking.py`, all offline: the universe accepts an unlisted tree
harness and still aborts on a typo; the booked row reproduces byte-for-byte from the tracked artifact; the control
mode refuses the shadowed-id shape and its closing sentence matches its verdict count; the harness cannot shadow a
reserved key silently; a stale root cause closes on a clean re-score and a closed one stays closed; and the row left
the phrase-only class with the baseline re-pinned to follow it.
