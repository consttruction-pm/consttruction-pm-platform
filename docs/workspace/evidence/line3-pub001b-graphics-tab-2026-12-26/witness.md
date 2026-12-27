# PUB-001b — the Graphics tab publishes the project's layouts; PR #2848

Unit branch `line3/pub001b-graphics-tab`, off main `0d76b4858` (the ADM-005 booking squash), code commit
`74cb1badf`, PR [#2848](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2848), decision
register D-726. This is a product unit, not a booking: Help's chapter 10 step 9 makes the tab part of the
publish procedure ("Click the Graphics tab and specify which activity or tracking layouts to include as
graphical reports in the Web site.", printed p. 3 of 5, `docs/reference/help/engineering-v26/pages.txt:22839-22840`)
and printed p. 85 of 187 (`:32410-32414`) names the three controls it has to carry — "Include in project web
site: Mark to include the activity and tracking layouts on the project Web site." over separate "Activity
Layouts:" and "Tracking Layouts:" lists. The publisher dialog painted none of it and its divergence note said
so; that sentence is the thing this unit makes false.

## What ships

- Server (`src/construction_pm/project_website.py`): `GRAPHICS_FAMILIES`, `normalize_layout_selection`,
  `WebsiteLayout`/`WebsiteLayouts`/`WebsiteLayoutSource`, `assignable_layouts` + `graphics_options` reading the
  layouts the caller can actually see, and `render_project_website(..., layouts=…)` emitting
  `graphics/index.html` plus one `graphics/N.html` per assigned layout over the snapshot the publication already
  stores, wired into the site index. `catalogue()` answers `graphics_families`; the routes
  (`src/construction_pm/http/project_website_routes.py`) carry the three keys through create/update and the
  listing's `graphics` read.
- Persistence (`project_website_persistence.py`, `deployment/migrations.py` step 71
  `project-website-graphics-columns`): `include_graphics`, `activity_layouts_json`, `tracking_layouts_json` on
  `p6_project_website`, both dialects, re-runnable.
- Client: `apps/web/src/project-website-api.ts` parses the read and the row keys strictly and adds four bilingual
  refusal strings; `apps/web/src/workspace-project-website.ts` paints the group — legend "Graphics", tick off,
  boxes disabled until it is ticked, two families, an empty-state note when the deployment mounts no layout
  register — and the divergence note now stops at "Reports tab and per-element scheme editing are not built".
- Harness: `apps/web/e2e/project-website-v26.mjs` gains scenario **06** ("Graphics tab assigns the project's
  layouts and the site serves their report pages"); the close scenario moves to **07**, so the harness runs
  7 scenarios where row 86 currently books 6.

## Rules 1 and 3, and where the shape is CUBI's

Which layouts exist is answered from the shipped stores, not asked: `TrackingLayoutStore.list_visible` for the
tracking family, the injected P6 activity-layout repository for activity, under the caller's visibility — no new
SQL surface, no invented registry. Because the dialog can only offer what that read returned, an id outside it is
a refusal (`WEBSITE_LAYOUT_NOT_FOUND`, HTTP 404) rather than a surprise page on the site.

Help is genuinely silent about what a "graphical report" looks like, so the rendering is a named inference, and
D-726 records it as one: one page per assigned layout plus a group index, the layout's own column sequence, its
name and family stated on the page, values from the stored snapshot only, every cell escaped by the same path
the rest of the site uses. A column the snapshot does not carry prints empty and the page counts it ("2 of 3
column(s) read from the published snapshot") instead of inventing a number — printed p. 71 keeps cost and
earned-value information behind separate privileges, which is why `activity.total_float`
(`src/construction_pm/p6_field_registry.py:106`) stays unmapped deliberately.

The tick against the ids is the one place a payload can contradict the dialog, and the two halves answer
differently: a create that names layouts with the tick off is refused (`INVALID_WEBSITE_INCLUDE_GRAPHICS`)
because create asserts both at once; an update that turns the tick off clears the assignment in the same write
because p. 85 makes the tick the carrier, and the panel reaches that state with one click. Recorded as an
inference, not a quote.

## Measured, not asserted

- `py -m pytest tests/test_project_website_graphics_v26.py` → **16 passed in 2.24s** (normalizers and `_bool`
  strictness; the additive boundary; 8 pages vs 11; unanswerable-column disclosure; no-register deployment;
  unknown-id refusal with the family pools kept apart; create-side refusal; the graphics read and `catalogue()`;
  a service built without a layout source; the HTTP legs — `GET …/graphics`, POST publish 201,
  `GET …/files/graphics/index.html` 200, `graphics/9.html` 404, refusals carrying `code`; the SQLite round-trip
  with rename keeping the assignment and tick-off clearing it; a row built from `_SITE_DDL` minus the step-71
  lines; step 71's tail slot, additivity and double-run on both dialects; render-only-when-asked; the canonical-id
  snapshot map).
- The five website suites together (`test_project_website_graphics_v26`, `test_project_website`,
  `test_project_website_persistence`, `test_project_website_routes`,
  `test_project_website_production_composition`) → **69 passed in 20.68s**, 0 failed.
- `apps/web` TS gate: `npx tsc -p tsconfig.test.json --noEmit` → `TSC_EXIT=0`;
  `npx tsx --test src/project-website-api.test.ts src/workspace-project-website.test.ts` →
  **tests 33 / pass 33 / fail 0** (13 of them new here: the graphics selection truth table, the blank draft and
  `${BASE}/graphics`, bodies that always name the three keys, the listing carrying the read and absence staying
  quiet, bilingual Graphics refusals, the pre-step-71 row and the two malformed reads; and on the panel side, the
  fieldset painted from the read, boxes disabled before the tick, ids riding the publish, clearing the tick
  dropping the assignment, an id the read never offered being unsmugglable, the empty-register painting, Edit
  restoring the stored assignment, and the note no longer claiming Graphics in English or Persian).
- Harness: 7 scenarios (ids 01–07), `node --input-type=module --check` clean, 29,572 bytes, CRLF, lone LF 0.
- `py -m pytest tests/test_migrations_*.py tests/test_project_website*.py` after the rewrite →
  **298 passed, 8 skipped in 154.90s**; the migration files carry the step-71 tail pins (every
  `PRODUCTION_STEPS` count, name list, version list and `_STEP_VERSION + 71` offset in that suite moved with the
  new step).
- CI on head dc94ffe9e: the four typecheck legs and `Vercel Preview Comments` came back SUCCESS, and
  **postgres came back FAILURE** with the eight live integration legs named under defect (1) below. The local
  SQLite suite could not see that failure, which is why the merge waits on CI rather than on a green local run.
- Witness-ledger gates on this tree: `line5-closure-census.mjs` → **GREEN** with
  `register=140 rows, line-5 verified=32 partial=1 zero-scenario=0`; `LINE5_CENSUS_CONTROL=1` →
  **CONTROL PASS: all 8 planted falsifications were refused**; `register-run-claims.mjs` →
  **14 claims, 0 rows refusing** and `0 cited runs absent from the map`.
- Document gates after this record: `tests/test_matrix_row_shape.py`,
  `tests/test_register_evidence_citations.py`, `tests/test_register_run_claim_gate.py`,
  `tests/test_e2e_harness_register_census.py`, `tests/test_project_website_booking.py` →
  **59 passed in 114.83s**. Register and matrix both keep CRLF with 0 lone LF; `### D-726` ×1, the rules block ×1.
- Additivity is proved by bytes, not by prose: the leg compares the unticked publication against the plain one and
  requires the same file set and an identical `index.html`, and scenario 06 requires the graphics-free republish to
  come back to exactly 8 pages with the removed `graphics/index.html` answering 404.

## Two defects — the second one introduced by the first fix, and caught by CI's live Postgres legs

1. Step 71 read `ALTER TABLE p6_project_website ADD COLUMN IF NOT EXISTS …`. That form is correct here —
   migrations run only on the Postgres boot (`initialize_production_schema` takes `pg_advisory_xact_lock`,
   `deployment/schema.py:40-51`, called from `production_runtime.py:2670`) and SQLite never reaches a step, its
   register building `p6_project_website` from `_SITE_DDL` — but a true sentence about SQLite sitting in the same
   file led me to replace it with a plain ALTER plus a `try/except` over both dialects' "already there" messages.
   Live Postgres rejected that: a deployed database already carries the three columns, so the ALTER raised
   `duplicate_column`, and because Postgres aborts the whole transaction on a failed statement every later
   statement of the bootstrap died with `InFailedSqlTransaction:25P02` — `ledger_version=70` against
   `runtime_version=71`, eight integration legs red on CI run 51891856899
   (`test_postgres_project_checker_live`, `test_postgres_schema_catalog_live`,
   `test_postgres_top_down_estimation_register_live`,
   `test_cubi_database_operationalization_postgres_live`). The step now reads `information_schema.columns` and
   skips the columns that exist, which is the pattern this module already uses for conditional DDL; the leg that
   used to pin the exception path now enforces the semantics instead — a fake connection that aborts the moment an
   existing column is altered, three cases (fresh deployment, legacy database, half-migrated database) and an AST
   walk that fails if any `try` returns to the function.
2. The typed client rebuilds its objects field by field, so `graphics`, `include_graphics`, `activity_layouts` and
   `tracking_layouts` were dropped at parse time: the panel painted an empty Graphics group while the server was
   answering layouts, and Edit silently lost the stored assignment. `parseLayoutOption`/`parseGraphics` name them
   now — with strictness kept, so a malformed read is `WEBSITE_BODY_INVALID` and a pre-step-71 row simply has no
   keys.

A third, smaller one: the snapshot map answered the registry's long aliases but not the canonical ids
(`p6_field_registry.py:361,368`), so a tracking layout's Status column printed blank. The map carries both
spellings now, and a leg pins it.

## What this record does not claim

- The row stays **WIRED_WRITE**, not VERIFIED. The browser leg booked in ledger row 86 came from
  run 51871587624 on `e1c1cac1e` at 6 scenarios; this branch adds scenario 06 and changes the dialog's own note,
  so the certificate for the Graphics tab can only come from a dispatch **on the landed sha**. Plan, to be booked
  by the follow-up: `gh workflow run line5-browser-witness.yml -R consttruction-pm/consttruction-pm-platform --ref
  main -f harness=project-website-v26.mjs -f sha=<landed-sha>` then
  `scenario-register-row-sync.mjs --artifacts=<pack> --head=<landed-sha> --run=<run> --only=project-website-v26
  --apply`. Row 86's 6→7 movement and the artifact pack belong to that leg; nothing here is booked as witnessed
  until it is.
- No claim about the Reports tab (chapter 10 step 10, `pages.txt:22841` — PUB-001c) or the per-element scheme
  customizer (printed "Click Edit Scheme to modify the specified scheme or select another scheme" — PUB-001d). The
  note that names them is asserted to stay in place by both the TS suite and scenario 01.
- No claim that a deployed preview offers a rich activity-layout list. The P6 activity-layout repository composed
  in `src/construction_pm/deployment/production_runtime.py` is not threaded into
  `_build_project_website_routes` (the single composition call is
  `src/construction_pm/http/production_composition.py:2355`), so the activity family answers the canonical Activity
  Table (default) while tracking layouts enumerate fully. Threading it is PUB-001b's booked residual, named in
  D-726 and in the matrix cell rather than discovered later.
- The full Python suite is CI's leg (three-interpreter matrix); the local run behind this branch is the website and
  document gates quoted above, and the merge waits for CI's own verdict.


## Amendment (2026-12-26, with PUB-001c)

This pack cited `D-726`; that section is now **D-727** in
`docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md`. The reason is a numbering collision, not a re-grade: ADM-005d
landed the same id on `ed41d42c1` before PR #2848's squash `b68d3eb0d` reached main, and one decision id has
to name one section, so the earlier landing keeps the number. Nothing measured above moved — the 16 graphics
legs, the website suites, the TS counts and the census lines are what they were on that head.

The browser leg this pack owes is discharged together with PUB-001c's, on one head:
`apps/web/e2e/project-website-v26.mjs` now runs 8 scenarios (06 Graphics, 07 Reports, 08 Close), and the
harness gained `settledDialogState`, which is also the honest reading of run 51898904977's red. That leg
scored `graphics legend is "Graphic"`; no commit in this repository's history paints a singular "Graphic"
legend, and the panel writes the whole frame in one `innerHTML` assignment — the read caught a frame
mid-repaint rather than a state an operator could see. Requiring two consecutive identical reads keeps the
witness measuring what is painted without softening any assertion, because the settled state is still what the
following `assert` calls compare against. See D-728.

## Amendment 2 (2026-12-26, PWRC-19)

The reading above of run 51898904977's red — "the read caught a frame mid-repaint rather than a state an
operator could see" — is withdrawn. The dispatch on PUB-001c's landed sha `e04129086` (run 51929978959) scored
the same `graphics legend is "Graphic"` through `settledDialogState`, which only answers when two reads 200 ms
apart agree, so the settle rule neither caused nor cured that value and a paint race is not its explanation. The
measurements in the paragraph stand: no commit in this repository's history paints a singular "Graphic" legend.
They now point at the served page rather than at the timing. `apps/web/e2e/project-website-v26.mjs` answers a
legend mismatch with the group's `outerHTML`, the legend's child nodes, every legend in the dialog and the served
`main.bundle.js` counted for `Graphics` against `Graphic(?!s)`, and the node suite pins
`<fieldset data-pw-graphics><legend>Graphics</legend>` in the markup the panel builds. See PWRC-19 and D-728.