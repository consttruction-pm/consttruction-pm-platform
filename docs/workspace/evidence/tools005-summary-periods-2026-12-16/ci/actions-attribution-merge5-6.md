# CI attribution for merge 5 / merge 6 heads (captured 2026-12-16T18:35Z)

The branch was green on `372080f4f` — the head the full suite ran on — across all four gated workflows. Two
new reds appeared on the heads after it. They have different owners, and the difference is measured, not argued.

## Census (this branch, from `gh api actions/runs?branch=…`)

| Head | ConstructionPM CI | ConstructionPM Web CI | Client Typecheck | PostgreSQL Integration |
|---|---|---|---|---|
| `372080f4f` (suite head) | success (run 11450) | success (run 4030) | success | success |
| `afae6502f` (merge 6) | **failure** (run 11481, id 49860715155) | success (run 4041) | success | success |
| `36a26529f` (H2b) | **failure** (run 11482, id 49867255446) | **failure** (run 4042, id 49867255230) | success | success |

Every job in the failing runs reports `n_steps=10` (python) and `n_steps=18` (web), so the account-level
zero-step refusal that blocked AUTH-001's landing is over: jobs are scheduled, run steps, and fail on their own
test output. Raw excerpts are in `actions-logs-merge5-6.txt` beside this note.

## Red 1 — python suite: this line's, and it is fixed

`.github/workflows/ci.yml` exports `P6_TEST_POSTGRES_DSN` for a `postgres:16` service on 127.0.0.1:5432, and
`tests/test_migrations_summarize_store.py:288` aliases that variable into `CONSTRUCTION_PM_POSTGRES_DSN`. So the
live Postgres half of this file runs in CI, which is what made merge 5's registry move visible there.

- On `afae6502f` the failing assertion is `>  assert [step["version"] for step in report.applied] == [_STEP_VERSION]`
  with `E  assert [55, 56, 57] == [55]` — main's convergence boot meets this unit's two new steps.
- On `36a26529f` the failing test is the same one,
  `tests/test_migrations_summarize_store.py::test_the_step_converges_the_out_of_registry_shape_without_moving_it`,
  at line 442 with `AttributeError: 'dict' object has no attribute 'version'` — this line's own repair read the
  report as step objects, where `apply_migrations()` returns dicts (the file's own lines 393 and 412 say so, and
  both passed in the same run).

One test, three python matrices, same line number on each. The fix is `[step["version"] for step in rest.applied]`,
which is the shape the file already uses; nothing about the assertion's meaning changes.

## Red 2 — Web CI: not this line's

`36a26529f` fails at step *Browser E2E for rendered assistant avatars* with `E2E FAILED: WAIT_TIMEOUT: schedule
flyout opens`, after every assertion listed before it passed (`ok stale layout write fails closed…`,
`ok typed Jalali date entry…`, `ok WBS parent/child writes…`). The schedule flyout is not this unit's surface.

The content claim is decided by tree identity: `git rev-parse afae6502f:apps` and `git rev-parse 36a26529f:apps`
are both `736f144945bb366214b951017435e1846166e7f6`, and `git diff --name-only afae6502f 36a26529f -- .github
scripts e2e` is empty. Same client bytes, same workflow, same E2E script — and that same tree was green on
`afae6502f` eleven minutes earlier. The only paths that differ between the two heads are three `tests/*.py`
files and this bundle's own docs, none of which the web workflow reads. So the web red is runner
nondeterminism, recorded as such rather than smoothed over; a re-run on the fixed head is what stands or falls.

## Re-run on the fixed head (`c146e3cba`, captured 18:58Z)

| Workflow | Result at capture | Run id |
|---|---|---|
| Client Typecheck | success | 49876207293 |
| PostgreSQL Integration | success | 49876207150 |
| ConstructionPM Web CI | **success** | 49876207050 |
| ConstructionPM CI | **success** | 49876207029 |

The web workflow went green on a head whose `apps` tree is the same `736f144945bb366214b951017435e1846166e7f6` that
had just failed, which is exactly what the tree-identity argument above predicts: identical client bytes, identical
workflow, opposite outcome. The python workflow also went green, on its first attempt (`run_attempt=1`), which closes
Red 1 the same way it was opened: the two failing assertions lived in `tests/test_migrations_summarize_store.py`,
CI runs that file live through `P6_TEST_POSTGRES_DSN`, and both edits are in `c146e3cba`. Four workflows, no reruns.

`tools005-ci-record.mjs` still writes the final census at closeout for whatever head actually lands, including each
job's step count, so this table is the capture-time state rather than the record of the merged commit.

## Note on the local leg transcripts

My first reading of the local python legs was wrong and is corrected here rather than left in the log. At 19:05Z I
sampled `gates/tools005-merge5-python.txt` mid-leg A, concluded the harness had cut the shell at its ten-minute
limit, and renamed the file as a no-verdict attempt. The shell was still running: it went on to finish green — leg A
`181 passed in 877.72s` with `LEG_A_EXIT=0`, leg B `174 passed, 7 skipped in 851.73s` with `LEG_B_EXIT=0`, all seven
skips naming `CONSTRUCTION_PM_POSTGRES_DSN is not configured` — inside the file I had labelled as having no verdict.
That transcript is now `../gates/tools005-merge5-python.attempt4-green-on-c146e3cba.txt`, the paragraph I had glued
into it is removed, and `../gates/tools005-merge5-python.attempt4-renaming-incident.txt` records the mechanics:
renaming a file an open shell holds keeps the writes flowing to the renamed inode, and the ending shell's
by-name `echo` leaked a stray `python_done=0` into attempt 5's fresh log. Attempt 5 (`bd4p8ox2h`, started
19:03:34Z) is the independent re-run on the same head; the two overlapped only while attempt 4 was in its
no-DSN control leg, so neither touched the live database during the other's window.
