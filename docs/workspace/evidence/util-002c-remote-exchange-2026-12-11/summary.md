# UTIL-002c / UTIL-002: the Chapter 13 remote-project exchange wizard, wired and witnessed (2026-12-11)

Line 3 follow-up, queue item 6's exchange half. Branch `enterprise/util-002c-remote-exchange`, PR #2398.
Authority: Oracle Primavera P6 Professional Help v26 (G57535-02), Chapter 13 "Working with remote
projects", printed pp.1-18 of `docs/reference/help/engineering-v26/pages.txt`, plus the menu, chord and
toolbar rows on printed pp.13, 14, 27, 28 and 46 of 93 in the same corpus.

## The measured gap

The server half was already merged and already served: `p6-remote-exchange.v1` catalogue, session,
advance, preview and apply routes over `project_remote_exchange.py` and
`http/project_remote_exchange_routes.py`. What did not exist was a surface a person could reach. No
File-menu row, no chord, no toolbar button and no dialog called `/p6/remote-exchange`, so Help's
central sentence —

> "Once a project is checked out, it can no longer be modified until it has been checked in" (printed p.1)

— was true of the routes only in the sense that they would honour it, and nothing in the product
proved it. UTIL-002 in the acceptance matrix said exactly that: "global search and remote-project
exchange absent". This unit closes the exchange half; Find/global search stays open.

## Help clauses this window implements, and how the pages were read

Page numbers are the **printed footers** of the corpus, not PDF positions. Chapter 13 begins at the
`\f` chunk index 503 — that chunk's own footer reads `Page 1 of 18` — so chunk *n* carries printed
page *n*-502. `apps/web/src/workspace-remote-exchange.test.ts` re-derives that mapping from the
footers and then requires every `p.N: "…"` attribution in the shipped module to be found on page N,
so a citation added later cannot pass unverified. `citation-audit.txt` in this folder is the
third-pass output over all shipped sources (module, routes, tests, harness); it reports 16/16 derived
citations landing on the page they name and 12/12 whole sentences confirmed.

The menu, chord and toolbar clauses come from a different numbering: the *Using Hot Keys* and
*Toolbars* tables of the same corpus, whose own footers read `Page N of 93`. In those tables a cell
wraps across lines with the neighbouring columns interleaved, so "Starts the Check Out / wizard. Use
the Check Out / wizard…" is matched as the cell fragments the page actually prints rather than as one
contiguous line. `summary-quotes-check.txt` in this folder is the mechanical pass over **every**
clause quoted in the table below: it cuts a page at its own `Page N of M` footer line, normalises
whitespace, and reports 31/31 quotations landing on the page this document names.

| Help statement (printed page) | What it forces in the window |
|---|---|
| "Choose File, Check Out" (p.2), "Choose File, Check In" (pp.3-4) | two commands on the File menu, named Help's own way, not one combined dialog |
| "Starts the Check Out wizard. Use the Check Out wizard to check out any open project." (p.28 of 93), "Starts the Check In wizard…" (p.27 of 93), Alt-F K / Alt-F H (pp.13-14 of 93), both buttons on the Action toolbar (p.46 of 93) | the same command reachable from menu, chord, rail and toolbar, with the icons registered once |
| "To move between different wizard windows, click Prev or Next" (pp.2 and 4) | the dialog walks the server's own window register; Finish is offered on the last window only |
| "To check out a project, it must be open." (p.2) | projects this session has not opened are greyed, and the server refuses the same selection independently (`tests/test_remote_exchange_routes.py` pins that a body cannot assert past it) |
| "Select Check out to XML." / "Select Check out to P6 Pro Local Database (SQLite)." (p.2) | the destination is the one the procedure's own title names, and Finish is withheld while it does not match |
| "Enter a password in the Enter new password and Confirm new password boxes" (p.2), "Enter the Login name and Password for the local database." (p.4) | the local-database legs carry login and confirmed password windows |
| "Optionally, for each project you selected to export, click Select.. in the Baselines to Export column…" (p.2), "Optionally select the baselines to import with the checked in projects and click Next." (p.4) | both baseline pickers are optional and separate from the project selection |
| "Double click the Import Action field to select how the project data is checked in." (p.3) | the Import Action window is a real answer, and Finish waits for it |
| "If you are connected to a P6 EPPM database, select the currency for the projects in the Currency Type dialog box." (p.3) | the eighth window appears only on the connected check-in road, and the code it collects comes from the administration currency dictionary |
| "The Delete field applies only to relationships to external projects, thresholds, activities, activity relationships, and activity resource assignments." / "Global data types are not affected by this setting." (p.3) | the Update Project Options window states its own scope, and global data types are excluded from it |
| "Existing global data which is used in the project is not updated when you check in a project." (p.4), "…the check in process uses Update Existing rules at the project level" (p.4) | the consequence text the finish panel carries is Help's, not an invented summary |
| "While you have projects checked out, other users will be able to open the projects in the EPPM database but will not be able to modify them." (p.1) | the warning the applied answer returns, which the harness reads verbatim |
| "The Checked Out By and Date Checked Out fields are blank when the Check Out Status is Checked In" (p.3) | the three status fields are read back from the session, and blank means blank |
| "If errors occur during the process of checking in from a local database, no data will be imported." (p.1) | an all-or-nothing apply on the server, and a refusal that does not leave a half-imported project behind |
| "You must have the Check In/Check Out Projects and Open Projects Exclusively project privilege to open projects using Exclusive mode." (p.87 of 93) | a named project privilege governs this family. CUBI has no privilege by that name; the gate is the `PROJECT_ADMIN` lease authority the lifecycle routes already enforced (`project_lifecycle.py:1389-1394`), so the *shape* — a planner refused, an administrator allowed — is Help's and the *identity* of the privilege is a documented divergence, not a match |

## What was built

| File | Role |
| --- | --- |
| `apps/web/src/remote-exchange-api.ts` | the contract client: catalogue, open, read, edit (PUT), advance, preview, apply, abandon (DELETE); strict parsing that treats a missing or non-string field as a contract defect rather than a guess |
| `apps/web/src/workspace-remote-exchange.ts` | the wizard: the server's window register drives the steps, unopened projects are greyed, Finish waits for the last window and for a writer's role, the exported document is offered from the answer's own bytes under the destination's name, and the Currency Type window renders the dictionary the server offers |
| `apps/web/src/main.ts`, `workspace-desktop-shell.ts`, `workspace-toolbar-registry.ts`, `workspace-command-help.ts`, `workspace-command-icons.ts` | the five command surfaces (`project.check-in` / `project.check-out`) so menu, chord, rail, toolbar and help note cannot drift |
| `src/construction_pm/p6_remote_exchange.py` | the conditional register (7 windows disconnected, 8 connected), `past()` vs `reached()`, and the currency rule: an un-offered code is refused at the window that offers it, an unanswered window is refused after it is passed |
| `src/construction_pm/http/project_remote_exchange_routes.py` | the currency dictionary snapshot read through `AdministrationApi.currencies(...)`, the two envelope keys `currency_types` / `currency_type`, and the audit detail |
| `apps/web/src/workspace-remote-exchange.test.ts` (24), `apps/web/src/remote-exchange-api.test.ts` (18) | DOM states and wire shapes over a stub transport, the corpus citation gate, the Finish-panel body-region rule, and the rule that the last window is never idle while it still owes its summary |
| `tests/test_p6_remote_exchange.py`, `tests/test_remote_exchange_routes.py` | the contract and route halves, including the two tests this leg added: the hop keeps the connection that granted the windows, and an un-offered currency is refused at its own window |
| `apps/web/e2e/remote-exchange-v26.mjs` | the browser witness: one real Chrome session against the local preview, asserting the DOM and the wire together, with a capture canary, frame-distinctness and lease consequences |

## Defects the real browser and the citation pass found

1. **The walk could not reach Finish on the connected check-in road.** `WizardSteps.next()` and
   `prev()` rebuilt the register without `connected_to_eppm`, so the short (7-window) register came
   back, `WizardSteps.__post_init__` clamped the index onto its last name, and Advance answered 200
   while standing still. The hop now carries the flag; `test_next_and_prev_keep_the_windows_the_connection_granted`
   pins it, and the witness's S4 hop table shows the walk arriving at `finish` with `next=off`.
2. **An un-offered currency was accepted.** The rule keyed only on `past("currency-type")`, so
   `EUR` sailed through while the operator was still on the window that offered `USD`. Two predicates
   now exist: `past()` for an answer that is owed, `reached()` for an answer that is possible, and
   `CURRENCY_TYPE_NOT_OFFERED` fires at the window while `CURRENCY_TYPE_REQUIRED` fires after it.
3. **The client smoothed over absent contract fields.** `nullableText` returned `null` for a missing
   key, which is indistinguishable from the server legitimately answering "nothing selected". Absence
   and non-string types are now a contract defect (parse to `null` document, dialog refuses to open);
   only an explicit `null` means "no answer yet". Five drift cases in
   `remote-exchange-api.test.ts` cover it.
4. **Two page attributions were not Help's.** The third citation pass over the corpus found
   `p.3: double click the Import Action field…` (Help's sentence, wrong casing, not in quotes) and
   `p.2: this wizard checks out to the destination its own title names.` (this unit's prose wearing a
   page number). Both reason strings now quote the printed page verbatim, the test's invented-wording
   list carries the old strings as negatives, and the derived `matchAll` guard means the next citation
   is checked against its page automatically rather than being added to a hand-typed list. The
   local-database docstring's `_Local` sentence is re-cited the way the corpus writes it, with the
   elision marked.
5. **The consequence line had been paraphrased into something Help never says.** S5's check-out
   answer is now asserted against `/will not be able to modify them/`, which is p.1's clause, and S7's
   check-in answer against its own release line.
6. **The last window reported itself idle while it still owed its summary.** Witness run 11 reached
   Finish with the currency chosen and read a panel that printed nothing but chrome: 6 scenarios
   passed, 3 failed (`run11-witness.log`, `run11-failed-report.json` in this folder), and S8 and S9
   failed behind it because S7 threw before its Finish click, so the lease was never released. The
   cause was not the strings that commit `5621d3ea6` had just edited: `adopt()` cleared `aria-busy`
   before the `POST /preview` that draws the Finish summary was even sent, and every helper in the walk
   waits on that flag, so it sampled a half-window. The flag now covers the preview on all four paths
   that reach the last window, and `loadPreview()` is what releases it. The probe was weaker than its
   message too: `result.body` was the whole section's text, whose stepper spells every window title, so
   the words "prints no currency line" were being satisfied by the label *Currency Type*. The panel's
   content now has its own `[data-rx-body]` region, the walk reads that region, and the sentence it
   looks for is one only the summary prints. Two unit rules hold the fix where a browser run cannot:
   the Finish summary echoes the chosen code inside its own region, and the last window is never idle
   while the summary is on the wire (`the Finish window is never idle while it still owes its own
   summary`, with the preview held open by the test's own transport).

## What the witnessed run measured

The record below is run 14 of the browser walk, on the merge commit that brings `origin/main@96e8eeba2`
into this branch: 9 of 9 scenarios passed, 0 failed, `testedCodeSha` = `gitHead` = `1f5ce666c0990dd46b21e6e3370903c0823b8823`,
120 exchange call records (60 requests, 60 responses),
18 screenshots of which 16 were distinct, 4,204,711 bytes of frame
against a served bundle of 5,201,355 B (md5 `cc9d4a0e0dd50a19e2d450bada7b9186`, hashed from the bytes the
page actually loaded, and equal to the disk bundle the `npm run build` before it produced), with zero
uncaught exceptions, zero console errors and zero API failures. The full field-by-field table, including
the currency branch and every lease consequence, is in the section below and in
`remote-exchange-v26.json`; the driver exits are in the `*-run14.log` files kept beside it.

## Numbers, read out of the files that carry them

Every figure below is printed by `tools-…` scripts from a committed artifact, not retyped from a
console: the witness table comes from `remote-exchange-v26.json`, the driver exits from the run logs
kept in this folder, and the citation lines from `citation-audit.txt` / `summary-quotes-check.txt`.

| witness field | value |
|---|---|
| contract | `cubi-remote-exchange-v26.v1` (server register `p6-remote-exchange.v1`) |
| surface | `http://127.0.0.1:4377`, project `preview-rps-01` — the local full-stack preview on its own SQLite file |
| `testedCodeSha` / `gitHead` | `1f5ce666c0990dd46b21e6e3370903c0823b8823` / `1f5ce666c0990dd46b21e6e3370903c0823b8823` — equal, so the run is stamped on a real commit |
| captured → finished | 2026-12-11T04:09:39.974Z → 2026-12-11T04:12:02.930Z (143.0 s) |
| served bundle | `/dist/main.bundle.js` 5,201,355 bytes, md5 `cc9d4a0e0dd50a19e2d450bada7b9186` (hashed from the bytes the page loaded) |
| scenarios | 9 passed, 0 failed of 9 |
| exchange traffic | 120 records = 60 requests + 60 responses; 200×49 + 201×5 + 204×1 + 400×2 + 403×3 |
| per endpoint | /catalogue 6, /sessions 6, /sessions/93b3ebc248924abab7f381cb321c6ff3 1, /sessions/<id>/advance 33, /sessions/<id>/preview 5, /sessions/<id>/apply 3, /sessions/09f47dde9a044f5d933485f809e1f946 1, /sessions/a72c1d2ec43749f583defa00c836c68e 5 |
| frames | 18 written, 16 distinct; canary f520e587… → 9dbad0ab… |
| frame bytes | 4,204,711 |
| clean-sheet counters | exceptions [], consoleErrors [], apiFailures [], failures [] |
| deliberate refusals | 403 /apply; 400 /advance; 400 /advance; 403 /p6/remote-exchange/sessions; 403 /api/projects/preview-rps-01/p6/remote-exchange/sessions; 403 /api/projects/preview-rps-01/p6/remote-exchange/sessions |
| currency leg | branch `offered`, offered ["USD"], chosen `USD`, re-read over `GET /sessions/<id>` at 200 as `USD` |
| register the walk saw | ["open-projects","file-check-in","source-file","import-action","baselines-to-import","update-project-options*","currency-type","finish"] |
| lease | start {"checkout_state":"checked_in","checked_out_by":""}; planner Finish `REMOTE_EXCHANGE_INTERCHANGE_DENIED`; after Check Out {"checkout_state":"checked_out","checked_out_by":"preview-admin","checked_out_at":"2026-12-11T04:10:33.535462+00:00"}; other member's write 409 `PROJECT_CHECKED_OUT_BY_OTHER`; after Check In {"checkout_state":"checked_in","checked_out_by":""}; same write 201; viewer open 403 `REMOTE_EXCHANGE_WRITE_NOT_AUTHORIZED` (draft false), viewer apply 403 `REMOTE_EXCHANGE_WRITE_NOT_AUTHORIZED` |

## Gates

| gate | measured | log in this folder |
|---|---|---|
| `npm run build` (before the witness, because `/app` serves the bundle) | exit 0, `apps/web/dist/web/src/main.bundle.js` 5,201,355 bytes | `build-run14.log` |
| `npm run typecheck` | exit 0 | `typecheck-run14.log` |
| `npm test` for `apps/web` (tsc + `tsx --test src/*.test.ts` + the preview-server node tests) | 2107 + 16 = 2123 pass / 0 + 0 = 0 fail across 2 runners (NPM_EXIT=0) | `npm-test-run14.log` |
| this unit's client suites | ℹ tests 42  ℹ pass 42  ℹ fail 0 | `client-unit-run14.log` |
| targeted python on the witnessed head | 238 passed in 24.14s (PYTEST_EXIT=0) | `targeted-py-run14.log` |
| whole backend suite | 8133 passed, 394 skipped, 33 warnings, 17 subtests passed in 4580.64s (1:16:20); the transcript carries no FAILED or ERROR line (grep count 0) and the wrapper did not stamp an exit code. | `pytest-full-run10.log` |
| citation gate in shipped code | 16/16 derived citations name a page that carries the span; 12/12 whole sentences confirmed on the page the code cites. | `citation-audit.txt` |
| every clause quoted in this document | 31/31 summary quotations sit on the page whose own footer names them. | `summary-quotes-check.txt` |
| parity artifacts (the shell's line positions moved twice) | 125 commands over 23 families in cubi-command-register.tsv, 139 Help toolbar rows against 139 verdict rows in help-toolbar-parity.tsv, 26 shortcut rows in cubi-shortcut-catalogue.tsv | `parity-run14.log`, each re-checked with `--check` on the witnessed head |

## What the witnessed head contains, and why the backend number is still its own

The browser walk and every client gate above ran on `1f5ce666c0990dd46b21e6e3370903c0823b8823`, which is the merge of
`origin/main@96e8eeba2` into this branch. The code chain from the last full-suite tree to that head
is: `5621d3ea6` repaired two citation strings and their guard, `41f0b48dc` moved the Finish window's
`aria-busy` flag across its own preview read and gave the panel a marked body region, `0afd7141c`
merged a docs-only main (`9833bda71`, `PRODUCTION_VERCEL.md`), `94b12aa34` made a passing witness
release its browser, and `1f5ce666c` merged main's CB-27 publish-layout witness. The whole Python
suite was collected on `7b867c971`, and `git diff --stat 7b867c971..1f5ce666c -- src tests` is one
line in `tests/test_p6_remote_exchange.py` — main's incoming commits touch no file under `src/` or
`tests/` at all. So the backend figure is the same server code this head runs, and because that one
line sits in a file the witness depends on, the four exchange and lifecycle suites are re-run on the
head itself (238 passed in 24.14s (PYTEST_EXIT=0)) rather than the claim being carried over.

The merge does move the bundle: `96e8eeba2` adds 229 lines to `apps/web/src/main.ts` and rewrites the
desktop shell, so the generated keyboard catalogue conflicted and was regenerated on the merged tree
rather than hand-merged (26 `DESKTOP_SHORTCUTS` rows at their post-merge shell positions, `--check`
clean). That is why the witness was re-run here instead of the `94b12aa34` record being reused.

## Witness runs, kept rather than replaced

Run 11, on `5621d3ea6`, is the run that found the idle-window defect: 6 scenarios passed and 3 failed,
with S7 throwing before its Finish click and S8 and S9 failing behind it because the lease was never
released (`run11-witness.log` and `run11-failed-report.json` are in this folder next to the passing
record). Run 12 repeated the walk on the repaired tree and passed 9/9. Run 13, on `94b12aa34`, passed
9/9 with 120 exchange calls and is banked here as `run13-report.json`, `run13-witness.log`,
`build-run13.log`, `targeted-py-run13.log` and `client-unit-run13.log`. Run 14 is the record whose
numbers this table prints: the same walk on the merged head, after that head's own bundle rebuild.

## Production blocker, held with a read-only witness

`production-readonly-probe.txt` in this folder is six unauthenticated `GET`s against the deployed
`main` (`https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`), taken
2026-12-11T02:25:03Z: `/api/health/live` 200, both
`/api/projects/cubi-hq/p6/remote-exchange/{catalogue,sessions}` 401 `SESSION_REQUIRED`, and the two
controls (`p6/not-a-real-family`, a nonexistent project) answering the identical 401, while
`/app?project=cubi-hq&view=live` 302s to login. Because auth runs before routing, the probe proves
the blocker is a missing account and says nothing about whether this family is mounted in that build.
No write, no created project, no changed production setting.

## Not claimed

- The row stays `WIRED_WRITE`, not `VERIFIED`: the deployed witness needs the owner's production test
  account, and nothing here substitutes for it.
- Production was never written. Every write in this bundle lands on the local preview's own SQLite
  file or on uniquely-named preview tenants (`preview-rps-01`, `preview-admin`, `preview-nse-02`).
- The XML document is proven against this contract's own bytes — export, re-import, refusal of a
  document with no payload — not against a Primavera-authored file from outside CUBI, and the
  check-in leg has only been driven with the document the check-out leg produced.
- The local-database roads are registered and walked in the catalogue (7 and 8 windows), but the
  witness exercised the XML roads; a real SQLite/P6 Pro local database handshake is not claimed.
- The lease is taken through the lifecycle authority that already required `PROJECT_ADMIN`
  (`project_lifecycle.py:1389-1394`); this unit inherited that rule rather than inventing one, and the
  witness records the planner being refused with `REMOTE_EXCHANGE_INTERCHANGE_DENIED` before the
  administrator's Finish succeeds.
