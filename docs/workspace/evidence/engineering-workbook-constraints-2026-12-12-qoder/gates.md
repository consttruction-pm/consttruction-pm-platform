# Constraint-sheet gate — commands and log index

Every figure in
[`ENGINEERING_IMPORT_FIDELITY_MATRIX.md`](../../../engineering/ENGINEERING_IMPORT_FIDELITY_MATRIX.md)
for this revision comes from `roundtrip.json` in this directory, which the witness wrote
while driving the real HTTP routes. `logs/` holds the raw output those numbers were
parsed from.

## Host and invocation

```
repository: cubi-migration-reconciliation
branch: feat/stage2-ai-assistant-v1-completion
HEAD at the run: cba538bc25a9a293063605d447084a8e8d548689 (the increment was uncommitted
                 while it was being measured, so roundtrip.json records the sha256 of
                 each of the thirteen source files the run executed)
python: 3.13.9 (py -3; `python` is not on PATH on this host)
shell: Git Bash
generated at: 2026-12-11T21:09:05.575632+00:00
```

Each pytest module ran as its own invocation, sequentially, with the repository's own
`src` on the path so the module under test is the one that gets imported:

```sh
cd cubi-migration-reconciliation
export PYTHONPATH="$PWD/src"
py -3 -m pytest tests/<module>.py -q > logs/<module>.log 2>&1
printf 'EXIT=%s\n' "$?" >> logs/<module>.log
```

The trailing `EXIT=` line is what proves the process exited zero; a pytest summary line
cannot distinguish "6 passed" from "6 passed, then a teardown that exited red". The
witness parses it and reports it as a column.

## Backend modules re-executed for this head

Reported per module. They must not be added together: `counts_are_unique` in
`roundtrip.json` says each module was its own pytest invocation.

| module | log | result |
| --- | --- | --- |
| `test_exchange_workbook` | `logs/test_exchange_workbook.log` | 9 passed, exit 0 |
| `test_exchange_api` | `logs/test_exchange_api.log` | 9 passed, exit 0 |
| `test_exchange_registers` | `logs/test_exchange_registers.log` | 5 passed, exit 0 |
| `test_exchange_calendar_relationship` | `logs/test_exchange_calendar_relationship.log` | 8 passed, exit 0 |
| `test_p6_constraint_api` | `logs/test_p6_constraint_api.log` | 6 passed, exit 0 |
| `test_exchange_wbs_root_policy` | `logs/test_exchange_wbs_root_policy.log` | 9 passed, exit 0 |

`test_exchange_workbook` grew from 8 to 9 functions because the `constraints` sheet gained
a row-count gate; `test_p6_constraint_api` grew from 5 to 6 because the register's
transaction ownership gained a regression test. The other 24 modules of the wider fidelity
suite were last executed at HEAD `b26cc97fa` and are listed in the matrix as continuity,
not as measurements of this head.

## The witness run

```sh
py -3 docs/qa/tools/workbook-roundtrip-witness/witness.py \
  --out docs/workspace/evidence/engineering-workbook-constraints-2026-12-12-qoder/roundtrip.json \
  --pytest-log test_exchange_workbook=logs/test_exchange_workbook.log \
  --pytest-log test_exchange_api=logs/test_exchange_api.log \
  --pytest-log test_exchange_registers=logs/test_exchange_registers.log \
  --pytest-log test_exchange_calendar_relationship=logs/test_exchange_calendar_relationship.log \
  --pytest-log test_p6_constraint_api=logs/test_p6_constraint_api.log \
  --pytest-log test_exchange_wbs_root_policy=logs/test_exchange_wbs_root_policy.log
```

`logs/witness.log` is that final run; `logs/witness-reverify.log` is an earlier run of the
same script from before the fixture gained its sixth constraint (`MANDATORY_FINISH`), so it
reports `fields_compared=264 exact=262`. The `roundtrip.json` in this directory is the
output of `logs/witness.log`, whose figures are the ones the matrix quotes
(`fields_compared=268 exact=266 documented=2 unsupported=0 unexplained=0`,
`constraint_refusal_codes` = the six codes, `constraint_rollback_clean=True`,
`WITNESS_EXIT=0`).

`logs/matrix-tables.md` is `py -3 docs/qa/tools/workbook-roundtrip-witness/matrix_tables.py
roundtrip.json` — the generated form of every table the matrix copies, so no figure in the
matrix was typed by hand.

## Web client gates

```sh
cd apps/web
npm test        > logs/webtest.log 2>&1   # tsc -p tsconfig.test.json && tsx --test src/*.test.ts
                                           # then node --test preview-server.test.mjs
npm run typecheck > logs/tsc.log 2>&1     # tsc --noEmit
npm run build     > logs/build.log 2>&1     # tsc -p tsconfig.build.json && esbuild bundles
```

| gate | result |
| --- | --- |
| `npm test` — DOM/behaviour suite | 2062 tests, 2062 pass, 0 fail, 0 skipped, exit 0 |
| `npm test` — preview server suite | 16 tests, 16 pass, 0 fail, 0 skipped, exit 0 |
| `npm run typecheck` | exit 0 |
| `npm run build` | exit 0; five bundles (`main` 4.9mb, `global-assistant-launcher` 581.5kb, `ai-workbench-entry` 545.4kb, `landing-entry` 503.6kb, `enterprise-entry` 488.7kb) |

The two `ℹ tests` summaries in `logs/webtest.log` are separate `node --test` processes
inside one `npm test`; they are reported as two rows and are not added together.

## What this bundle does not contain

- No browser evidence. `browser-e2e.json` and `browser-e2e.md` live in the previous
  bundle (`engineering-workbook-roundtrip-2026-12-11-qoder/`) and predate the
  `constraints` sheet, which is why the matrix says `no` in the `Preview E2E` column for
  constraints.
- No production account. No credential was requested, used or logged; the identities are
  the preview runtime's application test users. `REAL_ACCOUNT_VERIFIED` stays blocked.
- No merged branch. These gates authorize a commit of the increment, not a merge.
