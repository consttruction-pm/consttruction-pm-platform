# CUBI V26 - G57530-01 Administration Guide closure and Chapter 12 re-audit

Date: 2026-12-04
Status: **CLOSED** - the source is obtained, verified, archived and indexed; the 24
blocked Chapter 12 rows are re-audited against it.
Supersedes the `OPEN` status of
[`CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md`](CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md),
whose absence record is kept as history.
Related: [`v26-source-register.md`](../workspace/reference/v26-source-register.md) §1.1/§1.2,
[`CUBI_V26_ENVIRONMENT_HELP_PARITY_MATRIX_2026-12-04.md`](CUBI_V26_ENVIRONMENT_HELP_PARITY_MATRIX_2026-12-04.md) §5.1/§5.2/§5.12,
[`CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md`](CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md)

## 1. What changed, and what did not

The Chapter 12 (Administration) rows in the Help audit were written while the
Administration Guide was absent from the durable reference set, so their evidence
ended with "the missing G57530-01 guide owns these semantics". That sentence was a
source gap, not a verdict.

Changed: the guide is committed under `docs/reference/help/administration-v26/`, the
indexer and reproduction test know about it, and the 24 PARTIAL/GAP rows now cite the
guide's own section and printed page plus the CUBI surface and the test (or the
explicit absence of one) that decides them.

Not changed: **no verdict moved**. The set is still 1 MATCH, 9 PARTIAL, 15 GAP. A row
was not promoted because the PDF arrived; promotion needs implementation and test
evidence, and none of these rows has it. The MATCH row
(`Create a financial period (P6 Professional Only)`) keeps its verdict *and* its
evidence text untouched.

## 2. Verified document identity

| Field | Value | How it was checked |
| --- | --- | --- |
| Official source | [P6 Professional Administration Guide - PDF](https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-admin/p6-professional-administration-guide.pdf) | fetched from the Oracle URL, HTTP 200 |
| HTML companion | [pro-admin/index.html](https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-admin/index.html) | same release path, used only to confirm the guide's chapter order |
| Document ID | G57530-01 | cover text of the downloaded PDF |
| Date | October 2026 (cover) / "October 9, 2026" (page footers) | read from the committed text layer |
| PDF pages | 84 | form-feed count of `pages.txt`, matches the 84-page length in the source register |
| Bookmarks | 132, all with a resolvable page (132 / 132) | `outline.json`, `python tools/help_pdf_lookup.py docs` |
| Downloaded bytes | 533,607 | file size of the committed PDF |
| PDF SHA-256 | `2d89d2f798ee1b338c2b40407e05de8071d3b464be502ebf80d66754465bac26` | `sha256sum` |
| `pages.txt` SHA-256 | `fddfd67b2b39a3db64ebd9d104f2f4d521c89285f0842e96ee26ea16235c2414` | recorded in `tests/test_v26_reference_reproduction.py`; equals the committed blob |
| `outline.json` SHA-256 | `eaf360c5e2c888b8e0463d1850030bca6617329859f20a96e5830dea4033965b` | committed blob (LF), the same normalization the other five outlines carry |
| Extractor | xpdf `pdftotext` 4.06, `-layout`, `-enc Latin1`, CRLF folded to LF | the reference toolchain recorded in `docs/reference/help/README.md` |

A citation like "G57530-01 p.39" now resolves to the same page in every session
because the PDF, its text layer and its outline are committed together.

## 3. Archive path and registration points

| Path | Content |
| --- | --- |
| `docs/reference/help/administration-v26/p6-professional-administration-guide.pdf` | the official PDF, committed verbatim (same restricted audit tree as the other five v26 documents) |
| `docs/reference/help/administration-v26/pages.txt` | text layer, `\f` between pages |
| `docs/reference/help/administration-v26/outline.json` | the PDF's own bookmark tree (`pages: 84`, 132 entries) |
| `tools/index_v26_references.py` | `administration-v26` added to `DOCUMENTS` (`text_encoding: latin1`) |
| `tests/test_v26_reference_reproduction.py` | recorded `pages.txt` hash added; docstring now six documents / five companion guides |
| `docs/reference/help/README.md` | row added; "set complete" statement replaced the absence note (six documents, 1,305 PDF pages) |
| `docs/workspace/reference/v26-source-register.md` | §1.1 durable-copy row, §1.2 rewritten as a closed gap |
| `docs/qa/CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md` | status header closed + §8 closure record |

Size policy: the committed PDF is 533,607 bytes against the already-committed 3.1 MB
Help PDF in the same tree, so this adds no new class of file to the repository.

## 4. Re-audit method

1. Read the Chapter 12 rows of `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv`
   (25 rows: 1 MATCH, 9 PARTIAL, 15 GAP) - the same rows §5.12 of the parity matrix counts.
2. For each row, open the governing G57530-01 section in the committed text layer and
   record its section title and printed page.
3. Re-check the CUBI side: Administration window tabs
   (`apps/web/src/workspace-administration.ts:848-856`), the Admin menu rows and their
   `disabledReason` (`apps/web/src/workspace-desktop-shell.ts:1062-1082`, `:400-403`),
   the preferences record (`src/construction_pm/administration_persistence.py:19-25`),
   the financial-period routes (`src/construction_pm/http/project_lifecycle_routes.py:1391-1465`).
4. Re-check the test side: `tests/test_administration_api.py`,
   `tests/test_p6_financial_period_api.py`, `tests/test_global_administration_http.py`,
   `apps/web/src/workspace-administration.test.ts`, the calendar-hours tests.
5. Keep the verdict. Where the guide confirms a requirement CUBI already implements,
   the row stays PARTIAL with the missing part named; where the guide confirms nothing
   exists, the row stays GAP.

The full strings live in the ledger (`help-topic-verdicts.tsv` column `evidence`) and
flow into `help-coverage-matrix.tsv` and
[`CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md`](CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md)
through the generator, so the table below is a reading view, not a second source of truth.

**Line-number caveat.** Source line numbers are measured at this branch's base,
`c8e0ef1a3`. `main` has since merged #2265-#2267, which grow
`apps/web/src/workspace-desktop-shell.ts`: `id: "administration"` moves from 1064 to 1129
and `id: "help"` from 1086 to 1151, and `REASONS` from 361 to 385. So the shell citations
below shift by roughly +65 lines once this branch is rebased onto current main, while the
symbol anchors stay exact. The re-anchoring is mechanical and was deliberately not done
here, because the diff must stay confined to Chapter 12; it belongs to whichever pass
re-cites the shell after the merge.

## 5. The 24 re-audited rows

Verdict column: "before → after". Every arrow is the same value.

| # | Chapter 12 row (Help p.) | G57530-01 section (printed p.) | CUBI UI location | Expected behavior per the guide | Actual implementation | Test evidence | Verdict |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | Configuring Consent Notices (456) | §2 Configuring Consent Notices (9-10) | none - Admin Preferences has no consent tab (`workspace-administration.ts:848-856`) | choose consent type, author the message, enable the notice | no consent store or setting | none | GAP → GAP |
| 2 | Auditing Consent Notices (457) | §2 Auditing Consent Notices (10) | none | email rejecters, print the acceptance list, Forget All User Acceptance | nothing to audit | none | GAP → GAP |
| 3 | Define invalid file types for upload (457) | §4 Options tab (36) | none in the Administration window | comma-separated invalid file types, defaults `.exe .com .bat .cmd .vbs .js .msi` | uploads validate their own content; no stored list | none | GAP → GAP |
| 4 | Define Clickable Websites (458) | §4 Exception Site List (36-37) | none | add a site, tick to enable, scheme prefixes, `%20`, wildcard precedence | no site list, no URL launch rule | none | GAP → GAP |
| 5 | Change the global code separator (459) | §4 General tab (37-38) | none | global code separator for cost-account/activity code hierarchy and WBS | no separator key in the preference record | none | GAP → GAP |
| 6 | Set the week start day (459) | §4 General tab (38) | none in Administration; a timesheet placeholder only (`apps/web/src/enterprise/pages/registers.ts:147`) | starting day of week applying to global, project and resource calendars | not stored, not applied | none | GAP → GAP |
| 7 | Set a default activity duration (459) | §4 General tab (38) | Project Defaults | a default duration applied to activities added after the change | defaults store activity type, percent-complete type and duration type only (`src/construction_pm/application/project_lifecycle.py:86,121-142`) | none | GAP → GAP |
| 8 | Define maximum ID lengths (460) | §4 ID Lengths tab (39) | none | 1-40 characters per code, effective on add/edit | fixed per-record limits, no administrative maximum | none | GAP → GAP |
| 9 | Set default workhours (460) | §4 Time Periods tab (39) | Calendars | global hours-per-time-period factors, or "Use assigned calendar to specify the number of work hours" | hours exist per calendar (`tests/test_calendar_duration_validation.py`); no global factors, no toggle | `tests/integration/test_calendar_work_hours_postgres_live.py` | PARTIAL → PARTIAL |
| 10 | Set abbreviations for displaying time (461) | §4 Time Periods tab (39-40) | none | per-period time-period abbreviations | abbreviations are fixed in the duration-format layer (`apps/web/src/workspace-presentation.ts:192-203`) | none | GAP → GAP |
| 11 | Set the Online Help location (462) | §4 Options tab (41) | Help menu (`workspace-desktop-shell.ts:1085-1097`) | configurable Online Help URL, clear-to-disable, always-launch-for-F1 | no help-URL preference, no online target; local docs only | none | GAP → GAP |
| 12 | Setting the Industry Type (463) | §3 Setting the Industry Type (27-28) | none | industry type switching terminology, default calculation settings, startup window; EPPM path via Application Settings | no industry setting or terminology profile | none | GAP → GAP |
| 13 | Defining Administrative Categories (465) | §5 (43-51) | Administration → Dictionaries (`workspace-administration.ts:19-25`) | eight category tabs: baseline types, expense categories, WBS category, document categories, document status, risk categories, notebook topics, units of measure | five dictionaries with real CRUD; the other tabs absent | `tests/test_administration_api.py::test_dictionary_crud_idempotency_and_history` | PARTIAL → PARTIAL |
| 14 | Administrative categories (465) | §5 Administrative categories (43, ordering 44-50) | Administration → Dictionaries | dialog with tabs, Shift Up/Down ordering, rename propagates to assignments | CRUD with a numeric sequence; no hierarchy, no reorder, no rename rule | `apps/web/src/workspace-administration.test.ts` ("dictionary writes create with an idempotency key and patch with an expected revision") | PARTIAL → PARTIAL |
| 15 | Units of Measure (472) | §5 Units of Measure (50-51) | Administration → Preferences | unit abbreviation + unit name table for material resources | one global unit string, max 20 chars (`administration_persistence.py:21,73,87`) | `tests/test_administration_api.py::test_preferences_are_admin_only_and_revision_guarded` | PARTIAL → PARTIAL |
| 16 | Delete Units of Measure (473) | §5 Delete Units of Measure (51) | none | delete a unit, in-use prompt keeps the resource | no unit records, so no delete route | none | GAP → GAP |
| 17 | Defining Currencies (473) | §6 Currencies (52) | Admin → Currencies is disabled (`workspace-desktop-shell.ts:1078`) | base currency stores, view currency displays, base rate 1.0, two-way conversion, Admin Superuser only | one ISO-3 currency preference; no currency dictionary or rates | same preferences test | PARTIAL → PARTIAL |
| 18 | Add a view currency (473) | §6 Add a view currency (52-53) | disabled menu row | General tab (ID, name, symbol, exchange rate) and Appearance tab (separators, decimals, sign format) | no currency list; a second currency cannot exist | none | GAP → GAP |
| 19 | Define a base currency (474) | §6 Define a base currency (53) | Administration → Preferences | read-only Base flag, reconfigure by overwriting ID/name/symbol, previous base re-added to stay viewable | stored single currency validated on write; no records or appearance rules | same preferences test | PARTIAL → PARTIAL |
| 20 | Managing Financial Periods (474) | §7 (54-57) | Administration → Financial Periods (`workspace-administration.ts:583-631`) | period calendars with a default and per-project assignment; single or batch create; no overlap; dates immutable; midnight-23:59; past-period actuals; Add/Edit/Delete Financial Period Calendars privilege | project-scoped register with list/read/create; no calendar entity, default, batch, delete or actuals linkage | `tests/test_p6_financial_period_api.py::test_versioned_typed_create_get_and_list_boundary` | PARTIAL → PARTIAL |
| 21 | Create a batch of financial periods (477) | §7 batch (56) | Administration → Financial Periods | Batch Start/End Date, Every n Weeks/Months/Year, Period Ends On, Batch Create, minimum one week | one period per POST (`project_lifecycle_routes.py:1436-1465`) | none | GAP → GAP |
| 22 | Delete a financial period (478) | §7 Delete a financial period (57) | Administration → Financial Periods | delete refused when the period holds past-period actuals; all-or-none for a multi-select | GET list, GET one, POST only; no DELETE route or control | none | GAP → GAP |
| 23 | Module access (480) | §8 Module access (60, users 58-59) | Global Administration + Administration → Permission Matrix | per-user module checkboxes; the P6 Professional flag gates login; Admin Superuser is restricted | role/capability policy with a read-only matrix projection; no per-user module flags; no Visualizer module | `tests/test_administration_api.py::test_administration_defaults_matrix_and_viewer_read`; `tests/test_global_administration_http.py::test_live_admin_http_flow` | PARTIAL → PARTIAL |
| 24 | Global Privilege Definitions (482) | §8 Global Privilege Definitions (61-67), profiles (76-78) | Admin → Security profiles is disabled (`workspace-desktop-shell.ts:1074`) | named global and project privileges; create/assign/change/delete profiles; Admin Superuser and Project Superuser are not editable | read-only role/capability matrix as authority; no editable profile or privilege catalogue | `tests/test_global_administration_http.py::test_live_admin_http_flow` | PARTIAL → PARTIAL |

Row 22 in the ledger's own order is `Create a financial period` (Help p.476), which stays
**MATCH** and was not edited: the Administration Guide p.55 confirms the create flow that
`POST /p6/financial-periods` already implements
(`tests/test_p6_financial_period_api.py::test_versioned_typed_create_get_and_list_boundary`).

## 6. One factual correction outside Chapter 12

`2 Getting Started / Admin Menu (P6 Professional Only)` stays **PARTIAL**. Its evidence
ended with "the missing G57530-01 Administration Guide blocks the remaining
administrative semantics", which is no longer a true statement about the repository, so
that clause now points at the archived guide and at this record. The verdict, the
missing-part list and the rest of the sentence are unchanged; the cited line numbers were
corrected to the real ranges (`workspace-desktop-shell.ts:1062-1082`,
`workspace-administration.ts:848-856`). No Chapter 2 toolbar row was re-verdicted.

## 7. What is still open after this change

Blocked on the source: **nothing**. The only BLOCKED-by-missing-document condition in the
Help audit was G57530-01, and it is resolved.

Two rows in the generated matrix still carry a BLOCKED cell, and neither is a citation
problem: `12 Administration / Users (P6 Professional Only)` and
`/ Security profiles` inherit `keyboard:ENG-KEY-K106=BLOCKED` and
`ENG-KEY-K107=BLOCKED` from
[`CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv`](CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv),
whose recorded reasons are `BLOCKED_ENVIRONMENT_SPLIT` (user administration belongs to
Global Administration) and `BLOCKED_MISSING_SURFACE` (the profile/privilege dialog is
missing). The guide now defines what those surfaces must do; building them is the work.

The seven Chapter 2 toolbar rows named in §5.2 of the parity matrix
(`Currencies`, `Resource Codes`, `Project Codes`, `Security Profiles`, Admin Preferences
content) keep their verdicts and their own generator input
(`help-toolbar-parity.tsv`), which this change does not rewrite.

Blocked on implementation (the 24 rows above): consent notices, invalid file types, the
exception site list, the code separator, the week start day, the default activity
duration, ID-length maxima, time-period abbreviations, the Online Help location, the
industry type, unit-of-measure deletion, view currencies, financial-period batch and
delete, plus the partial halves of workhours, categories, units, currencies, period
management, module access and privileges.

Held as product decisions, deliberately not treated as documentation gaps (tracked in
[`CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md`](CUBI_V26_HELP_CAPABILITY_INVENTORY_2026-12-04.md)):
Global Change, Top-down Estimation, Wizard/Menu customization, the HTML notebook editor,
reflections, the external tool launcher, auto-reorganization, and the UDF / activity-code
scope. G57530-01 supplies semantics for some of these (e.g. the Online Help and menu
surfaces), but scope approval remains a product decision, not a citation problem.

## 8. Checks run

| Check | Result |
| --- | --- |
| `node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs --check` | PASS - coverage ledger matches its inputs: 974 Help topics |
| `node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check` | PASS - toolbar parity matches the register: 139 Help rows, 139 verdicts |
| Chapter 12 verdict histogram | 1 MATCH, 9 PARTIAL, 15 GAP - identical to the pre-change counts |
| Rows changed in `help-topic-verdicts.tsv` | 24 (all Chapter 12) + 1 factual clause in the Chapter 2 `Admin Menu` row; `git diff` shows no other chapter touched |
| `py -3 -m pytest tests/test_administration_api.py tests/test_p6_financial_period_api.py tests/test_global_administration_http.py -q` | 7 passed, 1 skipped |
| `npx tsx --test src/workspace-administration.test.ts` (apps/web) | 13 passed, 0 failed |
| `py -3 tests/test_v26_reference_reproduction.py` | administration-v26 reproduces byte-for-byte; two Windows-environment failures, described below |

### 8.1 The reproduction test on this machine

`test_v26_reference_reproduction.py` reports two failures here, neither introduced by
this change:

1. `test_recorded_hashes_match_the_committed_pages_txt` fails for `engineering-v26` only.
   This checkout has `core.autocrlf=true`, so the working-copy text layer is the committed
   blob with CRLF endings (2,947,363 bytes on disk against the 2,904,274-byte blob, the
   difference being its 43,089 line breaks). `git show HEAD:docs/reference/help/engineering-v26/pages.txt | sha256sum`
   returns `6977137f4b20a76d…`, exactly the recorded hash, so the committed content is
   correct and the mismatch is a checkout artifact. The same CRLF effect explains why the
   other working copies differ from their blobs while extracting fresh from the PDFs
   reproduces all five committed blobs byte-for-byte.
2. `test_pages_txt_is_reproduced_from_the_committed_pdf` fails at the first slug,
   `engineering-v26`: xpdf 4.06 on this machine produces `d2b6bfffa0928547…` where the
   committed file records `6977137f4b20a76d…`. The PDF itself is the registered file
   (`sha256sum` = `0746e8521d9f3bac…`, matching the source register), and the other five
   documents - including the newly added `administration-v26` - reproduce exactly. This is
   a pre-existing Help-only extractor discrepancy on this box, outside the 24 rows this
   change audits; it is recorded here rather than silently repaired, because re-extracting
   the Help would move the citation base of the whole audit.

The five comparison tests that do not depend on the working-copy bytes
(`test_every_document_is_covered`, both `ExtractionOptionTests`) pass.

Both failures are already diagnosed independently in open
[PR #2245](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2245)
("hash the citation base after CRLF folding"), which proposes hashing the
LF-normalised bytes and warning rather than failing unless
`CUBI_V26_REFERENCE_EXTRACTOR=1` names the producer build. This change does not
re-implement that fix; it only extends the recorded hash table to a sixth document,
whose git blob hash equals the recorded value, so #2245's guard covers
`administration-v26` as written. #2245 edits `tests/test_v26_reference_reproduction.py`
in the same region as the one-line hash entry here, so whichever PR lands second needs a
rebase.

## 9. Traceability

| Item | Value |
| --- | --- |
| Branch | `docs/g57530-01-administration-audit` |
| Baseline | `origin/main` at `c8e0ef1a3` |
| Worktree | `C:/Users/SAAM FF/Documents/GitHub/cubi-admin-g57530` |
| Commit | see §10 |
| PR | see §10 - opened, not merged |
| Untouched | PR #2254, Preview, production, database, auth, permissions, scheduler, real data |

## 10. Commits and PR

| Item | Value |
| --- | --- |
| Branch | `docs/g57530-01-administration-audit` (pushed to `origin`) |
| Base | `main` at `c8e0ef1a309daa52fae1916ed2eeb50c31af79f1` |
| Base is current? | No - `main` advanced to `bea119ccf` (#2265-#2267, web fixes) while this branch was open. `c8e0ef1a3` is an ancestor of that tip and GitHub reports #2268 `MERGEABLE`, so no rebase is required; none was performed to keep the diff reviewable. |
| Commit 1 | `be65569c280fe9f6b0e48e6b1669058247f0c815` - archive the guide, register it, re-audit the 24 rows |
| Commit 2 | `ebc7fa506206238bdb57a1d04062423c1082b4e9` - record the `outline.json` blob hash and the reproduction-test state |
| Commit 3 | `c8ef82468594fb71c875b2faa9260fe1f541b3fb` - record the closure commits and the PR number |
| Commit 4 | `dc432104a041eecc369cdbcdcbbe470f49385345` - disclose the shell line-anchor drift and the base/main state |
| Branch head at writing | `dc432104a`; any commit after it only amends this table, never the audit |
| Pull request | [#2268](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2268) - **open, not merged; awaiting approval** |
| Related | [#2245](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2245) owns the CRLF/extractor fix; same test file, so the second one to land rebases |
| Untouched | PR #2254, Preview, production, database, auth, permissions, scheduler, real data |
