# CB-26: the Tools > Reports flyout and the Report Wizard, witnessed on the running preview (2026-12-10)

Line 5, unit K098-K101. Harness `apps/web/e2e/reports-cascade-v26.mjs`, PR #2392.
Authority: Oracle P6 Professional Help v26 (G57535-02), Tools menu and Hot Keys, printed p.16
(`Alt-T, P` then `P`/`G`/`B`, and `Alt-T, W`); the rows are `ENG-KEY-K098`-`K101` in
`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md`.

## What this run is

A functional witness on the served build: `http://127.0.0.1:4216`, `gitHead 6ae3df73b27d22c84a38056a06fcee55f0c3fd28`,
`testedCodeSha 6ae3df73b27d22c84a38056a06fcee55f0c3fd28`, captured `2026-12-10T23:43:06.563Z`. Result
**7 pass / 0 fail** with `apiFailures 0`, `consoleErrors 0`, `exceptions 0`, `confirmPrompts 0`.
Project `preview-rps-01`, stored ids `GRP-CB26-6AE3DF777811` / `BAT-CB26-6AE3DF777811` / `RPT-CB26-6AE3DF777811`.
Every menu cascade is opened by CDP key events only — no mouse touches the menubar — while the
controls inside a dialog are driven by real clicks, because the product folds a draft in only when a
control is actually used. The keystrokes themselves are in the artifact's `keyLog`.

## Bundle provenance

- **5** built bundles hashed on disk and again over HTTP from the preview; **0** served differently from this checkout's build. Fingerprint `1bc73c5fecf5f2de` over 5 files (ai-workbench-entry.bundle.js c7955937, enterprise-entry.bundle.js 31e3c06c, global-assistant-launcher.bundle.js 69f10d36, landing-entry.bundle.js 8b47b3a9, main.bundle.js 81e9d2b8).  
- Frames this run wrote: **8** — reports-cascade-v26/01-S1.png, reports-cascade-v26/02-S2.png, reports-cascade-v26/03-S3.png, reports-cascade-v26/04-S4.png, reports-cascade-v26/05-S5.png, reports-cascade-v26/06-S6.png, reports-cascade-v26/07-S7.png, reports-cascade-v26/08-final.png.

## Per-scenario record

| Scenario | Claim | Recorded result |
| --- | --- | --- |
| S1 | `tools.reports` is a submenu trigger whose rows carry Help's letters, and W carries the wizard | 20 tools rows; flyout rows `tools.reports.window:p->reports`, `tools.reports.groups:g->dialog.report-groups`, `tools.reports.batch:b->dialog.report-batches`; wizard `w->dialog.report-wizard`, none disabled |
| S2 | `Alt-T, P` opens the flyout with no click anywhere | CDP key events only (Alt+T -> p): `tools.reports(3)` visible, `openDialogs []`, rows `Reports[p]` / `Report Groups…[g]` / `Batch Reports…[b]` |
| S3 | **K098** `Alt-T, P, P` opens the Reports window over the stored register | window tabs project -> schedule -> reports; `[data-report-row]` ids [] equal `GET /api/projects/preview-rps-01/reports` (`0` rows) converged on the first poll (`0` ms); tab label `Reports ×`, no table header rendered because the register was empty - the window's own note reads `No report definitions are stored for this project.` |
| S4 | **K099** `Alt-T, P, G` opens Report Groups over the stored groups and stores a new one | dialog opened by keys, groups `0 -> 1` on the server, `1` `POST /reports/groups`, dialog re-reads `GRP-CB26-6AE3DF777811` in `0` ms |
| S5 | **K101** `Alt-T, W` opens the Report Wizard on the server catalogue and Finish stores a report | wizard opened by keys; subjects `["activities","resources","risks"]` in `500` ms (`3` expected, list route `3`, catalogue route `3`), `busy false`, `error ""`; subject `activities` served `8` fields and all `8` became columns (`activity_id, name, activity_type, status, actual_start, expected_finish, duration, percent_complete`); definition read-back `Subject: ActivitiesColumns (8): Activity ID, Activity Name, Activity Type, Status, Actual Start, Expected Finish, Duration, Percent CompleteFilter: no parameter`; reports `0 -> 1` (`RPT-CB26-6AE3DF777811`), and the Reports window opened by `Alt-T, P, P` lists it (`windowRows 1`) |
| S6 | **K100** `Alt-T, P, B` opens Batch Reports and a batch built from stored reports persists | batches `0 -> 1` (`BAT-CB26-6AE3DF777811`) with members ["RPT-CB26-6AE3DF777811"] from report `RPT-CB26-6AE3DF777811`, run control `true`, offered list converged in `0` ms |
| S7 | Escape leaves nothing open and stores nothing | on the settled dialog: `openDialogs []`, every menu `expanded: false`, `0` writes, groups still `1` after `0` ms of settle; mid-load dismissal recorded below |

## Frames

8 pictures written by this run: `01-S1.png`, `02-S2.png`, `03-S3.png`, `04-S4.png`, `05-S5.png`, `06-S6.png`, `07-S7.png`, `08-final.png`.
The harness lists a frame only after confirming the file exists, so this list and the directory agree.

## Reference defect recorded alongside (not asserted)

Escape on a settled dialog left nothing open: openDialogs [], no flyout expanded, `0` writes, and the group count unchanged at 1 (the dialog had settled in 0 ms with 1 rows matching the server). Dismissal *during* the dialog's
first read is the case an earlier head failed on: `busyAtEscape: false` with 1 rendered rows at the keystroke, `closedAtEscape: true`, `openAgainAfterRead: false` — so on this head the keystroke closed the dialog and nothing re-showed it; the window that the defect needs did not open during this run, and it is named below rather than claimed here. No matrix row claims any Escape
behaviour, so this is carried as a reference defect (`tasks: dialogs reopen if dismissed mid-read`)
rather than folded into this witness's assertions.

## Register disposition

This document is evidence, not a flip. `K098`-`K101` stay `BLOCKED` in the committed matrix until the
owner picks the flip path (author the `ROW_DISPOSITIONS` entry per the `K089`-`K091` `basis: "PROBED"`
precedent, or re-baseline the `stage*` cascade artifacts), because `build-key-matrix.mjs` overwrites the
committed ledgers by absolute path and this clone holds no live-probe artifacts to regenerate from.
