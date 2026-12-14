# Workbook round-trip gate — commands and log index

Every figure in
[`ENGINEERING_IMPORT_FIDELITY_MATRIX.md`](../../../engineering/ENGINEERING_IMPORT_FIDELITY_MATRIX.md)
comes from `roundtrip.json` in this directory, which the witness wrote while driving the
real routes. `logs/` holds the raw output those numbers were parsed from.

## Host and invocation

```
repository: cubi-migration-reconciliation
HEAD at the run: b26cc97faaf81ea5a5f5925f9cc83d0acbe37ab9 (the increment was uncommitted
                 while it was being measured, so roundtrip.json also records the sha256
                 of each source file the run executed)
python: 3.13.9 (py -3; `python` is not on PATH on this host)
shell: Git Bash
```

Each pytest module ran as its own invocation, sequentially, with the repository's own
`src` on the path so the module under test is the one that gets imported:

```sh
cd cubi-migration-reconciliation
export PYTHONPATH="$PWD/src"
py -3 -m pytest tests/<module>.py -q > logs/<module>.log 2>&1
printf 'EXIT=%s\n' "$?" >> logs/<module>.log
```

The `EXIT=` line is what proves the process exited zero; a pytest summary line cannot
distinguish "8 passed" from "8 passed, then a teardown that exited red". The witness
parses it (`matrix_tables.py` prints it as a column).

## Modules

- Exchange / workbook / staging / resource gate (12): `test_exchange_workbook`,
  `test_exchange_calendar_relationship`, `test_exchange_api`, `test_exchange_registers`,
  `test_exchange_wbs_root_policy`, `test_staging_workflow`, `test_staging_smoke`,
  `test_p6_calendar_api`, `test_project_xlsx_export`, `test_p6_xlsx_adapter_integration`,
  `test_p6_resource_write_api`, `test_p6_resource_master_api`
- Fidelity / round-trip suite (17): `test_complete_project_roundtrip`,
  `test_round_trip_verification`, `test_reverse_mapping`, `test_excel_fidelity`,
  `test_golden_datasets`, `test_import_fidelity`, `test_p6_interchange_mapping`,
  `test_p6_interchange_roundtrip`, `test_p6_xer_fidelity`,
  `test_p6_xer_typed_roundtrip_certification`, `test_p6_xml_fidelity`,
  `test_msproject_xml_fidelity`, `test_p6_xlsx_codec`, `test_p6_xlsx_scope_validation`,
  `test_p6_mapping_api`, `test_p6_mapping_registry`, `test_p6_mapping_registry_api`

Counts are per module on purpose. `test_p6_calendar_api` has 37 test functions and 39
passing cases, and `test_p6_interchange_roundtrip` has 5 functions and 15 cases, because
those modules parametrize; adding module counts together would produce a number that
means nothing, which is what the previous revision of the matrix did.

## Web client gates

```sh
cd apps/web
npm test > webtest3.log 2>&1        # tsc -p tsconfig.test.json && tsx --test src/*.test.ts
                                    # then node --test preview-server.test.mjs
npm run typecheck > tsc3.log 2>&1   # tsc --noEmit
npm run build > build3.log 2>&1     # tsc -p tsconfig.build.json && esbuild bundles
printf 'EXIT=%s\n' "$?" >> <log>
```

`webtest3.log` contains both node:test runs: 2062 tests in 11 suites (which include the
8 workbook tests in `apps/web/src/workspace-exchange-workbook.test.ts`) and 16 tests in
the preview-server suite. Both exited 0 with no failures, cancellations or skips.

## Witness

```sh
cd cubi-migration-reconciliation
PYTHONPATH="$PWD/src" py -3 docs/qa/tools/workbook-roundtrip-witness/witness.py \
  --out docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/roundtrip.json \
  --pytest-log <module>=logs/<module>.log   # once per module, 29 times
```

The witness exits 1 unless the comparison has zero unexplained mismatches, no unexpected
source-only rows, and the source project's fingerprints are unchanged; `witness6.log`
records the run that produced `roundtrip.json`.

To re-render the matrix tables from the evidence file:

```sh
py -3 docs/qa/tools/workbook-roundtrip-witness/matrix_tables.py \
  docs/workspace/evidence/engineering-workbook-roundtrip-2026-12-11-qoder/roundtrip.json
```

## Browser evidence (Preview end-to-end)

The witness above never renders a page. [`browser-e2e.md`](browser-e2e.md) and
[`browser-e2e.json`](browser-e2e.json) record the same flow driven in a real browser, with
the produced files kept in [`browser/`](browser).

The server was started detached so it survived the tool-call budget of the session:

```powershell
Start-Process -FilePath "py" -ArgumentList `
  "-3","-m","construction_pm.preview","--database","<temp>\cubi-wb-smoke\e2e.sqlite3",
  "--web-root","apps/web","--port","4174" -PassThru   # pid 9156
```

and the page was driven through Qoder's in-app Browser automation: `goto` the exchange
route, read the accessibility tree, click `workbook-export`, intercept the
`URL.createObjectURL` blob, click `workbook-download`, then re-hash the saved file with
`hashlib` and compare it to the digest the page displayed.

The comparisons were computed afterwards, from the saved files only, with openpyxl:

```py
rows_a = {r[id_index]: dict(zip(header_a, r)) for r in sheet_a[1:]}   # joined on the
rows_b = {r[id_index]: dict(zip(header_b, r)) for r in sheet_b[1:]}   # identity column
for col in header_a:            # every non-identity contract column of every shared row
    compare(rows_a[key][col], rows_b[key][col])
```

so a row added or removed on one side shows up in `only_in_a` / `only_in_b` instead of
shifting the comparison. The same script compares the source export with a fresh export of
the source project taken after every write, which is the browser-run equivalent of the
witness's unchanged-fingerprint check.

## Gantt-bar defect probe

`INVALID_GANTT_DATA` appeared when the workspace was opened for the seeded project
`CUBI-REF-003`, so the cause was measured rather than assumed. A copy of the shared demo
database was served on a scratch port — the shared store itself was never served or written —
and every project was read through the application route:

```powershell
# Start-Process splits a bare array item containing a space, so the paths are quoted inside
# one argument string.
$env:PYTHONPATH = "<repo>\src"
Start-Process -FilePath "py" -ArgumentList `
  '-3 -m construction_pm.preview.server --database "<temp>\cubi-wb-smoke\gantt-triage.sqlite3" --port 4179 --host 127.0.0.1' `
  -WorkingDirectory "<repo>" -WindowStyle Hidden -PassThru      # pid 10592, stopped after the probe
```

```sh
curl -s -X POST -d 'role=admin&next=/workbench/' http://127.0.0.1:4179/preview/login
curl -s -b <cookies> -H 'X-Tenant-Id: cubi-preview-tenant' \
     -H 'X-Project-Id: CUBI-REF-003' -H 'X-Project-Revision: 1' \
     http://127.0.0.1:4179/api/v2/workspace/control-room/read
curl -s -b <cookies> -D - -o ref003.xlsx \
     http://127.0.0.1:4179/api/projects/CUBI-REF-003/exchange/workbook
```

Each returned payload was then evaluated against the four client conditions of
`validateGanttData`, per activity, and the workbook sheet was scanned for inverted date
pairs. The counts, the two offending rows, the snapshot provenance and the export digest are
in [`gantt-defect-probe.json`](gantt-defect-probe.json); the write-up is the
"Gantt-bar defect observed on the preview runtime" section of
[`ENGINEERING_IMPORT_FIDELITY_MATRIX.md`](../../../engineering/ENGINEERING_IMPORT_FIDELITY_MATRIX.md).
The workbook gates were re-run at the same head afterwards and are recorded in
`logs/test_exchange_workbook-reverify.log` and `logs/workspace-exchange-workbook-dom.log`.

## Not covered by this gate

The full repository test suite runs in CI on the pull request; this bundle records the
exchange, workbook, staging, resource, calendar and fidelity modules that the mission
asked to be measured, plus the web client gates. Real authenticated production accounts
are not covered — no such account was reachable.
