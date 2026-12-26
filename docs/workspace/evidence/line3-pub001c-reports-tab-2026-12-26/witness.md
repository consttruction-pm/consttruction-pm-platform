# PUB-001c — the Reports tab publishes the project's reports; PR #2853

Unit branch `line3/pub001c-reports-tab`, off main `cad3ffdfa`, server commit `ac0d6a4c8`, code commit
`9111b2ffb`, PR [#2853](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2853), decision
register **D-728** (and **D-727**, where PUB-001b's section moved in this same commit). A product unit:
chapter 10 step 10 makes the tab part of the publish procedure — "Click the Reports tab and specify which
reports to include in the Web site." (printed p. 3 of 5,
`docs/reference/help/engineering-v26/pages.txt:22841`) — the chapter's own section "Publish reports on a
Project Website" (`:22872`) marks the tick (`:22878`) and assigns the names (`:22879-22880`) before its step 7
says "The reports are added to the project Web site's HTML folder." (`:22892-22894`, printed p. 4 of 5), and
printed p. 129 of 187 (`:34716-34718`) names the two controls: "Include in project web site: Mark to include
reports on the project Web site." and "Report Name: Specify the reports you want to include on the project
Web site." The dialog painted neither control and its divergence note claimed the gap.

## What ships

- Server (`src/construction_pm/project_website.py`): `WebsiteReport` / `WebsiteReportSource` /
  `assignable_reports` / `reports_options`, `reports_enabled`, and `render_project_website(..., reports=…)`
  emitting `reports/index.html` plus one `reports/N.html` per assigned report over the run the project
  already stored, wired into the site index beside the graphics group. `catalogue()` answers
  `report_subjects`; `MAX_REPORT_ROWS_PUBLISHED = 500` bounds a page and the page says so.
- Persistence (`deployment/migrations.py` step 72 `project-website-report-columns`):
  `include_reports` and `report_ids_json` on `p6_project_website`, both dialects, catalog-read-then-ALTER so a
  fresh deployment skips the columns `_SITE_DDL` already makes, re-runnable.
- Composition (`src/construction_pm/http/production_composition.py`): `_ComposedWebsiteReports` stamps each
  definition from `list_runs` alone — one listing per definition, no cell read — and pays `read_run` only for
  the ids a publish actually carries.
- Routes (`src/construction_pm/http/project_website_routes.py`): the two row keys ride create/update and the
  listing's `reports` read, and `WEBSITE_REPORT_NOT_FOUND` now answers 404 beside `WEBSITE_LAYOUT_NOT_FOUND`
  rather than 400.
- Client: `apps/web/src/project-website-api.ts` parses the reports read and the `include_reports`/`report_ids`
  row keys strictly, with bilingual refusal strings for the three codes; `apps/web/src/workspace-project-website.ts`
  paints the group — legend "Reports", tick off, boxes disabled until it is ticked, each box stamped with the
  run state it read, an empty-state note when the project stores nothing — and the note stops at
  "per-element scheme editing is not built".
- Harness: `apps/web/e2e/project-website-v26.mjs` gains scenario **07**, moves Close to **08**, and reads the
  dialog from a settled frame (`settledDialogState`).

## Rules 1 and 3, and where the shape is CUBI's

Which reports exist is answered from the shipped store, not asked: the composition delegates to the product's
own report API (`list_runs` / `read_run`) under the caller's auth context, so there is no new SQL surface and
no invented registry. An id outside what that read offered is a refusal (`WEBSITE_REPORT_NOT_FOUND`) rather
than a surprise page.

Help says the reports are "added to the project Web site's HTML folder" and nothing about what a report page
shows, so the rendering is a named inference and D-728 records it as one: the latest stored run's cells, in
the definition's column order, with the run's id, date and actor stated on the page, every value escaped by
the same path the rest of the site uses. A definition with no run is Help's unprinted case; the site prints
the assignment and says "never run" instead of an empty table, because a chapter that publishes a stored
result cannot be served a fabricated one. The file names are CUBI's too — `reports/index.html` and
`reports/1.html…` mirror the graphics group of D-727, since Help treats both tabs as one folder.

## Measured, not asserted

- `py -m pytest tests/test_project_website_reports_v26.py -q` → **28 passed in 27.30s**: the two normalizers
  and `_bool` strictness; page counts 8 / 10 / 11 / 12; the run stamp and the "never run" case; the truncation
  disclosure; the create-side and update-side tick rules; the three refusal codes; `catalogue()`'s
  `report_subjects`; a service built without a report store; the SQLite round-trip and the migration-step-72
  shape (AST: catalog read before ALTER, no try/except) over fresh, legacy and half-migrated fake connections;
  the composition cost legs (`list_runs` ×3 / `read_run` ×0 for a tab read, `read_run` only for the carried
  id); and the three Help legs below.
- `py -m pytest tests -k project_website -q` → **102 passed, 40 skipped in 142.31s** (the skips are the
  `pytest.mark.postgres` legs CI runs).
- The Help citations are now a test, not a comment:
  `test_every_help_line_the_reports_legs_cite_says_the_sentence_they_quote` resolves `:22841`, `:22872`,
  `:22878`, `:22879-22880`, `:22887`, `:22892-22894`, the "Page 4 of 5" footer, `:34716-34718` and the
  "Page 129 of 187" footer against the tree, split on LF only;
  `test_the_folder_sentence_is_not_in_the_chapter_procedure_range_it_was_first_cited_as` keeps `:22874-22880`
  wrong. Both exist because the first cut read `pages.txt` with `str.splitlines()`, which counts the file's 815
  form feeds as line breaks and sat every number two lines early. The same counting had left PUB-001's own
  module docstring in chapters 11-12: `pages.txt:23151` is "layout and draw a Gantt chart or TSLD.",
  `:23171` a copyright footer, `:23263` "3. Type notes in the Add Notes box.", `:23327` a blank line,
  `:23383` the word "Chapter 11". The five now read `:22733`, `:22753-22755`, `:22843-22845`, `:22906-22908`
  and `:22958-22962` — the printed pages they claim were correct, the numbers were not — and
  `test_the_module_docstrings_help_numbers_point_at_the_sentences_they_quote` pins each of those lines plus the
  "Page 1/2/5 of 5" footers (`:22778`, `:22832`, `:22969`). The four other `pages.txt:23xxx` carriers in the tree were then resolved and are
  correct, so the defect is confined to this file (see the follow-up section): `summarize.py:5`,
  `summarize_persistence.py:4` and `project_lifecycle_routes.py:1141,3746` cite `:23396-23420` and the roll-up
  passage they quote is printed at `:23402-23410` inside it; `deployment/migrations.py:1687` cites
  `:23527-23532` for the Project Baseline sentence at `:23530-23532`.
- `npx tsx --test src/project-website-api.test.ts src/workspace-project-website.test.ts` (in `apps/web`) →
  **45 passed / 0 failed**.
- `node --check apps/web/e2e/project-website-v26.mjs` → clean; 8 scenarios (01 dialog, 02 publish, 03 edit,
  04 schemes, 05 delete, 06 Graphics, 07 Reports, 08 Close).
- Gates: `node line5-closure-census.mjs` → **GREEN**; `LINE5_CENSUS_CONTROL=1` → **CONTROL PASS: all 8 planted
  falsifications were refused**; `node register-run-claims.mjs` → **14 claims, 0 rows refusing**;
  `tests/test_matrix_row_shape.py`, `tests/test_e2e_harness_register_census.py`,
  `tests/test_witness_report_gate_contract.py` → **48 passed in 9.92s**.
- Documents: register and matrix both keep CRLF with 0 lone LF; `### D-726` ×1 (ADM-005d), `### D-727` ×1
  (PUB-001b), `### D-728` ×1 (this unit), the rules block ×1.
- Pre-flight of the harness before any browser window is spent:
  `node docs/qa/tools/v26-help-parity-audit/preflight-witness-hooks.mjs apps/web/e2e/project-website-v26.mjs`
  → attr names **24/24**, attr=value **19/20**, command ids **1/1**, api routes **3/3**. The one finding is
  `value="admin"`: the persona buttons are painted by the preview server
  (`src/construction_pm/preview/server.py:988-994`, `<form … class="persona"> … <button type="submit"
  name="role" value="{role}">`), which is outside the tool's `apps/web/src` scan root. The selector is on
  main too (that harness's line 263) and in twenty-plus CI-green harnesses, so the red is the tool's scope,
  not this harness's; widening it is a separate unit.
- Full Python suite: **not quoted from a local run.** `py -m pytest tests -q` on this head reached 25% of a
  twelve-thousand-test tree with 0 failures before this session's 15-minute window ended, and the process
  tree could not be confirmed dead, so no tally is claimed here. CI's `test (3.11/3.12/3.13)` matrix is that
  leg and the merge waits for it; `postgres`, `web`, all four typechecks and Vercel were already SUCCESS on
  the code head `9111b2ffb`, and every leg re-runs on the docs head this commit lands on.

## Witness status

Not dispatched yet, and this pack does not claim a browser leg. Scenario 07 stores a definition and a run
through the product's own report routes — a preview project starts with no definitions, and the site publishes
what the project stored — then ticks the tab, assigns, publishes, fetches `reports/index.html` and
`reports/1.html` back off the served site, reads the stored row back through the listing, restores it in Edit,
clears the tick and shows the folder answering 404 after the republish. `line5-browser-witness.yml` is
dispatched on the landed sha with `-f harness=project-website-v26.mjs`, and register row 86 re-books from that
artifact: 6 booked scenarios today, 8 from the head this unit lands on. The same run discharges the leg
PUB-001b owed (see the amendment appended to that pack).

## What this does not claim

The row stays `WIRED_WRITE`. The per-element scheme customizer (printed "Click Edit Scheme to modify the
specified scheme or select another scheme", PUB-001d) is not built, the publish directory remains the
documented divergence from printed p. 2 of 5 that D-706 left open, the report pages are a named inference
rather than a printed layout, and no Chromium witness has yet walked scenario 07 on a landed sha.
## Follow-up this unit books

PUB-001e: coverage, not correctness. `src/construction_pm` carries its Help citations in comments and
docstrings, and nothing resolves them — HS-018's `F-CITATION-COVERAGE` gate reads the register's, which is why
the reports legs' two-line drift was caught here by hand and PUB-001's own docstring was not caught at all
since PUB-001 landed. The unit is a gate that walks the source tree, resolves every `pages.txt:NNNNN` (or bare
`:NNNNN` inside a Help citation) against the LF-numbered file, and fails on a number whose quoted sentence is
not on the line it names — with the already-measured exceptions below written into it as passing fixtures.

Measured while booking it, so the scope is honest: the four other carriers of a `:23xxx` number are correct.
`summarize.py:5`, `summarize_persistence.py:4` and `project_lifecycle_routes.py:1141,3746` cite
`:23396-23420` for the roll-up passage, and that passage — "Rolling up data with the summary service", with
"roll up and save resource quantity, cost, and/or custom field information" — is printed at `:23402-23410`
inside the range; `deployment/migrations.py:1687` cites `:23527-23532` for the Project Baseline sentence, which
is `:23530-23532`. The defect was confined to the file this unit touched.

## Witness outcome (2026-12-26)

The dispatch this pack promised was made on the landed sha `e04129086885ac412320c2937d53acfc5c9ea618` — run
51929978959 of `line5-browser-witness.yml`, `-f harness=project-website-v26.mjs` — and it came back RED.
Scenario 01 failed at `apps/web/e2e/project-website-v26.mjs:355` with
`Error: ASSERTION_FAILED: graphics legend is "Graphic"`: the Graphics group's legend read one character shorter
than `apps/web/src/workspace-project-website.ts:388` paints it. Nothing else in the dialog was red — the
heading, the privilege line, all three divergence-note assertions, and the presence of both new groups were
reached and passed before it, and the artifact carries no console error, no page exception and no failed API
call. Consequences, stated rather than glossed: ledger row 86 stays at six scenarios because a red artifact
books nothing (HS-024), PUB-001b's owed leg is not discharged by this run, and the "Measured, not asserted"
tallies above are unaffected because they are unit and gate legs rather than the browser one. The explanation
this pack inherited — a frame caught mid-repaint — is falsified by this same artifact; PWRC-19 ships the
instrument that has to answer it, and its pack records what has and has not been ruled out.