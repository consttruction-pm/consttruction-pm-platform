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
HEAD at the run: 5df89b1e5fd4146ea644ae95a4d57c1b351f46a4 (the increment was uncommitted
                 while it was being measured, so roundtrip.json records the sha256 of
                 each of the sixteen source files the run executed)
python: 3.13.9 (py -3; `python` is not on PATH on this host)
shell: Git Bash
generated at: 2026-12-11T22:35:15.496252+00:00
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
| `test_exchange_workbook` | `logs/test_exchange_workbook.log` | 10 passed, exit 0 |
| `test_exchange_api` | `logs/test_exchange_api.log` | 9 passed, exit 0 |
| `test_exchange_registers` | `logs/test_exchange_registers.log` | 5 passed, exit 0 |
| `test_exchange_calendar_relationship` | `logs/test_exchange_calendar_relationship.log` | 8 passed, exit 0 |
| `test_p6_constraint_api` | `logs/test_p6_constraint_api.log` | 6 passed, exit 0 |
| `test_exchange_wbs_root_policy` | `logs/test_exchange_wbs_root_policy.log` | 9 passed, exit 0 |

`test_exchange_workbook` grew from 9 to 10 functions because the code-sheet refusal gate
was added: `test_workbook_code_rows_refuse_conflicts_and_dangling_references` exercises
nine refusal codes (`CODE_DEFINITION_CONFLICT_IN_FILE`, `DUPLICATE_CODE_VALUE`,
`CODE_ALREADY_EXISTS`, `CODE_VALUE_ID_REQUIRED`, `CODE_DEFINITION_MIXED_ROWS`,
`CODE_ASSIGNMENT_CODE_NOT_FOUND`, `CODE_ASSIGNMENT_VALUE_NOT_FOUND`,
`CODE_ASSIGNMENT_OWNER_NOT_FOUND`, `CODE_ASSIGNMENT_DUPLICATE_IN_FILE`) and asserts the
apply writes nothing.

## The witness run

```sh
py -3 docs/qa/tools/workbook-roundtrip-witness/witness.py \
  --out docs/workspace/evidence/engineering-workbook-codes-2026-12-12-qoder/roundtrip.json \
  --pytest-log test_exchange_workbook=logs/test_exchange_workbook.log \
  --pytest-log test_exchange_api=logs/test_exchange_api.log \
  --pytest-log test_exchange_registers=logs/test_exchange_registers.log \
  --pytest-log test_exchange_calendar_relationship=logs/test_exchange_calendar_relationship.log \
  --pytest-log test_p6_constraint_api=logs/test_p6_constraint_api.log \
  --pytest-log test_exchange_wbs_root_policy=logs/test_exchange_wbs_root_policy.log
```

`logs/witness.log` is that final run. `roundtrip.json` in this directory is the output,
whose figures are the ones the matrix quotes (`fields_compared=336 exact=334
documented=2 unsupported=0 unexplained=0`, `constraint_refusal_codes` = the six codes,
`constraint_rollback_clean=True`, `WITNESS_EXIT=0`). The code sheets contribute 68 field
values (48 for `code_definitions`, 20 for `code_assignments`), all exact.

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
  `code_definitions` and `code_assignments` sheets, which is why the matrix says `no` in
  the `Preview E2E` column for codes.
- No production account. No credential was requested, used or logged; the identities are
  the preview runtime's application test users. `REAL_ACCOUNT_VERIFIED` stays blocked.
- No merged branch. These gates authorize a commit of the increment, not a merge.
