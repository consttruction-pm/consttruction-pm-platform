# PCT-001 — Tools ▸ Approvals ▸ Status Updates (Help v26 Ch. 11 + Ch. 14)

Branch `pct/pct-001-status-updates`, PR [#2574](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2574).
Witnessed head: `ba4eb3e7fbb9503e00505a773c7291c399ca2fa6` (the report's `gitHead` and
`testedCodeSha` are both that commit). Register rows were added in `cd434b763`, and the CI
browser witness re-runs the same harness on that head.

## What the unit ships

| Layer | File | Notes |
| --- | --- | --- |
| Contract + service | `src/construction_pm/status_update.py` | `p6-status-update.v1` at line 104, `SUPERUSER_PROFILES` at 146, `hold_reason` answered on the card at 418, `project_counts` at 503, `group_updates` at 554, `override` at 1189, `send_email` at 1242 (answers `delivered: false` at 1269) |
| Durability | `src/construction_pm/status_update_persistence.py` | record / review / discussion registers, SQLite and Postgres; every value travels as a bound parameter and every identifier comes from a module constant |
| HTTP | `src/construction_pm/http/status_update_routes.py` | fifteen routes under `/api/projects/<id>/p6/status-update` — 7 reads (window, catalogue, cards, projects, `<id>`, `<id>/reviewers`, `<id>/discussion`) and 8 writes (submit, approve, reject, hold, remove-hold, override, `<id>/discussion`, `<id>/email`) |
| Gate | `src/construction_pm/privilege_gates.py`, `status_update.py:161` | every write needs `project.add_edit_activities_except_relationships`; Ch. 11's Note (checked out, opened exclusively, offline) refuses the whole family with its own code |
| Migration | `src/construction_pm/deployment/migrations.py:2130` | step 66 `status-update-register`; steps stay one-per-number 1…66 after the merge |
| Client | `apps/web/src/workspace-status-update.ts`, `status-update-api.ts` | mounted at `apps/web/src/main.ts:4152`, entrance at `apps/web/src/workspace-desktop-shell.ts:1785`; answers in the language the shell is in; `data-su-loading` marks the first read |

## Gates

| gate | result |
| --- | --- |
| `tsc --noEmit` (apps/web) | clean |
| status-update client tests | 59/59 — 33 `workspace-status-update.test.ts` + 26 `status-update-api.test.ts` |
| status-update server tests | 123/123 — 25 `test_status_update.py`, 49 `test_status_update_routes.py`, 25 `test_status_update_persistence.py`, 24 `test_status_update_production_composition.py` |
| production wiring | 17/17 `tests/architecture/test_production_runtime_route_wiring.py` |
| migration / schema-catalog tests | 28 passed (`test_migrations_schema_catalog.py`, `test_schema_catalog_routes.py`) over the merged step list |
| `npm run build` | clean; `dist/web/src/main.bundle.js` carries `data-su-loading` |
| browser witness | 17/17 legs, `exceptions=0 consoleErrors=0 apiFailures=0`, `witness_exit=0` |
| `build-help-coverage-matrix.mjs --check` | green — 974 Help topics, AUDITED_ROW 219, AREA_REVIEWED 691, OUT_OF_SCOPE 64 |
| `build-toolbar-parity.mjs --check` | green — 139 Help rows, 139 verdicts |
| `scan-shortcut-catalogue.mjs --check` | green — 27 shortcut rows match `DESKTOP_SHORTCUTS` |
| full `py -3 -m pytest -q` | running at the time of this commit; the number is appended below when it closes |
| full `npm test` (apps/web) | running at the time of this commit; the number is appended below when it closes |

Logs for the runs that are recorded here live in `gates/`; the witness transcript lives in
`witness/`.

## Witness

`apps/web/e2e/status-updates-v26.mjs` drives real Chrome against a disposable full-stack
preview it starts itself (report `baseUrl`, SQLite file outside the repository), over the real
routes — nothing is mocked and no fixture is injected.

| leg | what it measures |
| --- | --- |
| S0 | Ch. 11 step 1 — the entrance opens the window Ch. 14 prints, and the window carries the route's own vocabulary |
| S1 | the submission surface records a card and applies nothing to the activity |
| S2 | Ch. 14's Project List prints the route's pending/held/rejected counts |
| S3 | Group By (Project, Resource, Review) re-reads and groups by the server's own keys |
| S4 | Search narrows the cards to what the route answers for the same term |
| S5 | the three views show their own state only, and an empty view says so |
| S6 | Ch. 14's button rules (Hold is Pending-only, Remove Hold is Held-only) read off the painted buttons, and the card moves Pending → Held → Pending |
| S7 | the Out-of-Date mark when the activity moved after the card was written |
| S8 | the override procedure — retype the New column, Override, approve later |
| S9 | Approve writes the (overridden) value onto the activity and the card leaves all three filters |
| S10 | the reviewer rule stays behind the route: an unassigned card refuses with the engine's code and writes nothing |
| S11 | Reject stamps a reason against the field it belongs to and writes nothing to the activity |
| S12 | Discussions: all/sent/received, newest/oldest, Post, and the router's empty-note refusal |
| S13 | Reviewers and More… cards, and Send Email which claims no delivery |
| S14 | the same window in Persian, right-to-left |
| S15 | a read-only session reads the window and the route refuses its writes |
| S16 | the two error envelopes the window parses are the router's own answers |

`witness/witness-report.json` carries the per-leg observations; `witness/png-md5.txt` is the
digest list for the 28 captures.

## Instrument drift found while merging main

The first witness run on the merged head (`59f1450a8`) went red at S12 with
`exceptions=0 consoleErrors=0 apiFailures=0`:
`ASSERTION_FAILED: Ch. 14's Post button is not live for a reviewer: {"disabled":true,"label":"Post"}`
(`witness/S12-merged-run1-red.log`). That was the harness, not the product — the leg asserted
the reviewer rule from the snapshot taken while the discussion read was still in flight, and
while a request is in flight the window's single-write guard disables every button in the
panel, so the assertion measured the busy flag. `ba4eb3e7f` reads the settled window instead;
the rule itself was already pinned client-side (`apps/web/src/workspace-status-update.test.ts:2277`
for the enabled paint, `:2435` for the in-flight disabled paint). Run 2 (same code, uncommitted
driver) and run 3 (`ba4eb3e7f`, committed) both finished 17/17.

## Coverage register rows

Added to `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv` (lines 63-66) and
regenerated into `help-coverage-matrix.tsv` and `CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md`:

| Help topic | printed page | verdict |
| --- | --- | --- |
| Status Updates overview | 429 | PARTIAL |
| Approving or rejecting status updates | 430 | PARTIAL |
| Overriding status updates | 430 | PARTIAL |
| Putting status updates on hold | 431 | MATCH |

Every `path:line`, `file::test_name`, route count, and test count in those four rows was
re-checked against this tree after the merge; two citations had drifted with the merge
(`workspace-desktop-shell.ts` 1789 → 1785, `main.ts` 4194 → 4152) and were corrected.

## What is not claimed

The three PARTIALs are PARTIAL for one printed half each: "send an email to the submitting
user" and "Notify Team Member by Email" are recorded against the card and answer
`delivered: false`; CUBI ships no mail transport, so no leg claims a message arrived.

## Evidence handling

The 28 witness PNGs stay outside the repository (the owner's rule against committing bulky
test output); only their MD5 digests and the report JSON are committed here. The scratch tree
`CUBI_PCT001_OUT` (default `%LOCALAPPDATA%\pct001\witness`) and the gitignored
`apps/web/e2e/artifacts/` hold the images themselves.

## Security hand-off note

The `security-scan` skill was not available in this session, so the pre-push review was done
by hand over `origin/main...HEAD`: no `.env`/secret/credential paths in the diff, all fifteen
routes require a session before any read or write, every write passes the privilege gate and
the Ch. 11 module gate, and the persistence layer binds all values as parameters.
