# Workbook flow driven end to end through the browser

Companion to [`gates.md`](gates.md) and
[`roundtrip.json`](roundtrip.json). That bundle proves the flow over HTTP; this bundle
proves that a person following the same steps in the running application gets the same
result. The machine-readable values are in
[`browser-e2e.json`](browser-e2e.json).

## What was actually driven

Qoder's in-app Browser (Chromium) was operated through
`@qoder-space/in-app-browser`. Clicks went to the rendered buttons from the accessibility
tree, the workbook upload went through the real file chooser, and the exported files were
read back from the intercepted blob and saved to disk. Nothing in this section was
produced by calling an API from a test.

```
repository : cubi-migration-reconciliation
HEAD       : b26cc97faaf81ea5a5f5925f9cc83d0acbe37ab9 (the increment was uncommitted while driven)
server     : py -3 -m construction_pm.preview --database <temp>/cubi-wb-smoke/e2e.sqlite3
             --web-root apps/web --port 4174          (detached, pid 9156)
data       : throwaway SQLite file seeded for this run, never the demo or a user database
identities : preview-admin (project_admin), preview-viewer (viewer),
             preview-newcomer (project_admin with no project membership)
url        : /app/exchange?project=<id>&view=live
```

## The path

1. Sign in as the project administrator and open Import/Export on `preview-nse-02`.
   Rendered tabs: `export`, `import`, `history`; rendered actions: `reload`, `export`,
   `workbook-export`.
2. Click *Export complete workbook (XLSX)*. The page reports
   `preview-nse-02-exchange.xlsx · 14512 bytes · sha256 a66ae5cb…`; the intercepted blob is
   14512 bytes.
3. Click *Save workbook*. The file on disk is 14512 bytes with sha256
   `a66ae5cbfc05e761b6d6dcd2b9364870187a2f5a66de4a1c7748409ddd77778c` — the same digest the
   page displayed, computed independently afterwards with `hashlib`.
4. Switch to a target project, upload that exact file through the file chooser. Notice:
   `e2e-preview-nse-02-exchange.xlsx · 14512 bytes read`.
5. Click *Preview*, then *Apply*. All seven stages render as completed:

   ```
   upload|completed|sheet_count=10 · total_rows=18
   mapping|completed|entity_mappings_applied=7 · fields_mapped=72 · fields_unmapped=0
   validation|completed|total_checks=18 · passed=18 · warnings=2 · errors=0
   conflict_detection|completed|calendar_conflicts=0 · baseline_conflicts=0 · blocked_operations=0
   preview|completed|total_records=18 · estimated_duration_seconds=0
   commit|completed|records_persisted=17
   results|completed|total_errors=0 · total_warnings=0
   ```

   `18` rows counted, `17` persisted: the `project` row and the `manifest` rows are
   declared read-only in the preview warnings and are not written.
   Created block: `calendars: 2 · resources: 1 · wbs: 2 · activities: 6 · relationships: 6`.
   Notice: `Imported: 17 records`.
6. Click *Export* on the target and save. Re-export digests and the keyed comparison below
   come from those saved bytes, not from the objects the importer held in memory.
7. Click *Apply* a second time without re-validating, so the same idempotency key is sent.
   Notice `Replayed import: 17 records`, summary suffix `· replayed`, and the exchange
   history still shows exactly one `apply` row:

   ```
   EXR-workbook-4|apply|18|18/0|2026-12-11T15:15:33.736752+00:00
   EXR-workbook-3|preview|18|18/0|2026-12-11T15:15:10.482517+00:00
   EXR-workbook-2|preview|18|17/1|2026-12-11T15:04:37.273967+00:00
   EXR-workbook-1|preview|18|17/1|2026-12-11T09:30:02.931660+00:00
   ```

## Cell-level result of the browser round trip

Rows are joined on each dataset's identity column before comparison, so an inserted or
removed row cannot hide a change. See
[`browser-workbook-keyed-all.json`](browser/browser-workbook-keyed-all.json) and the
`comparisons` block of `browser-e2e.json`.

| dataset | source rows | target rows | shared | fields compared | exact | documented | unexplained |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `calendars` | 2 | 3 | 2 | 34 | 34 | 0 | 0 |
| `resources` | 1 | 1 | 1 | 8 | 8 | 0 | 0 |
| `wbs` | 3 | 3 | 2 | 8 | 6 | 2 | 0 |
| `activities` | 6 | 6 | 6 | 54 | 54 | 0 | 0 |
| `assignments` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `costs` | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| `relationships` | 6 | 6 | 6 | 30 | 30 | 0 | 0 |
| **total** |  |  | **17** | **134** | **132** | **2** | **0** |

The two documented values are `wbs.parent_wbs_id` on `WBS-NSE-DESIGN` and `WBS-NSE-PROC`,
which `wbs_root_policy=map` re-parents from the file's root `WBS-NSE-ROOT` onto the target
project's own root `WBS-e2e-wb-tgt2`. The source root row disappearing and the target root
row appearing are reported as expected differences, not averaged away:

```
wbs only in source : ["WBS-NSE-ROOT"]
wbs only in target : ["WBS-e2e-wb-tgt2"]
calendars only in target : ["CUBI-E2E-WB-TGT2-216731E2-CAL"]  (the target's own base calendar)
```

What the file carried is as important as the totals, because a fixture of empty cells
proves nothing: `2` calendars in the Jalali system, one `working-day` and one
`working-time` with a populated split-shift `daily_intervals` and a holiday; `3` WBS rows
and `6` activities whose names and codes are Persian text; `6` relationships including one
SS with `lag_value=2`; one resource linked to a calendar with a unit of measure. Every one
of those non-ASCII cells matched on the target. The full cell dump is
[`sheet-contents.txt`](browser/sheet-contents.txt).

## The source project was not touched by any of it

After every write above, the source project was exported again and compared cell-for-cell
with the export taken before the first write: 10 sheets, 394 cells, 0 differences,
including the manifest, whose `project_revision=2` note is unchanged. The byte digests
differ only because a zip entry stores a timestamp; the cells are what matter and they are
identical
([`browser-source-invariance.json`](browser/browser-source-invariance.json)).

## Authorization, observed in the browser and on the wire

| scenario | what the UI did | what the server answered |
| --- | --- | --- |
| Viewer opens Import/Export | `workbook-preview` action is not rendered; the file input carries `disabled`; Apply is disabled; notice `Your role cannot import data.` | — |
| Viewer posts an apply with a valid payload | — | `403 EXCHANGE_PERMISSION_DENIED` |
| Viewer uploads a workbook | file chooser refuses the upload (`BROWSER_UPLOAD_DISABLED`) | `403 EXCHANGE_PERMISSION_DENIED` |
| Viewer exports the project workbook | `workbook-export` stays rendered and works | `200`, 14512 bytes, digest matches the file the page saved |
| Viewer previews an already-uploaded workbook over HTTP | no upload affordance exists for that role | `200`, `valid=true`, 18 accepted |
| project_admin with no membership previews another account's project | — | `403 EXCHANGE_PROJECT_FORBIDDEN` |
| project_admin exports the same foreign project | — | `200`, 14512 bytes |

The viewer rows were only trustworthy after a real `POST /preview/logout`: the persona page
does not switch an already-active identity, so an earlier attempt measured the administrator
session and returned `400` instead of `403`. The order is what `apply_workbook` enforces —
`self._check(scope, context, Permission.PROJECT_WRITE)` at
`src/construction_pm/exchange_application.py:1857` runs before the idempotency-key and
payload checks — so an unauthenticated-for-write caller cannot learn anything about the
body of the request.

After the refused viewer attempt the target workbook was exported again and compared with
the pre-attempt export: 19 shared rows, 155 fields, 0 differences, and the same keyed
result; the exchange history still showed one `apply` row. A refused write is a write that
did not happen.

## WBS root policy in the UI

On a clean target (`e2e-wb-tgt2`, created by `POST /api/projects` during the run) the same
file produced two different outcomes from the same sheet:

| policy | summary | error rows | Apply |
| --- | --- | --- | --- |
| `reject` (default) | `Sheets: 10 · Rows: 18 · accepted: 17 · rejected: 1` | `wbs\|r4\|parent_wbs_id\|WBS_ROOT_CONFLICT` | disabled |
| `map` | `Sheets: 10 · Rows: 18 · accepted: 18 · rejected: 0` | none | enabled |

The refusal is surfaced as a row the user can see, not as a silent drop, and the file is
rejected as a whole until it is fixed.

## Limits of this bundle

- **No screenshot.** The Browser panel was never made visible in this session, so
  `activate()` and every screenshot call timed out. The evidence here is the accessibility
  tree, DOM text and attributes, real files on disk, and HTTP status codes. Whether the tab
  *looks* right is not claimed and remains unverified.
- `assignments` and `costs` carried 0 rows in the browser fixture, so those two datasets are
  not proven through the UI. The automated witness covers them with 2 rows each.
- The browser fixture has `FS` and `SS` relationships only; `FF` and `SF` are proven by the
  witness and the contract tests, not here.
- `exceptions` and `work_hours` were empty arrays on both calendars in this fixture, so
  those two fields were compared as empty values.
- Commit-failure rollback is proven by the witness (`ACTIVITY_PERSISTENCE_FAULT`,
  `rolled_back: True`, unchanged table counts), not by the browser run.
- Preview sessions are in-memory demo identities, and the bundle served was built from this
  working tree, not a deployment. Real authenticated production accounts stay blocked.
- One intermediate preview on the first target reported
  `accepted: 1 · rejected: 17` with `The workbook has refusals; the whole file is rejected
  until they are fixed.` The state that produced it was not re-observed afterwards, so it is
  recorded as seen and used for nothing.
- The tool-output channel dropped characters in some early reads (for example
  `heet_count=10`). Every value in `browser-e2e.json` is from a re-read that returned a
  complete, self-consistent record; the transcript record numbers are included per
  observation.
