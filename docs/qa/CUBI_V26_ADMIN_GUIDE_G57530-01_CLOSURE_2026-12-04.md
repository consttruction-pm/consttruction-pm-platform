# CUBI V26 - G57530-01 Administration Guide closure and Chapter 12 re-audit

Date: 2026-12-04 (correction pass 2026-12-05, WS-2)
Status: **CLOSED** - the source is obtained, verified, archived and indexed; 24 of the 25
Chapter 12 rows are re-audited against it. The 25th is the `Create a financial period` MATCH
row, which the re-audit left untouched; §5 states the numbering.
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

Not changed **in the 2026-12-04 pass**: **no verdict moved**. The set was 1 MATCH, 9 PARTIAL,
15 GAP. A row was not promoted because the PDF arrived; promotion needs implementation and test
evidence. The MATCH row (`Create a financial period (P6 Professional Only)`) kept its verdict
*and* its evidence text untouched.

Corrected **2026-12-05 (WS-2)**: six merged PRs landed after this record was written, and three
Chapter 12 rows now have the implementation and test evidence they were missing. The ledger moved
to **4 MATCH, 7 PARTIAL, 14 GAP** - measured with
`awk -F'\t' 'NR>1 && $1 ~ /12/ {c[$5]++} END{for (k in c) print k, c[k]}' help-topic-verdicts.tsv`
at `origin/main = 462856311`. The moves are the currency family only
(`Defining Currencies` PARTIAL → MATCH, `Add a view currency` GAP → MATCH,
`Define a base currency` PARTIAL → MATCH, all from PR #2280); `Module access` and
`Global Privilege Definitions` keep PARTIAL with rewritten evidence, because the shipped half is
now named and the missing half is still real (§5, §11). No row moved on the strength of a document
or a menu row: each cites the merged PR and the test that decides it.

Corrected again the same day (second §5 read): the two category rows and the units rows still
carried "no hierarchy, no Shift Up/Down ordering, no rename propagation" and "no unit records, so no
delete route" - claims that `tests/test_admin_categories_v26.py` contradicts in main, since 03b3488cd
(PR #2276) put all eight of its scenarios there. Reading that file moved three rows: `Administrative
categories` PARTIAL → MATCH, `Units of Measure` PARTIAL → MATCH, `Delete Units of Measure` GAP → MATCH,
and the ledger now reads **7 MATCH, 5 PARTIAL, 13 GAP** over the same 25 rows at
`origin/main = 462856311`. `Defining Administrative Categories` stays PARTIAL, and now for one reason
only: the p.61 privilege gate is implemented and tested on `feat/eng-admin-module-access-enterprise`
at `27eaedfc6`, which is not merged (§7, §11). The stale wording was wrong in the pessimistic
direction, so no verdict here rests on it.

Corrected a third time the same day, in the opposite direction: §4 of the guide lists fifteen
topics in its own contents page and the ledger carried ten of them, so five procedures had never
been audited. Each was measured against `origin/main` and added (§5 rows 26-30, §8.3): four are
GAP and one is PARTIAL. The histogram is therefore **7 MATCH, 6 PARTIAL, 17 GAP over 30 rows** at
the same `origin/main = 462856311`. No existing verdict moved and no existing row was renumbered;
the correction adds coverage, it does not buy it - the five rows name the code that would have to
change, and none of them is closer to MATCH than the day before.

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

**Line-number caveat.** Source line numbers were written at this branch's base, `c8e0ef1a3`,
where `id: "administration"` sat at 1064, `id: "help"` at 1086 and `REASONS` at 361. The
citations below are **re-anchored to `origin/main = 462856311`** (the WS-2 correction pass,
2026-12-05), where the merged #2265-#2267, #2277, #2279, #2280, #2281, #2283 and #2284 grow
`apps/web/src/workspace-desktop-shell.ts`: `id: "administration"` is now **1145**, `id: "help"`
**1167** and `REASONS` **395** - a shift of roughly +81 lines from the original measurement, not
the +65 first estimated. Inside the Admin menu the rows are `admin.users` **1154**,
`admin.security` **1155** and `admin.currencies` **1159**, and none of them carries a
`disabledReason` any more, which is why §5 and §7 no longer describe them as disabled.
Python-side anchors re-measured at the same SHA: `create_financial_period` and its siblings in
`src/construction_pm/http/project_lifecycle_routes.py` span **1527-1595**; the security-profiles
and users routes of the same file start at ~5422 and ~5509. Frontend panel anchors in
`apps/web/src/workspace-administration.ts`: `ADMIN_DICTIONARY_CODES` **20-31**, `AdminTab`
**35-45**, `renderDictionaries` **2980**, `renderCurrencies` **3039**, `renderSecurity` **3124**,
`renderUsers` **3264**, `renderPeriods` **3398**. Symbol anchors stay exact regardless.

## 5. The 30 Chapter 12 rows

Verdict column: "before → after". In the 2026-12-04 pass every arrow was the same value; the
2026-12-05 WS-2 pass moved three (`#` 17, 18, 19 below - the currency family, PR #2280) and left
the other twenty-two verdicts where they were while replacing stale evidence text on nine of
them. The ledger holds 30 Chapter 12 rows since the §4 row-set correction of 2026-12-05 (25 before it); the 2026-12-04 table listed 24 because it excluded
`Create a financial period`, the row that already matched - the footnote below states its number.

| # | Chapter 12 row (Help p.) | G57530-01 section (printed p.) | CUBI UI location | Expected behavior per the guide | Actual implementation | Test evidence | Verdict |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | Configuring Consent Notices (456) | §2 Configuring Consent Notices (9-10) | none - Admin Preferences has no consent tab (`workspace-administration.ts:848-856`) | choose consent type, author the message, enable the notice | no consent store or setting | none | GAP → GAP |
| 2 | Auditing Consent Notices (457) | §2 Auditing Consent Notices (10) | none | email rejecters, print the acceptance list, Forget All User Acceptance | nothing to audit | none | GAP → GAP |
| 3 | Define invalid file types for upload (457) | §4 Options tab (36) | none in the Administration window | comma-separated invalid file types, defaults `.exe .com .bat .cmd .vbs .js .msi` | uploads validate their own content; no stored list | none | GAP → GAP |
| 4 | Define Clickable Websites (458) | §4 Exception Site List (36-37) | none | add a site, tick to enable, scheme prefixes, `%20`, wildcard precedence | no site list, no URL launch rule | none | GAP → GAP |
| 5 | Change the global code separator (459) | §4 General tab (37-38) | none | global code separator for cost-account/activity code hierarchy and WBS | no separator key in the preference record | none | GAP → GAP |
| 6 | Set the week start day (459) | §4 General tab (38) | none in Administration; a timesheet placeholder only (`apps/web/src/enterprise/pages/registers.ts:147`) | starting day of week applying to global, project and resource calendars | not stored, not applied | none | GAP → GAP |
| 7 | Set a default activity duration (459) | §4 General tab (38) | Project Defaults | a default duration applied to activities added after the change | defaults store activity type, percent-complete type and duration type only (`src/construction_pm/application/project_lifecycle.py:86,121-142`) | none | GAP → GAP |
| 8 | Define maximum ID lengths (460) | §4 ID Lengths tab (39) | none in the window - the tab is API-only over `PUT /administration/preferences`; a dialog tab needs `workspace-administration.ts`, which is protected | 1-40 characters per code, effective on add/edit | on `origin/main`: fixed per-record limits, no administrative maximum. On `feat/eng-admin-module-access-enterprise` @ 9dc5fed84 (unmerged): the tab is stored on the preferences row and its maximum bounds the next add/edit of WBS, activity, resource, role and cost-account codes; the Project ID maximum is stored and range-checked but not enforceable while preferences are project-keyed | `tests/test_p6_id_lengths_v26.py` (8 scenarios, 4 falsifications) | GAP → GAP (branch only, no UI, nothing moved before merge) |
| 9 | Set default workhours (460) | §4 Time Periods tab (39) | none in the window - API-only over `PUT /administration/preferences`, like ID Lengths and Data Limits; a dialog tab needs the protected `workspace-administration.ts` | global hours-per-time-period factors, or "Use assigned calendar to specify the number of work hours" | on `origin/main`: hours exist per calendar (`tests/test_calendar_duration_validation.py`), no global factors and no toggle. On `feat/eng-admin-module-access-enterprise` @ 030a443d5 (unmerged): `p6_time_periods.py` stores the four factors with their own p.607 ranges and the checkbox on the preferences row, and `resolve_hours_per_day` is the one decision the schedule composer and the resource-leveling replay both consult - marked reads the assigned calendar, cleared reads the tab | `tests/test_p6_time_periods_v26.py` (10 scenarios, 3 falsifications) | PARTIAL → PARTIAL (branch only, no UI, nothing moved before merge) |
| 10 | Set abbreviations for displaying time (461) | §4 Time Periods tab (39-40) | none in the window; stored and validated beside the factors on the same row | per-period time-period abbreviations | on `origin/main`: abbreviations are fixed in the duration format layer (`workspace-formats.ts:182,193`, fed from `workspace-view.ts:5492-5522`). On 030a443d5 (unmerged): five abbreviation fields, stripped text refused past 12 characters or with a control character, rendered by `TimePeriods.format_duration`; the web layer still supplies its own labels, so the administrative value reaches the backend renderer only | `tests/test_p6_time_periods_v26.py::test_stored_abbreviations_are_what_a_time_period_displays` and the abbreviation refusals in `::test_the_tab_refuses_what_the_dialog_does_not_offer` | GAP → GAP (branch only) |
| 11 | Set the Online Help location (462) | §4 Options tab (41) | Help menu (`workspace-desktop-shell.ts:1167-1183`) | configurable Online Help URL, clear-to-disable, always-launch-for-F1 | no help-URL preference in `AdminPreferences` (`workspace-administration.ts:49-66`); the online half has a target now (`:1181 help.context`) but not an administrator setting | none | GAP → GAP |
| 12 | Setting the Industry Type (463) | §3 Setting the Industry Type (27-28) | none | industry type switching terminology, default calculation settings, startup window; EPPM path via Application Settings | no industry setting or terminology profile (`workspace-administration.ts:35-45`, `administration_persistence.py:288`) | none | GAP → GAP |
| 13 | Defining Administrative Categories (465) | §5 (43-51) | Administration → Dictionaries (`administration_persistence.py:48` DICTIONARY_CODES, `:128` Units of Measure tab) | eight category tabs: baseline types, expense categories, WBS category, document categories, document status, risk categories, notebook topics, units of measure | all eight tabs exist as dictionary codes (plus cost and issue) with real CRUD; `global.add_edit_delete_categories` (`security_privileges.py:151`) is enforced by `DICTIONARY_WRITE_PRIVILEGE`/`_require_category_write` (`administration_api.py:58,548`, call sites `:213,236,264,341`) on 27eaedfc6, not in main | `tests/test_admin_categories_v26.py::test_admin_categories_dialog_lists_the_help_tabs`; `::test_category_writes_follow_the_categories_privilege` (branch) | PARTIAL → PARTIAL (gate pending merge; the missing-hierarchy claim is withdrawn) |
| 14 | Administrative categories (465) | §5 Administrative categories (43, ordering 44-50) | Administration → Dictionaries | dialog with tabs, Shift Up/Down ordering, rename propagates to assignments | tabs listed, Shift Up/Down reorders a sibling group and survives reload, risk nesting through Shift Left/Right, children removed on delete; a rename reads back everywhere because assignments store the entry id (`administration_persistence.py:432`, `:720`) | `tests/test_admin_categories_v26.py::test_shift_up_down_reorders_a_tab_and_survives_reload`, `::test_risk_categories_nest_and_shift_right_left`, `::test_deleting_a_risk_category_removes_its_children`; `apps/web/src/workspace-administration.test.ts:1383` | PARTIAL → **MATCH** |
| 15 | Units of Measure (472) | §5 Units of Measure (50-51) | Administration → Categories (own dictionary table) | unit abbreviation + unit name table for material resources | `unit_of_measure` is a dictionary code with its own tab, entry_id = abbreviation and label = name, referenced by `p6_resource_master.unit_of_measure` (`administration_persistence.py:650-651`); the preferences string (`:293,325`) is the separate default unit | `tests/test_admin_categories_v26.py::test_unit_of_measure_is_a_table_and_prompts_while_in_use` | PARTIAL → **MATCH** |
| 16 | Delete Units of Measure (473) | §5 Delete Units of Measure (51) | Administration → Categories → Units of Measure | delete a unit, in-use prompt keeps the resource | 409 `ADMIN_DICTIONARY_IN_USE`, then confirmed delete returns `references={'KG':1}` and `detached_assignments={'resources':1}`, resource ids unchanged, unit 404 | `tests/test_admin_categories_v26.py::test_unit_of_measure_is_a_table_and_prompts_while_in_use` (main 03b3488cd) | GAP → **MATCH** |
| 17 | Defining Currencies (473) | §6 Currencies (52) | Admin → Currencies (`workspace-desktop-shell.ts:1159`, enabled) | base currency stores, view currency displays, base rate 1.0, two-way conversion, Admin Superuser only | `AdminCurrency` records, rates and the `global.add_edit_delete_currencies` write gate (PR #2280) | `tests/test_admin_currencies_v26.py::test_conversion_round_trips_the_guide_example`, `::test_base_currency_cannot_be_marked_or_deleted`, `::test_currency_writes_follow_the_admin_and_privilege_rules` | PARTIAL → **MATCH** |
| 18 | Add a view currency (473) | §6 Add a view currency (52-53) | Admin → Currencies → Add | General tab (ID, name, symbol, exchange rate) and Appearance tab (separators, decimals, sign format) | both tabs stored (`administration_persistence.py:460-476`) behind `POST /api/projects/<id>/admin/currencies` | `tests/test_admin_currencies_v26.py::test_add_view_currency_then_display_amounts_in_it`, `::test_appearance_tab_controls_change_how_values_render`, `::test_view_currency_must_be_one_of_the_defined_currencies`, `::test_currency_model_validates_the_dialogs_fields` | GAP → **MATCH** |
| 19 | Define a base currency (474) | §6 Define a base currency (53) | Administration → Currencies tab (`workspace-administration.ts:3039`) | read-only Base flag, reconfigure by overwriting ID/name/symbol, previous base re-added to stay viewable | base row refuses mark/delete; reconfigure keeps the rate (`administration_application.py:620-741`) | `tests/test_admin_currencies_v26.py::test_base_currency_cannot_be_marked_or_deleted`, `::test_reconfiguring_the_base_row_renames_it_and_keeps_the_rate`, `::test_dialog_opens_on_the_base_currency_of_the_preferences`, `::test_renaming_a_view_currency_follows_the_selection` | PARTIAL → **MATCH** |
| 20 | Managing Financial Periods (474) | §7 (54-57) | Administration → Financial Periods (`workspace-administration.ts:3398 renderPeriods`, `:113 FinancialPeriod`) | period calendars with a default and per-project assignment; single or batch create; no overlap; dates immutable; midnight-23:59; past-period actuals; Add/Edit/Delete Financial Period Calendars privilege | project-scoped register with list/read/create (`project_lifecycle_routes.py:1527-1605` in main - the §5 anchor 1391-1465 predates PR #2283/#2284 and is corrected); 3ccebb0d9 adds single and batch DELETE, the p.56 overlap refusal and the past-period-actual block, with the p.67 box now gating every write method; still no calendar entity or default | `tests/test_p6_financial_period_api.py::test_versioned_typed_create_get_and_list_boundary`; `tests/test_p6_financial_periods_v26.py` (branch) | PARTIAL → PARTIAL |
| 21 | Create a batch of financial periods (477) | §7 batch (56) | Administration → Financial Periods | Batch Start/End Date, Every n Weeks/Months/Year, Period Ends On, Batch Create, minimum one week | main: one period per POST (`project_lifecycle_routes.py:1527-1605`). e06ff989c (unmerged): `P6FinancialPeriodBatch` expands the cadence (`p6_financial_period_repository.py:135-239`), `create_batch` writes it through `save_many` in one transaction (`p6_financial_period_api.py:117`), route `project_lifecycle_routes.py:1580-1639`, gated by the same p.67 box through `privilege_gates.py:413-417`; no dialog control yet | `tests/test_p6_financial_period_repository.py::test_monthly_batch_tiles_the_range_on_calendar_month_ends` and the eleven neighbours; `tests/test_p6_financial_periods_v26.py` (six batch scenarios, branch) | GAP → GAP (main basis) |
| 22 | Delete a financial period (478) | §7 Delete a financial period (57) | Administration → Financial Periods | delete refused when the period holds past-period actuals; all-or-none for a multi-select | main: GET list, GET one, POST only. 3ccebb0d9 (unmerged): `delete`/`delete_many` in `p6_financial_period_api.py:121,145`, the actuals block at `:116`, `_ranges_overlap`/`delete` in `p6_financial_period_repository.py:57,154,195,282`, routes at `project_lifecycle_routes.py:1620-1690`, gate reach at `privilege_gates.py:413-417` | `tests/test_p6_financial_periods_v26.py::test_a_selected_period_leaves_the_register`, `::test_a_period_with_past_period_actuals_cannot_be_deleted`, `::test_a_batch_selection_deletes_none_of_itself_when_one_period_is_blocked`, `::test_period_dates_may_not_overlap_the_register`, `::test_period_writes_need_the_financial_period_calendars_box`, `::test_the_platform_owner_deletes_periods_under_a_restricted_profile` | GAP → GAP (main basis) |
| 23 | Module access (480) | §8 Module access (60, users 58-59) | Admin → Users → Module Access tab (`workspace-administration.ts:3264 renderUsers`) | per-user module checkboxes; the P6 Professional flag gates login; Admin Superuser is restricted | per-user flags are stored and decide entry (`user_directory.py:950 set_modules`, `security_profiles.py:1231 set_module_access`, `privilege_gates.py evaluate_module_gate`, owner exempt; PR #2279, #2284); the Visualizer row of pp. 58/60 is a **documented refusal** rather than a gap (D-50, carried in the `security_privileges.py` `MODULES` comment on `58ca30aeb`: p. 60's flag "controls whether users can attempt to log into the Visualizer application" and CUBI has no Visualizer sign-in target, so a third checkbox would gate nothing); the other half of p. 60 - changing an Admin Superuser's modules is an edit of an Admin Superuser, so it needs an Admin Superuser - ships on `0334845ae` (unmerged) | `tests/test_privilege_gates_v26.py`; `tests/test_privilege_gates_http.py::test_the_module_access_checkbox_decides_entry`; `tests/test_user_directory_v26.py::test_module_access_is_written_per_user_and_counted`; branch `0334845ae` adds `tests/test_admin_superuser_maintenance_v26.py::test_module_access_and_profile_changes_are_edits_of_the_same_row` and `tests/test_user_directory_http.py::test_only_an_admin_superuser_maintains_an_admin_superuser_over_http`; `58ca30aeb` adds the pp. 58/60 refusal note and the `test_users_window_lists_accounts_modules_and_counts` assertion that the list is exactly `["engineering", "enterprise"]` with every row `page == 60` | PARTIAL → PARTIAL |
| 24 | Global Privilege Definitions (482) | §8 Global Privilege Definitions (61-67), profiles (76-78) | Admin → Security profiles (`workspace-desktop-shell.ts:1155`, enabled) + Admin → Users | named global and project privileges; create/assign/change/delete profiles; Admin Superuser and Project Superuser are not editable | 55 global + 44 project privileges with printed pages (`security_privileges.py`), editable profiles (PR #2277), 24 gated route families (`privilege_gates.py:256 GATE_RULES`, PR #2281, #2283); privileges whose P6 command has no CUBI surface (Global Change, exception site list, industry type) are catalogued but unenforceable; `0334845ae` (unmerged) moves the built-in-profile guard from "the platform owner" to the Help's own words - any Admin Superuser may apply the Admin Superuser profile (p. 61 "You can assign the Admin Superuser profile to as many users as you like", p. 76) while Project Superuser stays an Admin-Superuser act under the EPPM reading of G57535-02 p. 488 (D-48) - and refuses add, edit, delete and password on a row that already holds the Admin Superuser profile (p. 60); `58ca30aeb` (unmerged) gives the project-profile assignment the key the Help describes - "you also associate the project profile with an OBS element/responsible manager" (p. 60, and p. 77 steps 4-5; G57535-02 pp. 487-488) - so `user_security_profiles` now carries `obs_id` inside its primary key (with an idempotent repair for a deployed four-column table), `assign_project_profile`/`unassign_project_profile` accept exactly one of `project_id` or `obs_id`, an element that does not exist answers `OBS_ELEMENT_NOT_FOUND` as a missing referent instead of a malformed request, and a project is resolved through its own element inside `assigned_profile_ids`, which is why no runtime wiring changed. The element governs the projects that name it and not its subtree, because no v26 page documents a grant downward (D-49) | `tests/test_security_profiles_v26.py::test_catalogue_matches_the_guide_counts_and_order`, `::test_catalogue_pages_stay_inside_the_documented_sections`, `::test_seed_ships_the_two_locked_superuser_profiles`, `::test_admin_creates_and_edits_a_profile_with_the_auto_select_closure`, `::test_assigning_a_superuser_profile_is_an_admin_superuser_act` (renamed on `0334845ae` to match what pp. 60/61/76/78 and D-48 say the guard is), and `tests/test_admin_superuser_maintenance_v26.py` (10 scenarios, branch `0334845ae`); `tests/test_privilege_gates_v26.py`; `tests/test_obs_project_profiles_v26.py` (13 scenarios, branch `58ca30aeb`) and `tests/test_user_directory_http.py::test_a_project_profile_keyed_on_an_obs_element_over_http` (the element created through `/p6/obs-nodes`, the assignment, the list row, the 404, the removal and the account deletion over the shipped preview app) | PARTIAL → PARTIAL |
| 26 | Define maximum hierarchy levels (460) | §4 Data Limits tab (38, G57535-02 565-566) | none in the window - API-only over `PUT /administration/preferences`, like ID Lengths; a dialog tab needs the protected `workspace-administration.ts` | a stored maximum depth per hierarchy, applied on add/edit | on `origin/main`: no Data Limits tab, no column, no reader; the one depth bound is `MAX_CATEGORY_DEPTH = 8` for category nesting (`administration_persistence.py:177,211`). On `feat/eng-admin-module-access-enterprise` @ 4a674bcb9 (unmerged): the tab holds the thirteen documented fields with their own ranges and the WBS, OBS, resource, role and cost-account trees each bound the depth of the next add or edit; the five *Code tree maximum levels* fields are stored and range-checked but have no hierarchy to measure (`P6CodeValue` is flat, `p6_code_repository.py:15-27`) | `tests/test_p6_data_limits_v26.py` (11 scenarios, 5 falsifications) | GAP → GAP (branch only, no UI, nothing moved before merge) |
| 27 | Define maximum project activity codes (460) | §4 Data Limits tab (39, G57535-02 566) | none in the window; enforced on the P6 code write path | maximum number of activity codes per project, 0-500 | on `origin/main`: OBS records are length-capped (`p6_obs_repository.py:15-18`) and never counted - the cited path belongs to row 26, see §8.4. On `feat/eng-admin-module-access-enterprise` @ 4a674bcb9 (unmerged): `P6CodeAPI.create` counts the activity-area codes the project holds plus the one being added (`p6_code_api.py:95-132`) and refuses the write past the stored ceiling with `ACTIVITY_CODE_COUNT_LIMIT_REACHED`; an edit to an existing code and other subject areas stay open | `tests/test_p6_data_limits_v26.py::test_the_activity_code_count_ceiling_bounds_the_next_code_added` | GAP → GAP (branch only) |
| 28 | Define maximum baselines (460) | §4 Data Limits tab (39, G57535-02 566) | none in the window; enforced on the baseline write path | maximum number of baselines per project | on `origin/main`: `P6BaselineAPI.create` checks scope + `PROJECT_WRITE` only (`p6_baseline_api.py:57-60`). On `feat/eng-admin-module-access-enterprise` @ 4a674bcb9 (unmerged): the same create counts the register and refuses the next add past the stored ceiling (`BASELINE_COUNT_LIMIT_REACHED`); the field is unbounded by default because p.566 refuses to bound it, and `Maximum baselines copied with project` is stored and range-checked only, since CUBI has no project-copy operation | `tests/test_p6_data_limits_v26.py::test_the_baseline_count_ceiling_bounds_the_next_baseline_added`, `::test_the_unbounded_baselines_field_takes_any_number`, `::test_the_code_tree_and_baseline_copy_fields_are_stored_without_a_write_path` | GAP → GAP (branch only) |
| 29 | Define default earned value settings (461) | §4 Earned Value tab (40) | Project Details → Defaults (per project) | administrator defaults for the percent-complete technique, the ETC technique and the earned-value calculation mode | percent-complete default exists per project and is applied at activity add (`routes:2612-2646`, `project_lifecycle.py:85,273,807`); no Earned Value tab, no ETC technique, no calculation-mode choice | `tests/test_p6_earned_value_period_series.py` (project-level, not the admin default) | PARTIAL (added) |
| 30 | Set global summarization options (461) | §4 Options tab (40-41) | none | By calendar / By financial period, with WBS-level and resource/role intervals | spreads store a caller-supplied period (`routes:7209-7216`, `p6_resource_spread_repository.py:63,74-80`); no interval switch, no summarizer | `tests/test_p6_resource_read_api.py`, `tests/test_p6_postgres_resource_spread.py` (storage, not summarization policy) | GAP (added) |

The 25th row, missing from the 2026-12-04 table, is `Create a financial period
(P6 Professional Only)` (Help p.476). It stays **MATCH** and its evidence text was not edited:
the Administration Guide p.55 confirms the create flow that
`POST /p6/financial-periods` already implements
(`tests/test_p6_financial_period_api.py::test_versioned_typed_create_get_and_list_boundary`).
The "row 22" of the 2026-12-04 footnote was neither wrong nor right without a convention: it is
**file line 22** of `help-topic-verdicts.tsv` and **data row 21** once the header is excluded, and
this document's own table numbers it 25. The table therefore carries its own `#` column and every
count in §1, §8.2 and the GAP record is stated as "ledger file line N" or as a histogram over the
verdict column, never as a bare row number.

Rows 26-30 arrived later than the rest of the table and deliberately keep the `#` sequence: the
§4 row-set correction (§8.3) added five audited topics, appended at the **end** of the Chapter 12
block in `help-topic-verdicts.tsv` (file lines 27-31) instead of in section order, because
"file line N" is the convention this document cites and an insertion before file line 9 would
have renumbered eighteen cited lines while changing nothing about them. The section order is
therefore: §2 rows 1-2, §4 rows 3-11 plus 26-30, §3 row 12, §5 rows 13-15 plus 29's EVM
neighbours, §6 rows 17-19, §7 rows 20-22, §8 rows 23-24.

## 6. Corrections outside Chapter 12

`2 Getting Started / Admin Menu (P6 Professional Only)` stays **PARTIAL**. In the 2026-12-04
pass its evidence ended with "the missing G57530-01 Administration Guide blocks the remaining
administrative semantics"; that clause was repointed at the archived guide and this record,
leaving the rest of the sentence alone.

The 2026-12-05 WS-2 pass rewrote that remainder, because it was no longer true of main: the row
claimed "Currencies is a GAP row with no currency dictionary" and that "Security Profiles editing
remains disabled with its stated reason (`workspace-desktop-shell.ts:1074` REASONS.security,
`:1078` REASONS.currencies)". PR #2277 and #2280 shipped both dialogs and the menu rows are now
enabled at `workspace-desktop-shell.ts:1149-1162`. The new evidence names the six Admin commands
the Help topic itself prints (pp.73-74), the line each CUBI row sits on, and the three things that
still keep the row PARTIAL: no Project Access section in the Users window, no online-help location
in Admin Preferences, no LDAP import. It also records that the Help's Users tab set is General,
Contact, Global Access, Project Access and Module Access with resource access carried by the
*All Resource Access* checkbox (G57530-01 pp.59, 73-76), which settles the tab-name question this
record previously left open (D-11).

Three Chapter 2 **toolbar** rows were re-verdicted in the same pass, against the generator input
`toolbar-verdicts.tsv` rather than this table: `Users` (was justified by a disabled rail target),
`Security Profiles` → MATCH and `Currencies` → MATCH, replacing reasons that pointed at
`workspace-toolbar-registry.ts:139/295` and a disabled Admin row. `help-toolbar-parity.tsv` was
regenerated from those verdicts, so §7's earlier "this change does not rewrite the toolbar
parity" no longer describes the state of the repository; `build-toolbar-parity.mjs --check`
passes on the regenerated file (it failed before the three rows were corrected, because their
reasons cited disabled targets).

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
missing). **Both stated reasons are now false of main**, and that is the remaining problem:
the Users window and the Security Profiles dialog ship and are reachable from the Admin menu
(PR #2279, #2277), and the menu-level behaviour is proven at model level by
`apps/web/src/workspace-desktop-shell.test.ts:609-630`. The keyboard rows cannot be rewritten
by hand - `build-key-matrix.mjs` regenerates both the TSV and the MD from the stage-41 probe
JSON (writes at `:1015-1016`), so closing K106/K107 means re-running that browser probe against
the shipped surfaces and letting the generator produce the new reason strings. That probe is a
heavy serialized run, so it was deliberately not started inside this WS-2 pass; it is recorded
as a blocker rather than papered over by editing a verdict.

The seven Chapter 2 toolbar rows named in §5.2 of the parity matrix
(`Currencies`, `Resource Codes`, `Project Codes`, `Security Profiles`, Admin Preferences
content) keep their verdicts; three of them had their reasons replaced and the parity file was
regenerated, as §6 states.

Blocked on implementation (the 30 rows above, and the same list before the §4 row-set
correction added the last five): consent notices, invalid file types, the
exception site list, the code separator, the week start day, the default activity
duration, ID-length maxima, time-period abbreviations, the Online Help location, the
industry type, unit-of-measure deletion, financial-period batch create (closed on e06ff989c, unmerged), plus the partial
halves of workhours, categories (the `global.add_edit_delete_categories` gate is written on
`27eaedfc6`, unmerged), units, period management (delete/overlap on `3ccebb0d9`, batch create on `e06ff989c`, unmerged),
module access (no Visualizer
module) and privilege enforcement for commands CUBI does not have. The currency family is no
longer on this list - PR #2280 closed it (§1, §5 rows 17-19).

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
   a pre-existing Help-only extractor discrepancy on this box, outside the Chapter 12 rows this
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

### 8.2 2026-12-05 WS-2 correction pass

The tables above are left as the 2026-12-04 record. Measured again after this pass, at
`origin/main = 462856311`:

| Check | Result |
| --- | --- |
| Chapter 12 verdict histogram | **7 MATCH, 5 PARTIAL, 13 GAP over 25 rows** - the three currency moves of the first pass plus the three §5 category/unit moves of the second (4/7/14 in between). Counted on the verdict column (`awk -F'\t' 'NR>1 && $1 ~ /12/ {c[$5]++} END{for (k in c) print k, c[k]}' help-topic-verdicts.tsv`), because a text search over the file counts the word MATCH inside evidence prose and over-reports |
| Rows changed in `help-topic-verdicts.tsv` | 7 Chapter 12 rows re-verdicted or re-evidenced (2 categories, 3 currencies, module access, global privilege definitions) + 3 Chapter 12 rows whose evidence cited anchors main moved (abbreviations, Online Help, industry type) + 1 Chapter 2 `Admin Menu` row. No other chapter touched |
| `node docs/qa/tools/v26-help-parity-audit/build-help-coverage-matrix.mjs` + `--check` | regenerated in this worktree, then PASS - coverage ledger matches its inputs: 974 Help topics |
| `node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs` + `--check` | FAILED here before the pass (derived columns stale on rows 9/13/92/93/105), regenerated, now PASS - toolbar parity matches the register: 139 Help rows, 139 verdicts, 72 MATCH / 32 GAP / 18 PARTIAL unchanged |
| `node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs --check` in `cubi-eng-admin` | PASS there too, with the three WS-2 verdict rows applied (74 MATCH / 31 GAP / 18 PARTIAL) |
| `py -3 -m pytest` on the 10 WS-2 suites at `462856311` | 177 passed in 400.66s - recorded in the WS-2 report, not repeated here |

### 8.3 2026-12-05 §4 row-set correction

The parity audit counts rows against the ledger, so a ledger missing topics under-counts the
domain instead of exposing it. §4 of G57530-01 is 7 pages (36-42) and its contents page (p.4)
lists fifteen topics; `help-topic-verdicts.tsv` carried ten §4 rows (file lines 4-12 plus the
ID Lengths row). Five were absent - not marked GAP, not marked anything:

| §4 topic | Help p. | Measured at `origin/main` | Verdict |
| --- | --- | --- | --- |
| Define maximum hierarchy levels | 460 | Data Limits tab absent from the dialog and from the record; only `MAX_CATEGORY_DEPTH = 8` bounds nesting, and only for categories (`administration_persistence.py:177,211`) | GAP |
| Define maximum project activity codes | 460 | OBS is length-capped (`p6_obs_repository.py:15-18`), never counted (`upsert` `:119,:197`) | GAP |
| Define maximum baselines | 460 | `P6BaselineAPI.create` = scope + `PROJECT_WRITE` (`p6_baseline_api.py:57-60`) | GAP |
| Define default earned value settings | 461 | per-project percent-complete default applied at activity add (`routes:2612-2646`); no Earned Value tab, no ETC technique, no calculation mode | PARTIAL |
| Set global summarization options | 461 | spreads keyed to a caller-supplied period (`routes:7209-7216`, `p6_resource_spread_repository.py:63,74-80`); no summarization switch or job | GAP |

Method, so this class of defect is checkable rather than trust-me: the §4 topic list was read
from the guide's contents page (`py -3 tools/help_pdf_lookup.py page 4 --doc administration-v26`),
the ledger's §4 rows were listed with `awk -F'\t' '$1=="12 Administration" && $2 ~ /Administrative Preferences/'`, and the two lists were compared by title. The same comparison
against §5-§8 found no further omissions, and `Create a financial period`, which the 2026-12-04
table footnoted, is present in the ledger.

| Check | Result |
| --- | --- |
| Chapter 12 row count | 25 → **30** (5 appended at file lines 27-31; no existing line renumbered) |
| Chapter 12 verdict histogram | 7 MATCH, 5 PARTIAL, 13 GAP over 25 rows → **7 MATCH, 6 PARTIAL, 17 GAP over 30 rows** (the added PARTIAL is row 29, earned value) |
| Verdicts moved by the correction | **none** - five rows added, twenty-five untouched |
| `build-help-coverage-matrix.mjs` + `--check` | regenerated, PASS - 974 Help topics |
| `build-toolbar-parity.mjs --check` | PASS - 139 Help rows, 139 verdicts |

Consequence for the workstream: the five rows are ordinary implementation gaps with cited
sources, not blockers, and four of them are §4 Data Limits / Options settings that would ride the
same preferences row as the ID Lengths tab if the owner prioritises them. The counting defect
itself is closed here.


### 8.4 2026-12-06 §4 Data Limits tab (rows 26/27/28)

The three §4 Data Limits rows arrived with the row-set correction and were the next
implementable unit after ID Lengths. `4a674bcb9` on `feat/eng-admin-module-access-enterprise`
(unmerged, no push, no merge) adds the tab, and the pass is recorded here rather than only in
the ledger cells because two of the tab's fields cannot be enforced and one audit citation was
wrong.

| What | Where | Evidence |
| --- | --- | --- |
| The tab itself | `src/construction_pm/p6_data_limits.py`: `DATA_LIMIT_FIELDS` holds the thirteen fields in tab order with the range each one states in its own G57535-02 p. 565-566 sentence; `DataLimits` is a column of the revision-guarded preferences row in both stores; a payload that omits the tab keeps the stored ceilings | `test_the_data_limits_tab_lists_the_thirteen_documented_fields`, `test_the_tab_refuses_what_the_dialog_does_not_offer` (fourteen refused values, refusal carries `{'kind','limit','value'}`), `test_a_payload_that_omits_the_tab_keeps_the_stored_ceilings` |
| Hierarchy depth (row 26) | WBS, OBS, resource, role and cost-account writes measure the new node's chain against their own field (`DATA_LIMIT_FOR_STRUCTURE`, `chain_depth`), so a smaller ceiling refuses the next add or edit and never restructures what is stored - the Note on p. 38 | `test_the_wbs_ceiling_bounds_the_next_add_and_the_next_edit`, `test_the_obs_ceiling_bounds_the_enterprise_tree`, `test_each_tree_follows_its_own_ceiling` |
| Activity codes (row 27) | `p6_code_api.py:95-132` counts the activity-area definitions and refuses past the stored 0-500 ceiling; the count is what the field states, so an edit is not an add and the other subject areas are untouched | `test_the_activity_code_count_ceiling_bounds_the_next_code_added` |
| Baselines (row 28) | `p6_baseline_api.py:57-79` counts the register before the write. p. 566 gives this field no upper bound - "There is no limit to the number of baselines per project, so you can enter any number in this field" - so the default is `None` (no ceiling) and only a number an administrator typed bites | `test_the_unbounded_baselines_field_takes_any_number`, `test_the_baseline_count_ceiling_bounds_the_next_baseline_added` |
| Owner exemption | The owner's 2026-12-06 instruction: the platform-owner account is the single exception to every ceiling. `for_actor()` reuses `is_platform_owner` (`application/authorization.py:68`) - the predicate `privilege_gates.py:541,593` already short-circuits on - so no documented P6 role is redefined and the enterprise tier stays bound. `owner_exempt` is a view flag: not in `as_dict()`/`to_json()`, and refused as `UNKNOWN_ADMIN_DATA_LIMIT_FIELD` if a payload sends it | `test_p6_data_limits_v26.py::test_the_platform_owner_account_is_not_restricted`, `test_p6_id_lengths_v26.py::test_the_platform_owner_account_is_not_restricted_by_a_stored_maximum` (recorded as D-44 in `docs/branding/design-system/11-decision-log.md`) |

Four fields are stored and range-checked but cannot be enforced, and the row is not green on them:

| Field | Documented range | Why it cannot be enforced yet |
| --- | --- | --- |
| Activity / Resource / Project / Assignment / Role Code tree maximum levels | 1-25 each (p. 565) | `P6CodeValue` (`p6_code_repository.py:15-27`) is flat - a code value has no parent - so there is no tree to measure. Five fields, one missing data model |
| Maximum baselines copied with project | 1-50 (p. 566) | the field bounds a project-copy operation, which CUBI does not implement at all |

Two audit corrections fall out of the implementation:

1. Ledger row 27 (file line 28) cited `p6_obs_repository.py:15-18` and `upsert :119,:197` as evidence for *activity codes*. That is row 26's OBS path. The activity-code write path is `P6CodeAPI.create` over `P6CodeApplicationService`, which is where the ceiling now lives; the original sentence is kept in the ledger for audit trail and the correction is stated next to it rather than overwriting it.
2. The Administration area exposes no route that creates a code, so row 27's ceiling guards the P6 route that does exist. That is the same window half of the problem rows 26-28 already carry: every field of this tab is API-only until `workspace-administration.ts` (protected) grows the tab.

| Check | Result |
| --- | --- |
| New suite | `tests/test_p6_data_limits_v26.py` measured **11 passed in 101.39s (0:01:41)** on its own over the shipped preview composition; `tests/test_p6_id_lengths_v26.py` grew a ninth scenario (9 passed in 83.05s (0:01:23)) for the same owner exemption |
| Falsifications | five, all red: ignoring the WBS depth check, collapsing the OBS ceiling back into `P6_OBS_NODE_REQUEST_INVALID` (the exception-ordering trap - `P6DataLimitError` subclasses `ValueError`, so its clause has to precede the collapse), widening EPS/WBS past the documented 1-50, restricting the platform-owner account, and dropping the tab from the preferences payload. After restore the working tree is byte-identical |
| Regression | the 25 Administration / P6-master / privilege / repository suites run serially on `4a674bcb9`: **365 passed, 2 skipped, 0 failed across all 25 suites** (serial, 1088.84s of measured suite time, 1136s wall). One suite needed the repin the ID Lengths pass predicted - the `data_limits` column is the 15th preferences column, so the currency re-key CAS parameter moved from index 14 to 15 in `tests/test_postgres_administration_store.py::test_update_currency_rekeys_the_preferences_alongside_the_row`, which now also asserts the re-key carries both tab blobs instead of blanking them |
| Verdicts moved | **none** - rows 26/27/28 stay GAP on `origin/main` until the branch merges, and the functional Preview evidence for all three is blocked by the protected `workspace-administration.ts` tab, not by missing logic |
| Chapter 12 histogram | unchanged at **7 MATCH, 6 PARTIAL, 17 GAP over 30 rows** (re-read from the verdict column by this script, not restated) |


### 8.5 2026-12-06 §4 Time Periods tab (ledger lines 10/11)

`Set default workhours` and `Set abbreviations for displaying time` are the two §4 rows that
share one tab, and they close together or not at all: the abbreviations without the factors
would be a label table with nothing to label. `030a443d5` on
`feat/eng-admin-module-access-enterprise` (unmerged, no push, no merge) adds the tab.

| What | Where | Evidence |
| --- | --- | --- |
| The tab itself | `src/construction_pm/p6_time_periods.py`: `TIME_PERIOD_FIELDS` holds the four Hours per Time Period factors in dialog order with the range each one states in its own G57535-02 p. 607 sentence (Day 1-24, Week 1-168, Month 1-744, Year 1-8784) and CUBI's shipped values (8/40/160/2080, copied from `scheduling/calendar_periods.py:35-38`), plus the checkbox and the five abbreviations of p. 694. One JSON cell on the revision-guarded preferences row in both stores; a payload that omits the tab keeps the stored factors | `test_the_time_periods_tab_lists_the_documented_fields`, `test_the_tab_refuses_what_the_dialog_does_not_offer` (sixteen refused values, each refusal carrying `{'kind','limit','value'}`), `test_a_payload_that_omits_the_tab_keeps_the_stored_factors`, `test_the_store_keeps_the_tab_beside_the_other_two` |
| Which source converts (row 9) | `TimePeriods.resolve_hours_per_day` is the single predicate both converters call: `authoritative_schedule_input_composer.py:208` (`_hours_per_day_for_rate`) and `assignment_calendar_hours()` in `p6_persisted_resource_leveling_resolver.py`. Routed through one function on purpose - if the composer used the tab while the replay kept using the calendar, every cleared-checkbox project would fail its own leveling replay. Marked: the calendar of the assignment decides and a calendar-less assignment stays unresolved, which is the existing `RESOURCE_DEPENDENT_CALENDAR_HOURS_PER_DAY_REQUIRED` failure, not a silent 8. Cleared: the tab decides and the calendar is never consulted | `test_cleared_checkbox_makes_the_tab_the_only_conversion_factor`, `test_marked_checkbox_ignores_the_tab_and_uses_the_calendar`, `test_an_unwired_surface_and_a_legacy_row_keep_today_behaviour` |
| The arithmetic, not a restatement of it | G57535-02 pp. 160-161 works the example the two modes have to disagree on: an 8h/d Admin tab over a 10h/d activity calendar turns a 30h duration into `3d6h`, while the calendar's own factor gives `3d`, and the page recommends marking the checkbox "to avoid unexpected display results". So marked is the default, which is also CUBI's behaviour today - an unset tab changes no number | `test_the_documented_example_disagrees_between_the_two_modes` |
| Abbreviations (row 10) | Five fields, stripped text, refused past 12 characters or with a control character, rendered by `format_duration`. The Help ships no spelling for week/month/year and states no length, so only the two spellings it writes itself ("3d6h", "8h/d" on p. 161) ship a value; a blank contributes no label, the rule p. 203 states for a time period whose Show Duration Label checkbox is not marked. The 12-character guard is CUBI's own storage limit, recorded as a choice | `test_stored_abbreviations_are_what_a_time_period_displays` |
| Owner invariant (D-44) | The tab converts, it does not gate, so it carries **no** `owner_exempt` flag: an hours-per-day that differs for the owner would change the owner's numbers rather than the owner's access. The exemption is kept where it belongs - the `global.edit_admin_preferences` box of p. 36 on the write path, which the owner passes without being granted, and a payload that sends `owner_exempt` is refused `UNKNOWN_ADMIN_TIME_PERIOD_FIELD` | `test_the_platform_owner_is_not_restricted_by_this_tab` (member reads the tab, member write 403, owner write succeeds, both accounts convert through the same number; the created test user is deleted and its absence confirmed in the same scenario) |

| Check | Result |
| --- | --- |
| New suite | `tests/test_p6_time_periods_v26.py` (10 scenarios) plus the two new Postgres-twin assertions measured **28 passed in 96.18s (0:01:36)** together over the shipped preview composition |
| Falsifications | three, all red: ignoring the checkbox in the composer reddens the cleared-mode scenario, dropping the tab from the view-currency rebuild reddens the keep-the-stored-factors scenario, and widening Hours/Day past the documented 1-24 reddens the refusal scenario. After restore the three files are byte-identical (hash-checked) |
| Regression | the ten suites that touch a patched file, run serially in three batches: **135 passed, 0 failed** (batch A `test_admin_preferences_v26`, `test_admin_currencies_v26`, `test_p6_id_lengths_v26` = 27 in 359.73s; batch B `test_p6_data_limits_v26`, `test_p6_code_reference`, `test_administration_production_composition` = 34 in 132.64s; batch C `test_authoritative_schedule_snapshot_composer`, `test_persisted_resource_leveling_resolver`, `test_activity_scale_snapshot_completeness` = 46 in 14.31s; plus the 28 above). One suite needed the repin the Data Limits pass predicted: the `time_periods` column is the 16th preferences column, so the currency re-key CAS parameter moved from index 15 to 16 in `tests/test_postgres_administration_store.py::test_update_currency_rekeys_the_preferences_alongside_the_row`, which now also asserts the re-key carries all three tab blobs instead of blanking them |
| Verdicts moved | **none** - ledger lines 10 and 11 keep PARTIAL and GAP on `origin/main` until the branch merges, and the functional Preview evidence for both is blocked by the protected `apps/web/src/workspace-administration.ts`, not by missing logic |
| Chapter 12 histogram | unchanged at **7 MATCH, 6 PARTIAL, 17 GAP over 30 rows** (re-read from the verdict column with `awk`, not restated); `build-help-coverage-matrix.mjs --check` passes at 974 topics and `build-toolbar-parity.mjs --check` at 139 rows, with the regenerated matrix differing from its previous state only in the two evidence cells written here |

Four things this tab does not yet reach, stated rather than counted as done:

| Open item | Why |
| --- | --- |
| The Administration window has no Time Periods tab | the tab is API-only over `PUT /administration/preferences`; a panel means `apps/web/src/workspace-administration.ts`, one of the five protected files - the same dependency rows 8, 26, 27 and 28 carry |
| `importing/reference_persistence.py:1286` builds a composer with no policy | that surface has no administration store in scope, so it keeps the documented default (marked: the assigned calendar decides). Wiring it needs the store threaded through the import path, not a guessed factor |
| No end-to-end leveling replay over a non-daily rate | the resolver's cleared branch shares `resolve_hours_per_day` with the composer and is covered by the unit scenarios, but the shipped resolver fixture uses daily rates only, so no test drives a full replay through a cleared tab. Recorded as a coverage gap, not claimed as measured |
| No consumer of the abbreviations in the web display layer | `format_duration` is the backend renderer; `workspace-formats.ts:182,193` still takes labels from the caller, so row 10 cannot leave GAP on the UI half from the server alone |

### 8.6 2026-12-06 §8 Users / Security Profiles (ledger rows 23/24)

The re-scope leaves this line on §8 only - Users and Security Profiles - and the §4
General-tab units belong to the Preferences line, so nothing under `p6_general_settings.py`
is touched here. The sentence this pass implements is the one G57530-01 §8 p. 60 writes and
CUBI never enforced: "Only an Admin Superuser can add, edit, or delete Admin Superusers or
change an Admin Superuser's password" (the same page adds "Only an Admin Superuser can apply
the Admin Superuser profile to a user"; G57535-02 p. 480 repeats both bullets verbatim).
`0334845ae` on `feat/eng-admin-module-access-enterprise` (unmerged, no push, no merge) closes it.

| What | Where | Evidence |
| --- | --- | --- |
| The rule itself, in one place | `src/construction_pm/security_profiles.py:249-280`: `holds_admin_superuser_profile` and `admin_superuser_maintenance_allowed(target_profile_ids, actor_profile_ids, actor_is_platform_owner=)` - the predicate is about the **profile on the row**, not a role and not a privilege | `tests/test_admin_superuser_maintenance_v26.py::test_the_predicate_follows_the_profile_not_a_role_or_a_privilege` |
| Users half (p. 60: add/edit/delete/password) | `src/construction_pm/user_directory.py:635 _assert_writable`, the single guard the four write paths share - `update_user:816`, `set_password:899`, `delete_user:935`, `set_modules:950` - now refuses `ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED` after the existing `GLOBAL_ADMIN_PROTECTED` check | the four refusal scenarios in the new suite (stored row byte-unchanged, hash unchanged, delete then `USER_NOT_FOUND`, profile rows unchanged) plus `tests/test_user_directory_http.py::test_only_an_admin_superuser_maintains_an_admin_superuser_over_http` over the shipped preview app: 403 + the code on PUT user, PUT password, PUT modules and DELETE, `details.actor_user_id` naming who tried, and a GET list identical before and after the four attempts |
| Profiles half (p. 60: apply) | `security_profiles.py:1192 _assert_target_writable` (called by `assign_global_profile:1071`, `assign_project_profile:1108`, `unassign_project_profile:1134`, `set_module_access:1241`) refuses a maintenance act against a row that holds the Admin Superuser profile | `::test_an_admin_superuser_maintains_another_admin_superuser`, `::test_module_access_and_profile_changes_are_edits_of_the_same_row` |
| A guard that was **too strict** for the Help | `security_profiles.py:1167 _assert_profile_assignable` shipped "platform owner" where p. 60 says "an Admin Superuser" (its `SUPERUSER_PROFILE_REQUIRES_OWNER` code stays: both localized strings at `workspace-administration.ts:1652,2124` already read "Only an Admin Superuser can apply the Admin Superuser profile", so the copy was Help-true and only the actor class behind it was wrong), and p. 61/p. 76 say the Admin Superuser profile can be applied freely by that holder - so a second Admin Superuser could not do the one thing the page lets them do. Now: any Admin Superuser may apply the Admin Superuser profile | `::test_applying_the_admin_superuser_profile_needs_an_admin_superuser` (owner and a non-owner Admin Superuser both succeed, an ordinary administrator does not) |
| p. 60 vs p. 78, resolved without asking the owner | p. 60 restricts the Admin Superuser profile only; p. 78's Tip restricts Project Superuser too. The documents settle it themselves: G57535-02 p. 488 prints **both** rules, one per database mode - P6 Professional: only the Admin Superuser profile is owner-restricted; P6 EPPM: "Only an Admin Superuser can apply the Admin Superuser or Project Superuser profile to a user." CUBI's Administration area is the EPPM-shaped case, so the strict sentence governs Project Superuser. Recorded as **D-48** | `::test_project_superuser_stays_an_admin_superuser_act_in_the_eppm_shape`; the renamed `test_security_profiles_v26.py::test_assigning_a_superuser_profile_is_an_admin_superuser_act`, whose stale "p. 78" comment is replaced by the pp. 60/61/76/78 + p. 488 citation |
| D-44, the owner invariant | The owner row is refused **first** in both guards (`GLOBAL_ADMIN_PROTECTED`), so the new rule can never narrow the owner: the owner still edits, re-modules, re-passwords, deletes and assigns, and the owner is never a target of another account. The exemption is expressed as "owner is not restricted", never as a new role | `::test_a_privilege_holder_is_not_thereby_an_admin_superuser` (the `global.add_edit_delete_users` holder keeps editing ordinary accounts - the new rule adds a protected class, it does not demote anyone) and the owner leg of the HTTP scenario, which succeeds on the same PUT that returned 403 |
| No credential leaks | The refusal payload carries `user_id`, `actor_user_id` and `profile_id` only | `::test_no_credential_or_secret_leaks_from_the_new_refusal` |

| Check | Result |
| --- | --- |
| New suite | `tests/test_admin_superuser_maintenance_v26.py` (10 scenarios) on `0334845ae`: **10 passed in 3.93s** |
| Same-area run | `test_security_profiles_v26.py` + `test_admin_superuser_maintenance_v26.py`: **37 passed in 4.84s** |
| Regression batch A | `test_security_profiles_v26`, `test_user_directory_v26`, `test_privilege_gates_v26`, `test_admin_preferences_v26`, `test_admin_categories_v26`, `test_admin_currencies_v26`, `test_migrations_admin_categories`: **158 passed in 252.60s** |
| Regression batch B1 | `test_security_profiles_http`, `test_user_directory_http`: **14 passed in 187.65s** |
| Regression batch B2 | `test_privilege_gates_http`, `test_administration_production_composition`: **10 passed in 97.79s** |
| Falsifications | three, all red: F1 "the p. 60 rule never bites" (7 failed, 3 passed), F2 "the platform owner gets restricted" (1 failed), F3 "a Project Superuser counts as an Admin Superuser" (1 failed). After restore the tree measured byte-identical (sha256 prefix `329742a9`) |
| Verdicts moved | **none** - rows 23 and 24 stay PARTIAL → PARTIAL: the ledger counts rows against `origin/main`, and `0334845ae` is unmerged |
| Chapter 12 histogram | unchanged at **7 MATCH, 6 PARTIAL, 17 GAP over 30 rows** - no row's verdict column was edited by this pass |

Four things this pass does not reach, stated rather than counted as done:

| Open item | Why |
| --- | --- |
| The new refusal has no localized sentence | `ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED` returns code + category `authorization` (403) from the API, but the code→copy switch lives in `apps/web/src/workspace-administration.ts:1650,2122`, one of the five protected files. the UI falls through to the switch's default and prints the code itself ("... was not saved (${code})", `workspace-administration.ts:1665`). The refusal itself is unambiguous in the API and in the tests; the sentence is the missing half |
| ~~Project profiles are bound to a project, not to an OBS element~~ **closed by §8.7** | guide pp. 60/77 and G57535-02 pp. 487-488 assign project profiles through the OBS element the responsible manager owns; `assign_project_profile` used to store `(scope, project_id, profile_id)`. `58ca30aeb` widens the key to `obs_id` and resolves a project through its own element, recorded as D-49, so this row is closed at the service, store and HTTP layers and stays open only in the display half named below |
| Visualizer stays out of `MODULES` **by decision, not by omission** (D-50) | p. 58 lists "P6 Professional" and p. 60 states the flag "controls whether users can attempt to log into the Visualizer application", so it is a login gate for an application. CUBI has none: the word appears only in the generated reference catalogue and as the unmapped VIZ-001 gap in `p6_code_reference.py`. `MODULES` therefore ships engineering/enterprise and the reason is carried in the code comment, so row 23 keeps PARTIAL with a documented refusal instead of a checkbox that gates nothing |
| No functional Preview evidence for this row | the branches are unmerged and deployment is out of scope by the owner's limits, so the evidence here is the local HTTP run over the shipped preview composition, not the official Preview surface |

### 8.7 2026-12-06 §8 OBS-keyed project profiles (ledger row 24)

The next Help step on this line is the half of p. 60 that the Users window could not
represent at all. The page states the key twice - "When you assign a project profile to a
user, you also associate the project profile with an OBS element/responsible manager" and,
for a P6 EPPM database, the same sentence above it - and the procedure repeats it as two
dialog rows (p. 77, steps 4-5: "Double-click the OBS element/responsible manager whose
project information you want to allow the user to access, then click Close. Double-click the
Security Profile field, then select a profile"). G57535-02 pp. 487-488 is the same model from
the engineering side: "Project profiles are assigned to users based on the OBS hierarchy",
"The assigned OBS element determines the EPS and WBS elements for which the user can access
project information", "Each project profile is associated with an organizational breakdown
structure (OBS) element to determine which EPS structure elements an individual user can
access". CUBI stored `(scope, project_id, profile_id)`, so an element assignment had to
borrow the empty `project_id` and a second element silently overwrote the first: the shape the
Help describes could not be stored. `58ca30aeb` on
`feat/eng-admin-module-access-enterprise` (unmerged, no push, no merge, no deploy) closes it.

| What | Where | Evidence |
| --- | --- | --- |
| The key | `security_profiles.py` `_SCHEMA`: `obs_id TEXT NOT NULL DEFAULT ''` inside `PRIMARY KEY (tenant_id, user_id, scope, project_id, obs_id)`, plus the `user_security_profiles_obs` index | `tests/test_obs_project_profiles_v26.py::test_two_elements_for_one_user_are_two_rows` (two rows survive, and the two grants stay different: Team Member holds no `project.schedule_projects`) |
| A deployed table converges | `security_profiles.py:_upgrade_assignment_key`, called from `initialize()` **before** the schema statements - otherwise the new `CREATE INDEX` would fail on the column it exists to add. SQLite rebuilds the table inside one transaction (a failure part-way leaves the original), Postgres swaps the primary-key constraint; both are idempotent | `::test_a_database_without_the_obs_key_converges_and_keeps_its_rows` (a hand-made four-column table with a stored row: PK columns become the five, the stored row is still readable, the second element now fits, and a second `initialize()` moves nothing) |
| One assignment names one key | `SecurityProfileService.assign_project_profile(actor, target, profile_id, *, project_id="", obs_id="")` refuses when both or neither is given (`PROFILE_SCOPE_MISMATCH`, the existing code, so no new error surface) | `::test_exactly_one_key_names_one_row` |
| The element is a referent, not a string | the same method checks `store.obs_table_present()` then `obs_element_exists()` and raises the new `OBS_ELEMENT_NOT_FOUND`, whose category is `not_found` (404) rather than `validation` | `::test_an_unknown_element_is_refused_and_writes_nothing`, and the 404 leg of the HTTP scenario, which also proves the users list is byte-identical after the refusal |
| What the row governs | `projects_at_obs` reads the projects whose `obs_id` **is** the assigned element; the response carries `obs_id`, `obs_element` (name/code/manager) and `governs_projects` | `::test_the_assignment_reports_the_element_and_the_projects_it_governs` and `::test_an_ancestors_row_does_not_reach_a_child_element` - the exact-element boundary is D-49, because both sentences speak of "the OBS element/responsible manager you selected" (p. 60) and an assignment that "includes a WBS element's responsible OBS" (eng p. 487), never of a subtree |
| Enforcement without new wiring | `assigned_profile_ids(target, PROJECT_SCOPE, project_id, obs_id=)` unions the per-project row with the row of the project's own element (`obs_id_for_project`), and `effective_privileges`/`can` pass the element through; `privilege_gates.py:545` therefore gates on the element rows without a single changed call site | `::test_a_project_profile_is_keyed_on_the_obs_element` (grants `prj-alpha`, refuses `prj-beta`/`prj-loose`) and `::test_a_project_row_and_an_element_row_coexist` |
| The window's own rows | `user_directory.py`: `DirectoryUser.obs_project_profiles`, `UserDirectoryStore.obs_project_assignments`, and the two readers that used to mix the keys (`project_assignments`, `profile_assignment`) now state `obs_id = ''`, so an element row stops appearing as a project with no id. `administration_api.py` and `http/project_lifecycle_routes.py` carry `obs_id` from the PUT payload | the list/absence/`project_profiles == []` legs of `tests/test_user_directory_http.py::test_a_project_profile_keyed_on_an_obs_element_over_http`, and `::test_the_view_lists_the_element_rows_of_the_project_access_tab` |
| Removing one row leaves the other | `unassign_project_profile(actor, target, *, project_id="", obs_id="")` mirrors the key rule | `::test_removing_one_element_leaves_the_other` |
| p. 78's Note, kept | "A user is not required to have a profile for every OBS element. However, unless a user's global profile is Admin Superuser, a user cannot access project information without a project profile." - element rows are additive and an Admin Superuser still needs none | `::test_an_admin_superuser_needs_no_project_profile` |
| D-48 survives the new key | applying Project Superuser **through an element** is still an Admin-Superuser act; the key changed, the actor rule did not | `::test_applying_project_superuser_through_an_element_follows_d48` (ordinary administrator refused, a non-owner Admin Superuser succeeds) |
| D-44, the owner invariant | no element ceiling subtracts anything from the owner, and the owner's own row is still untouchable from this window | `::test_the_owner_is_not_restricted_by_an_element_ceiling` (`GLOBAL_ADMIN_PROTECTED` on the owner leg) |
| p. 60's privilege half, unchanged | the Professional-database sentence ("Any user with the Add/Edit/Delete Users privilege can apply the Project Superuser profile") stays resolved by D-48; this pass did not touch it | `test_security_profiles_v26.py::test_assigning_a_superuser_profile_is_an_admin_superuser_act` still green in the batch below |

| Check | Result |
| --- | --- |
| New suite | `tests/test_obs_project_profiles_v26.py` (13 scenarios): **13 passed in 3.32s** |
| Regression batch 1 | `test_obs_project_profiles_v26`, `test_security_profiles_v26`, `test_admin_superuser_maintenance_v26`, `test_user_directory_v26`, `test_security_profiles_http`, `test_privilege_gates_v26`, `test_p6_obs_repository`, `test_p6_obs_http_routes`: **182 passed in 142.29s**, 0 failed |
| Regression batch 2 | `test_user_directory_http` (8, including the new scenario), `test_privilege_gates_http`, `test_administration_production_composition`, `test_postgres_administration_store`, `test_security_hardening`: **45 passed, 2 failed in 236.32s** |
| The two failures are not this unit's | Both sit in `test_postgres_administration_store.py` (`::test_update_currency_rekeys_the_preferences_alongside_the_row`, `::test_write_preferences_sends_the_tab_as_one_json_cell`) and both fail on a **preferences** parameter index: `assert rekey_params[16] == 0` now receives the `general_settings` JSON cell. That column comes from the uncommitted §4 work of the Preferences line in this same working tree (`administration_persistence.py`, `administration_application.py`, `p6_general_settings.py`), which this unit never stages, edits or reverts. The suites that touch a file this unit changed are all green |
| Falsifications | four, all red: element row ignored in `assigned_profile_ids` (1 failed), `obs_id` dropped from the written key (1 failed), element existence never checked (1 failed), `assignments()` no longer separating element rows (1 failed). After restore the file measured byte-identical (sha256) |
| Scope kept | the five protected files untouched (`git status` shows no `apps/web/**` change); no merge, no push, no deploy, no new branch or Issue; the §4 General-tab files are handed back to the Preferences line still uncommitted |
| Open halves this row cannot close | (1) the element rows render with an **empty project label** until the protected `apps/web/src/workspace-administration.ts:1736-1747` parser reads `obs_id` and lists the element name, which needs an owner instruction; (2) no functional Preview evidence yet, because the branch is unmerged and Preview runs `main`; (3) the p. 78 "not required for every element" freedom is proven at the service layer, not in the dialog, for the same protected-file reason |

### 8.8 2026-12-06 §9 Resource Security enforced on the resource dictionary

The Users window had already been made to hold the resource grant: `user_directory_extras`
carries `resource_all_access` and `resource_nodes`, the node list is capped at
`RESOURCE_NODE_MAX = 5` exactly as p. 59 describes, and both fields round-trip through the
Administration API and the dialog. What nothing did was **read** them. `p6_resource_master_api`
checked the scope and `Permission.PROJECT_READ` and returned the whole dictionary to every
account, so p. 58's sentence - "Resource security allows the administrator to restrict a
user's resource access. By default, new users do not have access to resources." - was a
checkbox value rather than an access rule, and the Roy Li example on p. 80 ("Roy cannot see
any resources in the Resource Administration page") was not reproducible in CUBI at all.
`78bbdc265` on `feat/eng-admin-module-access-enterprise` (unmerged, no push, no merge, no
deploy) makes the stored fact decide what a reader receives.

Chapter 9 is not one of the 30 Chapter 12 rows in §5 - the row set runs from `Configuring
Consent Notices` to `Set global summarization options` and contains no resource-access row -
so this pass moves **no verdict**. Its connection to this ledger is the §6 correction note
that already records the tab shape ("resource access carried by the *All Resource Access*
checkbox (G57530-01 pp.59, 73-76)", the finding that settled D-11): the checkbox is now
enforced as well as stored. Rows 23 and 24 keep `PARTIAL → PARTIAL`.

| What | Where | Evidence |
| --- | --- | --- |
| p. 58's default is a rule | `resource_security.py:resolve_resource_access` returns `MODE_NONE` when the box is clear and no node is stored, exactly as `create_user` stores a new account; the dictionary then answers empty and a direct read answers absent | `tests/test_resource_security_v26.py::test_a_new_account_has_no_access_to_resources` (list empty, `get` returns `None`), plus the p. 83 reading in the same scenario's docstring |
| p. 59's checkbox | `MODE_ALL` - "To enable access to all resources, mark the All Resource Access checkbox" | `::test_the_same_account_sees_everything_once_the_box_is_marked` |
| The node list reaches its subtree | `subtree_ids` walks `(resource_id, parent_resource_id)` parents-before-children over the live `p6_resource_master` rows, so "the root node and all of its children" (p. 79) is the grant, and a node's **parent** stays invisible because p. 81 says "access only to those resource nodes and all of their children" | `::test_an_assigned_node_grants_its_whole_subtree`, `::test_two_assigned_nodes_are_the_union_of_their_subtrees` (union of two roots, parent excluded), `::test_a_child_of_a_restricted_parent_is_still_hidden_when_unassigned`, `::test_subtree_ids_follows_parents_before_children_and_survives_a_cycle` |
| p. 67 outranks the settings | the Admin Superuser test comes before the stored row: "An Admin superuser always has access to all resources. If resource security is enabled, resource access settings will be ignored" | `::test_an_admin_superuser_ignores_the_stored_resource_settings` - including the narrowed case, where a node list that names one real branch still cannot shrink a superuser |
| D-44, the owner invariant | `actor_is_platform_owner` short-circuits to unrestricted before anything stored is consulted, so no combination of checkbox, node list or profile can subtract the owner's access | `::test_the_platform_owner_is_never_restricted_by_resource_security` (the account is deliberately stored with a one-node grant, and the owner still reads all four rows) |
| The deleted node (p. 79) | an assigned node that no longer resolves contributes nothing, so the grant collapses to `MODE_NONE` with reason `assigned-nodes-deleted` rather than to everything | `::test_an_assigned_node_that_no_longer_exists_leaves_no_access` |
| The write half of p. 81 | `P6ResourceAPI.get` returns `None` for a hidden id and `update`/`delete` raise `RESOURCE_NOT_FOUND`, the same answer a missing row gives, so the dictionary cannot be probed for ids that exist but are not displayed | `::test_a_resource_outside_the_grant_cannot_be_read_patched_or_deleted` (and the reachable row is still readable at the end of the same scenario) |
| p. 79's privilege sentence, with p. 81 | `create` refuses a No Resources account with `AuthorizationError("RESOURCE_SECURITY_NO_ACCESS")` - "If a user has no resources access, all global resource-related privileges are ignored", "If you have no resource access, you cannot import new resources" - while an account with a grant may add, and p. 81's placement sentence ("new resources are imported under your root nodes") has no CUBI importer to apply it to | `::test_a_no_access_account_cannot_add_a_resource` (refusal, no row written, then the granted account adds under its own branch and sees it) |
| The Resource Assignments carve-out (p. 81) | the filter lives only in `P6ResourceAPI`, which is the dictionary; the assignment, capacity, rate, spread, expense, period and role surfaces are untouched, because "In the Resource Assignments View you still have access to all current project resources even if they are not under your root nodes" and p. 80's second Roy sentence says the same | stated in the `P6ResourceAPI` class docstring and the module docstring with both quotations; the untouched suites that drive those surfaces are all green in the batches below, which is the assertion that nothing was filtered by accident |
| Where it is applied | `P6ResourceAPI.resource_security` is an **optional** field and `_access` returns `None` when unwired, so a constructed-but-unwired API keeps the shipped behaviour; the composition supplies the resolver at all four `P6ResourceAPI` sites (`preview/runtime.py` x3, `deployment/production_runtime.py`, postgres dialect) over the same connection the Administration window writes, following the `*_policy_from_store` pattern | `::test_unwired_api_keeps_the_shipped_behaviour` (same connection, two APIs, opposite answers), and `tests/test_resource_production_composition.py` + `tests/test_preview_runtime.py` green with the wiring in place |
| The grant over HTTP, in status codes | the live route surface (`/api/projects/<p>/p6/resources`) through `ProjectLifecycleHttpRoutes` | `::test_the_http_dictionary_only_returns_the_visible_branch` (200 with one row, 404 on the hidden id, 404 on the hidden PATCH/DELETE) and `::test_the_http_dictionary_refuses_an_add_for_a_no_access_account` (403, `code == RESOURCE_SECURITY_NO_ACCESS`, nothing written) |
| The order the Help sets, proved on the workspace path | `tests/test_privilege_gates_http.py::test_a_profile_grants_exactly_the_box_it_marks` now shows the chapter 9 precondition before the privilege does its work: with the box clear the granted `global.add_resources` command answers `RESOURCE_SECURITY_NO_ACCESS`, and marking All Resource Access through the Users window is what lets the same command run | 8 passed in the suite after the change; the roles half of the same scenario still refuses `global.add_edit_delete_roles`, which is what the row-by-row claim was ever about |
| A database the window has never used | an account with no `user_directory_extras` row reads as `MODE_UNCONFIGURED` (privilege layer alone) and a connection with neither table raises nothing | `::test_an_account_the_window_has_never_written_is_left_to_the_privileges`, `::test_a_database_without_the_directory_tables_raises_nothing` |

Two divergences are recorded rather than hidden, both in `resource_security.py`'s module
docstring. (1) **Timing.** p. 81 says "Resource security settings are honored the next time
the user logs in" and p. 83 repeats it; CUBI has no server-side session cache to invalidate,
so the resolver reads the stored row per request and a change applies immediately. The Help's
sentence describes P6's client-side cache, not a rule an administrator would want delayed.
(2) **The absent row.** p. 58 makes No Resources the default for a user the administrator
created, and every account created through Add gets exactly that row; an account with no row
predates the window, so refusing it would lock a database out of its own resource dictionary.
It reads as unconfigured - the same legacy bridge `privilege_gates.evaluate_module_gate` uses
when it has no stored row. Both are D-51.

| Check | Result |
| --- | --- |
| New suite | `tests/test_resource_security_v26.py` (16 scenarios): **16 passed in 2.92s** |
| Resource surfaces | `test_p6_resource_master_api`, `test_p6_resource_write_api`, `test_p6_resource_read_api`, `test_p6_resource_http_routes`: **38 passed in 3.48s** |
| Security/user batch (8 suites) | `test_obs_project_profiles_v26`, `test_security_profiles_v26`, `test_security_profiles_http`, `test_user_directory_v26`, `test_user_directory_http`, `test_privilege_gates_v26`, `test_privilege_gates_http`, `test_admin_superuser_maintenance_v26`: **171 passed, 1 failed in 237.89s**, then **8 passed in 79.84s** for that suite after the scenario was made honest |
| The one failure was this unit's, and it was real | `test_privilege_gates_http.py::test_a_profile_grants_exactly_the_box_it_marks` asserted that ticking `global.add_resources` (p. 62) is enough to add a resource. Chapter 9 says it is not: the account was created through Add, so it holds p. 58's default, and the POST came back 403 `RESOURCE_SECURITY_NO_ACCESS`. The assertion was not relaxed - the scenario now proves the order (privilege granted, still refused, All Resource Access marked, command runs) and keeps every earlier assertion, including the roles refusal and the audit rows |
| Runtime and composition | `test_admin_categories_v26`, `test_reference_api`, `test_resource_production_composition`: **25 passed in 114.74s**; `test_preview_runtime`: **27 passed in 306.57s** |
| Administration store batch | `test_postgres_administration_store`, `test_administration_production_composition`, `test_security_hardening`: **2 failed, 29 passed in 3.99s** - and both failures are the ones this line already reports: `assert params[16] == 1` receives the `general_settings` JSON cell, because the uncommitted §4 Preferences work in this same working tree appended a column. Neither file is staged, edited or reverted by this unit, and the previous unit recorded the identical pair |
| Falsifications | seven, all red: default flipped to All Resources (1 failed), subtree closure replaced by exact-node matching (1 failed, 2 passed), the Admin Superuser exemption removed (1 failed, 5 passed), the D-44 owner exemption removed (1 failed, 6 passed), the `list` filter disabled (1 failed), the `get` visibility check disabled (1 failed), the `create` refusal disabled (1 failed, 11 passed). Both source files measured byte-identical (sha256) after restore |
| Scope kept | the five protected files untouched (`git status` shows no `apps/web/**` change); no merge, no push, no deploy, no new branch or Issue; the §4 General-tab files of the Preferences line are handed back still uncommitted and unstaged, and the two `test_postgres_administration_store.py` failures that line causes are reported, not patched |
| Open halves this row cannot close | (1) no functional Preview evidence, because the branch is unmerged and Preview runs `main`; (2) the node **picker** on the Global Access tab is the protected `apps/web/src/workspace-administration.ts` half - the storage cap, the API and now the enforcement exist, the dialog's five-node chooser still has to be named by an owner instruction; (3) p. 81's import placement sentence has no CUBI resource importer to carry it |

### 8.9 2026-12-06 §8 Project Access rows (ledger rows 23/24)

`58ca30aeb` gave the project profile the key the guide uses and `78bbdc265` made the
resource grant real, but the Project Access tab still had no answer to give: writing a
row was possible, reading the tab was not. The only shape the window could get was
`user_security_view`'s `obs_project_profiles`, two ids per row plus `governs_projects`
truncated to 50, so nothing carried the responsible manager p. 75 labels the row with,
nothing carried the profile's name or its kind, and nothing stated the access conclusion
p. 78 makes. `80fd73c83` on `feat/eng-admin-module-access-enterprise` (unmerged, no push,
no merge, no deploy) returns the tab as the guide describes it, and says what CUBI cannot
show while the display half stays protected.

Rows 23 and 24 keep `PARTIAL → PARTIAL`. The tab is now complete on the server, which is
half of what those rows hold open, and the other half is unchanged: the rows are printed
by `apps/web/src/workspace-administration.ts` (protected), and no functional Preview
evidence exists while the branch is unmerged and Preview runs `main`.

| What | Where | Evidence |
| --- | --- | --- |
| The row is the element, not the project | `SecurityProfileService.project_access` reads `obs_assignments` (the `(user, obs_id, profile_id)` rows of `58ca30aeb`) and emits one row per element, each carrying `page = 75`, exactly as p. 59 step 5 and p. 75 step 4 describe Assign/Remove on a manager | `tests/test_project_access_tab_v26.py::test_a_row_is_the_element_its_manager_and_its_profile`, `::test_two_elements_are_two_rows_each_with_its_own_profile` |
| The row is labelled by its responsible manager | the element's `manager_user_id` is resolved through `SecurityProfileStore.account_names`, which reads `identity_users.display_name`; `obs_responsible_manager` on the project is a stored **label** (`application/project_lifecycle.py:217`, `normalize_project_obs_responsible_manager`) and is never used as the key | `::test_the_manager_is_the_element_reference_not_the_project_label` - the project is deliberately stamped with a different free-text manager and the row still names the element's account, falsified by F4 |
| The row's width is the projects that name the element | `project_records` groups `(project_id, name, obs_id)` on the element id, so p. 60's "apply only to those elements of the EPS that are assigned to the OBS element/responsible manager you selected" is visible as names, not as a count; D-49's exact-element boundary is inherited, not restated | `::test_the_row_carries_the_projects_the_element_governs_by_name`, `::test_an_ancestors_row_governs_its_own_element_only`, `::test_a_projectless_tenant_reports_no_accessible_projects_but_keeps_rows` |
| p. 78's Note is an answer, not an inference | `access` carries `mode`/`reason`/`help_page`/`decision`: `no-project-profile` when no row exists ("a user cannot access project information without a project profile"), `project-profiles` when a row exists, `all-projects` + `admin-superuser` for the profile p. 61 describes ("complete access to all global information and all projects") | `::test_no_row_means_no_project_information`, `::test_an_admin_superuser_needs_no_row_at_all`; the conclusion tracks the gate because it is computed from the same `assigned_profile_ids` the gate calls |
| The owner stays outside the ceiling (D-44) | `is_platform_owner` short-circuits to `all-projects` with `decision = "D-44"` and `help_page = 0`: no page of the guide states the owner exemption, so the conclusion cites the decision rather than inventing a citation | `::test_the_owner_is_not_restricted_by_a_missing_row` (the owner is compared against an account that does hold a partial row, so the assertion is a difference and not a tautology) |
| The Assign button knows what it has not used | `elements_without_a_row` is the element list minus the held ids, which is p. 78's first sentence ("A user is not required to have a profile for every OBS element") read as the dialog of p. 77 step 4 | `::test_the_assign_list_offers_the_elements_without_a_row`, falsified by F2 (returning the whole structure) |
| CUBI's narrower grants stay visible | the per-project rows of the same table are returned beside the element rows in `project_rows` rather than merged into them, because `assigned_profile_ids` already unions both key shapes and hiding one would make the tab disagree with the gate | `::test_cubis_per_project_rows_are_listed_beside_the_element_rows` |
| Project Superuser is recognisable on the row | `profile.is_project_superuser` marks the p. 73 Tip row ("assign a user to a project's root OBS element and then apply the Project Superuser profile to the project/OBS assignment"); ordinary matrices report `is_builtin = false`, since only the two Superuser profiles are locked (p. 61) | `::test_a_project_superuser_row_is_recognised_as_such` |
| The tab over HTTP | `AdministrationAPI.user_project_access` (authorised `PROJECT_READ`, like the rest of the window's reads, while writes keep p. 63's `Add/Edit/Delete Users` gate) behind `GET {ADMIN}/users/<id>/project-access` | `tests/test_user_directory_http.py::test_the_project_access_tab_reads_back_over_http` over the shipped preview composition: element through `/p6/obs-nodes`, project created naming it, assignment, the row, the Admin Superuser widening, Remove, the `USER_NOT_FOUND` 404 for an unknown account, and both accounts deleted with the list confirmed empty |

Three divergences are recorded rather than hidden, and all three are D-52. (1) **A row
whose element was deleted.** pp. 59/75/77 never say what the tab shows then; CUBI reports
the row as stored, flags `element_missing`, and keeps the projects that still name the id
- because `projects_at_obs`, and therefore the gate, grants exactly that, and an
informational tab that hid them would promise less access than the runtime enforces.
`::test_a_row_outlives_a_deleted_element_and_is_flagged` asserts both the flag and the
agreement with `can()`, plus that Remove still acts on the stale key. (2) **The manager's
name** is read from `identity_users`, a table the security store does not own, through
`_optional_rows`, so a deployment without it prints the id it is keyed on instead of
failing; that is the same reading the Accounts list already does. (3) **The two OBS
columns on a project.** `obs_id` is the reference and `obs_responsible_manager` is a label
that predates it; the tab uses the first and this is the row where a future EPS/activity
-code pass must keep doing so, because p. 84 derives "the EPS-level activity codes that a
user has access to" from this same project access.

| Check | Result |
| --- | --- |
| New suite | `tests/test_project_access_tab_v26.py` (15 scenarios, each quoting its page): **15 passed in 7.27s** |
| Users window over HTTP | `test_user_directory_http.py` (9 scenarios, including the new tab leg): **9 passed in 124.71s** |
| Security/users batch (6 suites) | `test_project_access_tab_v26`, `test_obs_project_profiles_v26`, `test_security_profiles_v26`, `test_security_profiles_http`, `test_user_directory_v26`, `test_user_directory_http`: **91 passed in 170.35s** |
| Gates, resource security, OBS batch (6 suites) | `test_privilege_gates_http`, `test_resource_security_v26`, `test_admin_superuser_maintenance_v26`, `test_security_hardening`, `test_p6_obs_http_routes`, `test_p6_obs_repository`: **71 passed in 128.73s** |
| Administration store batch | `test_postgres_administration_store`, `test_p6_resource_http_routes`, `test_p6_resource_master_api`: **2 failed, 41 passed in 8.44s** - both failures are the pair the previous two units already reported: `assert params[16] == 1` receives the `general_settings` JSON cell, because the uncommitted §4 Preferences files in this same working tree appended a column. Neither file is staged, edited or reverted here |
| Post-refactor re-run | `test_obs_project_profiles_v26`, `test_security_profiles_v26`, `test_resource_security_v26`: **56 passed in 8.08s** after `project_access` was cleaned up (elements resolved once, `decision` added, conclusion keyed on assignments) |
| Falsifications | five, all red: the Admin Superuser exception removed → `test_an_admin_superuser_needs_no_row_at_all`; the Assign complement ignored → `test_the_assign_list_offers_the_elements_without_a_row`; the conclusion derived from resolved projects instead of assignments → 2 failed; the manager taken from the project's free-text label → `test_the_manager_is_the_element_reference_not_the_project_label`; the element scoping dropped → 6 failed. `security_profiles.py` measured byte-identical after every restore (sha256 `4be861d73a0c8077`) |
| Scope kept | no protected file in the commit (`git diff --name-only HEAD~1 HEAD` returns three `src/construction_pm` files and two `tests/` files); no merge, no push, no deploy, no new branch or Issue; the §4 Preferences files are handed back unstaged and unmodified |
| Open halves this row cannot close | (1) the **display** of the tab is `apps/web/src/workspace-administration.ts` (protected) - the row set, the manager column and the Assign dialog all need an explicit owner instruction before they can be built; (2) no functional Preview evidence until the branch merges; (3) p. 84's consequence - EPS-level activity codes following project access - is not implemented, so the tab currently describes an access rule that the EPS/activity-code read paths do not yet consult |

### 8.10 2026-12-06 §10 chapter 10 makes a read follow that access (ledger rows 23/24)

§8.9 closed with a stated defect: "the tab currently describes an access rule that the
EPS/activity-code read paths do not yet consult". Chapter 10 is the only place the guide
makes a *read* depend on the profiles - G57530-01 p. 84, "The EPS-level activity codes
that a user has access to is based on their project access", with step 3 of the same page,
"Assign a project profile to the user. The project profile determines the privileges for
all aspects of a project", committed word for word at G57535-02 p. 503. Until `79353b4a2`
the enforcement path was mutation-only (`_check_privilege_gate` handled POST/PUT/PATCH/
DELETE), so any session that passed the coarse role policy read the entire activity-code
dictionary and the code-value assignments of a project its profiles never covered. The
commit puts p. 84 on the read path, through the same rows the Project Access tab lists.

Rows 23 and 24 keep `PARTIAL → PARTIAL`. The read rule is now enforced, which was the open
half §8.9 named, and the two halves that keep those rows short are unchanged: the tab and
the matrix are rendered by protected `apps/web/src/workspace-administration.ts`, and no
functional Preview evidence exists while `79353b4a2` (and `80fd73c83`) stay unmerged.

| What | Where | Evidence |
| --- | --- | --- |
| Only the read chapter 10 names is governed | `project_access_route` returns a rule for `GET /api/projects/<id>/p6/codes[/<code_id>]` and `/p6/code-assignments` and `None` for everything else; `GATE_RULES` stays mutation-only and its module docstring now records chapter 10 as the one exception the guide itself creates | `tests/test_privilege_gates_v26.py::test_chapter_10_governs_the_code_reads_and_nothing_else` - eleven route shapes: the two governed GETs, the roles/activities/WBS/project GETs that must stay free, and every mutation verb |
| The citation is checked against the committed text | `PROJECT_ACCESS_HELP_PAGE = 84`, `PROJECT_ACCESS_V26_PAGE = 503`, asserted against the pages of the repo-committed engineering help rather than against a remembered number | `::test_the_read_gate_cites_the_pages_that_actually_carry_the_rule` - p. 503 carries the rule, p. 523 the dictionary as a read ("The list includes the EPS levels the user has access to use"), p. 534 the rows arriving through the Project Access list ("Assign: Assigns the selected OBS element to the Project Access list") |
| The tab and the gate give one answer | `SecurityProfileService.project_access_for(target, project_id)` is computed through the same `assigned_profile_ids(target, PROJECT_SCOPE, project_id)` call `can()` makes, so a page and a refusal cannot drift apart; `has_assigned_profiles` tells a stored row from no row | `tests/test_project_access_tab_v26.py::test_the_per_project_answer_agrees_with_the_tabs_summary` - the granted set equals `access.accessible_projects`, the granted row carries the same `reason`/`help_page`/`profile_ids`, and the three refusals are strictly equal to the refusal dict |
| Chapter 8's precedence is reused, not re-invented | `evaluate_project_access_gate`: no profile store → the coarse answer stands; an account the window never assigned → `legacy-profile-bridge`, the same rollout bridge chapter 8 ships, which disappears with the first row; otherwise the matrix answers | `::test_the_read_gate_keeps_the_precedence_chapter_8_sets`; `tests/test_project_access_tab_v26.py::test_an_account_the_window_never_touched_has_no_rows_to_answer`; over HTTP the never-assigned demo identity still reads 200 with no matrix label |
| pp. 61/78 and D-44 decide the three widenings | Admin Superuser → `all-projects`/`admin-superuser` with `help_page = 78`; the platform owner → `decision = "D-44"`, `help_page = 0` (no page states it); a project row is enough, a row for another element is not (D-49's exact-element boundary) | `::test_an_admin_superuser_is_granted_every_project_without_a_row`, `::test_the_owner_is_granted_a_project_no_row_covers` (whole dict compared), `::test_a_project_row_is_enough_and_a_row_for_another_element_is_not` |
| The refusal reaches the shipped runtime | `_check_project_access_gate` runs after the mutation gate in `http/project_lifecycle_routes.py`, reports **only** a matrix refusal (`no-assigned-row`), reuses `PRIVILEGE_DENIED`/`error.privilege.denied` rather than inventing a contract code the web layer does not map, and writes a `project.access.denied` audit row | `tests/test_privilege_gates_v26.py::test_the_read_denial_names_the_rule_and_where_it_comes_from` (privilege `project.access`, label "Project access (project profile)", pages 84/503); `tests/test_privilege_gates_http.py::test_the_activity_code_dictionary_follows_project_access` over `open_preview_runtime`: 403 on both namespaces plus two `project.access.denied` audit rows, a project row grants 200, an element row on `obs-gate-codes` closes PROJECT again, a new project naming that element reads 200 while PROJECT stays refused, an Admin Superuser global row reads 200, the owner session reads 200, and every row, profile and account created is deleted with the user and profile baselines asserted |

Three choices are recorded rather than hidden. (1) **Nothing outside the namespace moved.**
pp. 70-71 own the code *writes* and chapter 8 owns the other commands, so a GET on roles,
activities or the project itself answers exactly as it did before `79353b4a2`; the gate only
ever narrows the two code reads. (2) **A never-assigned account keeps its old answer.** The
guide describes a product where the matrix is always present, and CUBI has accounts created
before it was; the bridge is the same one chapter 8 ships, is asserted by name in the tests,
and vanishes with the first profile row. (3) **The refusal is the existing privilege code.**
`privilege_denied` plus `denial_detail` means the client contract did not change and the
matrix label is the only new thing a caller sees.

Two halves of chapter 10 have no CUBI surface, and both are recorded as silences instead of
approximated. (a) **There is no EPS-level code dictionary to list.** p. 523 describes one
("Activity Code: Lists EPS-level activity codes. The list includes the EPS levels the user
has access to use"), and CUBI's `p6_code_definition.scope_kind` will accept `"EPS"`, but
nothing in the repository produces or consumes an EPS-scoped code - the dictionary is
project-scoped - and the natural implementation file, `src/construction_pm/p6_code_api.py`,
is held by the Preferences line's uncommitted §4 work (still `M` in `git status`). The gate
therefore guards the project-scoped reads that do exist. (b) **"Secure" codes do not exist
here.** p. 84: "Only users with the appropriate combination of secure code and global EPS-level
activity code privileges can add, edit, delete, view, and assign "secure" EPS-level
activity codes and values", with the glossary entry "Secure code" at G57535-02 p. 731. No CUBI code
row carries a secure flag - the string reaches only `security_privileges.py` - so the
sentence has nothing to attach to, and no flag was invented to satisfy it. p. 84's last
sentence, "Activity access is based on the OBS security settings", belongs to the activity
read path and is the next step on this line.

| Check | Result |
| --- | --- |
| New scenarios | ten tests over three files: 4 in `tests/test_privilege_gates_v26.py` (the route test parametrized over 11 shapes), 5 in `tests/test_project_access_tab_v26.py`, 1 runtime scenario in `tests/test_privilege_gates_http.py` |
| Gates, profiles, code batch (9 suites) | `test_privilege_gates_v26`, `test_obs_project_profiles_v26`, `test_project_access_tab_v26`, `test_admin_superuser_maintenance_v26`, `test_administration_api`, `test_p6_code_api`, `test_p6_code_repository`, `test_p6_code_reference`, `test_p6_code_assignment_repository`: **174 passed in 82.69s** |
| Project/OBS route suites | `test_project_lifecycle_http_routes`, `test_p6_obs_http_routes`: **124 passed in 3.37s** - the file that carries the new call site |
| Runtime HTTP security pair | `test_privilege_gates_http`, `test_user_directory_http`: **18 passed in 192.00s**, serialized as a background task and read back from its output file |
| Final domain re-run | `test_privilege_gates_v26`, `test_project_access_tab_v26`, `test_obs_project_profiles_v26`: **126 passed in 9.37s** |
| Falsifications | six, all red: the GET filter removed so the route matcher answers nothing (4 failed), the legacy bridge dropped (1 failed), the namespace widened past `codes`/`code-assignments` (2 failed), the Admin Superuser exception lost (1 failed), the call-site wiring inverted so the refusal never returns (1 failed, 13.13s), the grant made unconditional (2 failed). All four source files measured byte-identical after every restore; at `79353b4a2` they hash to `security_profiles.py 17289d468a3e`, `privilege_gates.py ac0c06bff49e`, `administration_api.py 7119c5664b9a`, `project_lifecycle_routes.py bfa304973698` |
| Scope kept | seven files in `79353b4a2` (four `src/construction_pm`, three `tests/`, +705/−7), no protected file, no merge, no push, no deploy, no new branch or Issue; the §4 Preferences files (`administration_application.py`, `administration_persistence.py`, `p6_code_api.py`, `p6_data_limits.py`, `tracking_read_model.py`, `tests/test_tracking_read_model.py` and untracked `p6_general_settings.py`) are handed back unmodified and unstaged; the two `test_postgres_administration_store.py` failures that line causes were neither run nor patched |
| Open halves this row cannot close | (1) no functional Preview evidence while the branch is unmerged and Preview runs `main`; (2) the EPS-scoped dictionary and the Secure-code sentence above, both blocked on a surface CUBI does not have and on a file the Preferences line holds; (3) p. 84's closing sentence - "Activity access is based on the OBS security settings" - still has to be carried onto the activity read path |

### 8.11 2026-12-06 §8 the Users window renders the tab and the picker (ledger rows 23/24)

The owner lifted the protection on `apps/web/src/workspace-administration.ts` on
2026-12-06, which is the first of the two halves §8.10 recorded as open: rows 23/24 were
short partly because "the tab and the matrix are rendered by protected
`apps/web/src/workspace-administration.ts`". `43fecd467` puts both surfaces on the branch -
the **Project Access** tab of the Users window and the resource-mode picker - against the
same server answers `80fd73c83` and `79353b4a2` already ship, so no route, contract code or
schema changed here.

Rows 23 and 24 keep `PARTIAL → PARTIAL`, and for exactly one reason now: **no functional
Preview evidence exists while the branch is unmerged** and the official Preview runs `main`.
The rendering half is no longer a reason. Nothing moved because of the owner's own account -
that is the invariant D-54, and the row that documents this unit asserts it in the panel
itself rather than in a verdict cell.

| What | Where | Evidence |
| --- | --- | --- |
| The tab shows the rows the guide's Assign step manages | `renderUsers` renders `data-admin-access-table` from `GET users/<id>/project-access` (`projectAccessPath` / `parseUserProjectAccess`, fail-closed on a foreign contract with `INVALID_PROJECT_ACCESS`): one row per OBS element with its responsible manager, its project profile, the projects that element names, and the row's own citation (p. 75) | `apps/web/src/workspace-administration.test.ts::the Project Access tab parses the stored rows and fails closed`, `::the Project Access tab renders the rows and their two commands` |
| The tab states the access rule, with the page that decides it | `projectAccessSummary` returns the sentence and the citation: p. 60 for assigned rows, p. 78 for the Admin Superuser case and for p. 78's Note ("unless a user's global profile is Admin Superuser, a user cannot access project information without a project profile"), and `(D-44)` with no page for the owner, because no page states it | `::the summary sentence cites the page that decides it, or a decision id`; `::an account with no row is told what p. 78 makes of it`; `::an Admin Superuser is told the resource settings are ignored (p. 79)` |
| Assign and Remove are the tab's only two commands | `assignUserProfile` gained `obsId`, sent as `obs_id`, because `assign_user_profile` accepts exactly one of `project_id` and `obs_id` (pp. 60, 77); the Assign panel lists `elements_without_a_row` - p. 78: "A user is not required to have a profile for every OBS element" - and every element already holding a row is absent from it | `::Assign writes the element row and Remove takes it off again` (the PUT bodies, both directions, plus the `OBS_ELEMENT_NOT_FOUND` refusal) |
| The owner's row is exempt in the window, not just in the gate | `selected.isProtected` renders `data-admin-access-owner` and `data-admin-resource-owner` and no table, no Assign button and no Remove control at all; the exemption comes from `access.reason = "platform-owner"` on the server answer, and the profile/section that would restrict it is shown as inert rather than applied | `::the owner account shows the exemption instead of controls (D-44)` |
| Resource Access offers p. 79's three modes, not a free-text field | `resourceModeOf` reads the stored pair, `UserDraft.resourceMode` holds the screen the operator is on, and the third mode opens the hierarchy before any node is ticked; the tree is `resourceNodeTree(loadResourceDictionary(...))` with each node labelled by the children a tick carries ("the user has access to the root node and all of its children") | `::the picker keeps p. 59's five nodes and p. 79's hierarchy`, `::the resource picker offers p. 79's three modes and the hierarchy behind one`, `::Resource nodes opens the picker before a node is ticked (p. 79)` |
| The five-node cap is refused in the panel | `toggleResourceNode(current, id, resource_node_max)` keeps the stored list and says why (p. 59, step 4: "select up to five resource nodes"), so the window never shows a state the store cannot hold; a node the dictionary no longer lists stays visible and ticked instead of being dropped by a save | `::a sixth resource node is refused in the panel before it can be saved`; the parent link the tree needs is parsed in `resource-dictionary.ts` and asserted in `resource-dictionary.test.ts::a missing or nullable parent reads as a root instead of a malformed record` |
| A window without the route still works | Every new read is optional: a foreign contract leaves the users list, the module boxes and the rest of the form untouched and names the code in the tab's notice | `::a directory without the tab still renders the users window` |

Two visible consequences are recorded rather than hidden. **(1)** The profile write from
this window now always carries `obs_id` - empty for a global row - because the client has one
function for both row kinds; the two existing assertions in
`workspace-administration.test.ts` that deep-equal the PUT body were updated to that shape,
and `assign_user_profile` already treats an empty `obs_id` as "not set" (the field arrived
with `80fd73c83`). **(2)** A stored node that is missing from the resource dictionary is
rendered as ticked with "not in the resource dictionary (p. 79)" instead of disappearing:
p. 79 says a deleted resource gives the user "no access to resources", which is the server's
answer, and a panel that silently dropped the id would be making that decision in the
browser.

| Check | Result |
| --- | --- |
| Web suites | `npx tsx --test src/workspace-administration.test.ts src/resource-dictionary.test.ts`: 72 passed (68 in the Users window, 4 in the resource dictionary) - 13 scenarios added (12 in the Users window, 1 in the resource dictionary), `npx tsc --noEmit` clean |
| Server suites (unchanged code, run as a guard) | test_administration_api, test_project_access_tab_v26, test_privilege_gates_v26: 117 passed in 58.19s |
| Falsifications | eight, all red, every file byte-identical after restore: the tab never reads the route (6 failed), the five-node cap removed (2), the owner offered the row controls (1), the modes read back wrong (3), the element id dropped from the write (1), a node without a known parent hidden (1), the owner answer citing a page (2), the parent link not parsed (3). At `43fecd467` the touched files hash to `workspace-administration.ts 03feda151b2f`, `resource-dictionary.ts ead4a46f6d13`, `workspace-administration.test.ts 520341384772`, `resource-dictionary.test.ts bfce01f1b58d` |
| Scope kept | four files, all under `apps/web/src`; no server file, no route, no contract version, no migration, no protected renderer outside the one the owner un-protected, no push, no merge, no deploy, no new branch or Issue; the Preferences line's uncommitted files (`p6_code_api.py`, `p6_data_limits.py`, `tracking_read_model.py`, `tests/test_tracking_read_model.py`) are left unstaged and untouched |
| Open halves this row cannot close | (1) functional Preview evidence for the tab and the picker, blocked on the merge; (2) the Permission Matrix tab of the same window still needs its own witness; (3) p. 84's closing sentence - "Activity access is based on the OBS security settings" - is still not on the activity read path |
### 8.12 2026-12-07 §8 the Permission Matrix is the policy's own witness (ledger rows 23/24)

§8.11 named the Permission Matrix tab as the second open half of the Users-window unit. The
tab itself already existed - `renderMatrix` in `apps/web/src/workspace-administration.ts` and
`GET .../administration/permission-matrix` - but nothing tied the table to the model that
enforces every API call, so a reader had to take the window's notice ("generated from the same
authorization policy... not a separate editable copy") on trust. `be1457d3d` on
`feat/eng-admin-module-access-enterprise` (unmerged, no push, no merge, no deploy) adds the
witness. It changes no production code: the matrix was already generated from
`default_role_permissions()`, and the unit proves that this is what reaches the screen.

Rows 23 and 24 keep `PARTIAL → PARTIAL`. The matrix is not a Chapter 12 row; this unit closes a
ledger *half*, and the only remaining reason for the two rows is the unmerged branch, because
functional Preview evidence still runs `main`. Nothing moved because the owner can reach the
surface - D-54's rule cuts both ways - and nothing moved because a test was added.

| What | Where | Evidence |
| --- | --- | --- |
| The columns are the policy, not a list beside it | `test_the_matrix_columns_are_exactly_the_engineering_policy_roles`: the served role list equals `sorted(default_role_permissions())` and equals `["planner", "project_admin", "viewer"]`; the permission list equals every `Permission` value | `tests/test_permission_matrix_authority_v26.py` |
| Every cell is the policy's answer | `test_every_cell_is_the_policy_grant` and `test_every_cell_is_the_answer_enforcement_gives` compare each rendered grant with `RoleBasedAuthorizationPolicy.is_allowed` for the same role and permission, so a matrix that drifted from enforcement would be red | the same file, against `default_project_policy()` |
| No Enterprise role is a column | `ENTERPRISE_ROLE_NAMES` (`enterprise_viewer`/`enterprise_user`/`enterprise_admin`) is asserted absent, because CUBI-ARCH-ROLE-001 gives Enterprise no role authority | the same file; decision D-56 |
| The owner's authority is the Engineering role union | `effective_project_roles({"global_admin"})` is `{global_admin, planner, project_admin}`, every `Permission` is allowed for that context, and `global_admin` is asserted *not* to be a matrix column - so the matrix can neither widen nor weaken D-44 | `test_the_owner_authority_is_the_engineering_roles_not_a_matrix_column` |
| The shipped endpoint serves that matrix | `GET /api/projects/preview-rps-01/administration/permission-matrix` over `open_preview_runtime` returns exactly the helper's dict | `test_the_shipped_endpoint_serves_that_matrix` |

| Check | Result |
| --- | --- |
| New suite | `tests/test_permission_matrix_authority_v26.py`: **5 passed in 16.75s** |
| Guards | `test_administration_api`, `test_administration_production_composition`: **6 passed in 45.61s** |
| Falsification | adding `enterprise_admin` to `default_role_permissions()` reddens `test_the_matrix_columns_are_exactly_the_engineering_policy_roles` (1 failed / 4 passed); `authorization.py` restored byte-identical at sha256 `ac9ec8977a53ad6034f259c4c78f2be52aad23de72d69e451187947b4643f220`, after which the suite is 5 passed again |
| Scope kept | one new test file; no production file, no web file, no protected Preferences file, no push, no merge, no deploy, no new branch or Issue. The web test file was deliberately not edited: the Preferences line holds `workspace-administration.ts` and its test dirty in this working tree, and two existing assertions already render the tab (`data-admin-matrix`, `data-admin-grant`) |

### 8.13 2026-12-07 §10 p. 84's closing sentence is a silence, not a missing gate (D-57)

§8.10 and §8.11 both carried p. 84's last sentence as the next step - "Activity access is based
on the OBS security settings" - and the temptation is to hang a project-access gate on the
activity reads to close it. Reading the sentence in its paragraph shows that would be invention,
not implementation. It is the closing clause of the *secure-code* bullet: "To assign and remove
EPS-level activity code values to/from an activity you have access to, you must have the project
security privilege to Add/Edit Activities Except Relationships **and access to the activity**.
Activity access is based on the OBS security settings." Both referents are absent from CUBI, and
measurably so, not by memory:

* no code row carries a **Secure** flag - the string exists only in `security_privileges.py` and
  in the reference glossary (G57535-02 p. 731), and `grep -rn -i "secure" src/construction_pm/p6_code_*.py`
  returns nothing;
* no activity or WBS row carries an **OBS binding** - `p6_obs_node` is a separate tree, and
  `grep -rn "obs" src/construction_pm/activity_master_repository.py` is empty, so "based on the
  OBS security settings" has nothing to evaluate at the activity.

A gate that answered "no access" from an empty input, or a secure checkbox invented to give the
sentence an object, would fake the parity this ledger exists to measure. `No code is written` for
the sentence; D-57 records the silence. The half of p. 84 CUBI *can* enforce - the activity-code
dictionary and the code-value assignments follow project access - keeps its gate at `79353b4a2`
(§8.10, D-53). This closes §8.11's third open half **as a record**, and no Chapter 12 verdict
moved: rows 23/24 stay PARTIAL for the merge reason alone.

| Check | Result |
| --- | --- |
| Evidence of absence | the two `grep` results above, plus G57530-01 p. 84's bullet and G57535-02 pp. 503/731; both commands re-run on `43fecd467` |
| Decision | D-57 in `docs/branding/design-system/11-decision-log.md` (commit `e5a3602d4` on `docs/cubi-global-design-identity-experience-system`) |
| Revisit condition | a secure-code flag on a code row, or an OBS-to-activity/WBS binding, actually ships; then the sentence gets its own gate and its own witness |

### 8.14 2026-12-07 the CUBI-ARCH-ROLE-001 inventory on this line (D-58)

The owner made [CUBI-ARCH-ROLE-001](../../architecture/CUBI_ARCH_ROLE_UNIFIED_ENGINEERING_ENTERPRISE_REPORTING.md)
the basis for this line: Engineering roles are the only permission authority, Enterprise is
reporting/view-only and may not build a second role system, and `global_admin` may not be
weakened. The inventory separates what the Administration line already does from what belongs to
the Enterprise line.

| Surface | State | Evidence |
| --- | --- | --- |
| Permission Matrix | aligned - generated from `default_role_permissions()`, no Enterprise column, owner through the role union | §8.12, D-56 |
| Security Profiles | aligned - the privilege catalogue is `security_privileges` (Engineering); profiles store grants over it | `security_profiles.py`, D-48 |
| Module Access | aligned - a sign-in gate over `engineering`/`enterprise` that grants no role | `security_privileges.MODULES`, D-50 |
| Admin Preferences | aligned - currency, unit, ceilings and time periods; no role vocabulary | rows 26-30, D-47 |
| Platform owner | aligned after `f44687155` - the two Enterprise preview gates no longer refuse a session that holds only `global_admin` | this row |
| Enterprise workbench | **inconsistent, not this line** - `ENTERPRISE_READ/WRITE/ADMIN_ROLES` plus `roles`/`grants` kinds carrying their own permission strings | `enterprise_workbench_http.py:39-45,53-54,282` |
| Enterprise dashboards | **inconsistent, not this line** - `ENTERPRISE_ROLES` and `enterprise_admin` share/administration checks | `enterprise_dashboard.py:14`; `enterprise_dashboard_application.py:1151` |
| Enterprise organization access | **inconsistent, not this line** - `TEAM_ROLES` and a `pro_monthly_active` + `enterprise_admin` entry rule | `enterprise_organization_access.py:10,95-97` |
| Preview persona | **inconsistent, not this line** - the Enterprise demo account is `project_admin` + `enterprise_admin` | `preview/storage.py:77-84` |

The one safe, evidence-backed fix on this pass is the owner non-regression: a session carrying
only `global_admin` was answered `ENTERPRISE_ACCESS_DENIED` by the workbench gate and
`ACCESS_DENIED`/`WRITE_DENIED` by the dashboard gate, even though the document gate already
admits `global_admin` to the Enterprise area. `f44687155` adds `PLATFORM_OWNER_ROLE` to those
sets and to `_require_enterprise`/`_is_admin`/`_can_view`, mirroring `enterprise_task_application`
which already did so. It does **not** remove the parallel vocabulary: CUBI-ARCH-ROLE-001 §5
orders inventory first and removal "only after dependency analysis and safe migration", those
files belong to the Enterprise line, and converting their writers to reporting-only is a product
step this line cannot slip in.

| Check | Result |
| --- | --- |
| Owner scenarios | `tests/test_enterprise_workbench_http.py::test_platform_owner_is_not_locked_out_of_the_workbench` (read 200 and team create 201 for a `global_admin`-only session) and `tests/test_enterprise_dashboard.py::test_platform_owner_is_not_locked_out_of_enterprise_dashboards` (create, list, and a tenant-b refusal that keeps the owner tenant-bound) |
| Batch | seven suites - `test_enterprise_task_application`, `test_enterprise_organization_access`, `test_enterprise_identity`, `test_enterprise_dashboard_repository`, `test_enterprise_workbench_http`, `test_enterprise_dashboard`, `test_permission_matrix_authority_v26`: **115 passed, 15 subtests passed in 11.82s** |
| Falsifications | removing the owner from the workbench sets reddens the workbench scenario; removing the dashboard bypass reddens the dashboard scenario. Both sources restored byte-identical to `c38fa5b586a7c1050792fe687b8f20b3ac08247baf23f8baed9aa029337e011b` and `dcea0d8feaeb26655f9e3789edf07ade336d6f3c55f5bad118f9435346d50690` |
| Scope kept | two Enterprise source files and their two tests; no Administration file, no protected Preferences file, no web file, no push, no merge, no deploy, no new branch or Issue. No Enterprise writer was converted and no Help verdict moved; rows 23/24 stay PARTIAL for the merge reason alone |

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

## 11. 2026-12-05 WS-2 correction record

| Item | Value |
| --- | --- |
| Why this pass exists | `origin/main` advanced from `c8e0ef1a3` to `462856311` (#2265-#2267, #2277, #2279, #2280, #2281, #2283, #2284 merged). Ten of the 25 Chapter 12 rows and one Chapter 2 row cited anchors, disabled menu rows or "does not exist" claims that main contradicts. The audit's own §4 asked for the re-anchor pass; this is it. |
| Branch state | head before this pass `ddc076d80` (the coordinator's clean rebase of `6998d363e`), base `17c737c7a`, 2 behind / 5 ahead of `origin/main = 462856311`. No force-push, no reset, no merge, no new branch. |
| Files changed here | `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv` (10 rows), the regenerated `help-coverage-matrix.tsv` + `CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md`, this record, `CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md` (§4 counts, §8 25-row wording, new §9), `CUBI_V26_ENVIRONMENT_HELP_PARITY_MATRIX_2026-12-04.md` (one stale count) |
| Ledger rows re-verdicted | 6: `Defining Currencies` PARTIAL → MATCH, `Add a view currency` GAP → MATCH, `Define a base currency` PARTIAL → MATCH (all PR #2280 with named tests), then `Administrative categories` PARTIAL → MATCH, `Units of Measure` PARTIAL → MATCH, `Delete Units of Measure` GAP → MATCH (all PR #2276 / 03b3488cd with named tests). Chapter 12 histogram 1/9/15 → 4/7/14 → **7/5/13** |
| Ledger rows re-evidenced only | 6 (4 at first, then two of them re-verdicted): `Defining Administrative Categories`, `Module access`, `Global Privilege Definitions` (verdicts unchanged), `Set abbreviations for displaying time`, `Set the Online Help location`, `Setting the Industry Type` (anchors), plus Chapter 2 `Admin Menu` - all PARTIAL as before; `Administrative categories` and `Units of Measure` left this group when the second pass moved them to MATCH |
| Not promoted | No row moved because a document, a menu row or a merged PR title exists. Each moved row names the test that decides it. `grep` was used for the anchors, `awk` over the verdict column for every count |
| Newly surfaced, then implemented on branch | `global.add_edit_delete_categories` is catalogued (`src/construction_pm/security_privileges.py:151`, printed page p.61 of G57530-01 - the p.66 in the first draft of this row was the currency box) and dictionary writes did not consult it: `create_dictionary_entry` had no gate rule, unlike `_require_currency_write()`. That was implemented rather than re-worded: `DICTIONARY_WRITE_PRIVILEGE` (`src/construction_pm/administration_api.py:58`) and `_require_category_write()` (`:548`) now guard `create_dictionary_entry`, `update_dictionary_entry`, `delete_dictionary_entry` and `move_dictionary_entry` (`:213,236,264,341`), with the deny/allow/clear cycle and the owner invariant in `tests/test_admin_categories_v26.py::test_category_writes_follow_the_categories_privilege` and `::test_the_platform_owner_writes_categories_under_a_restricted_profile` (80 passed across the eight affected suites, 432.11s). Committed on `feat/eng-admin-module-access-enterprise` at `27eaedfc6`; main is unchanged until the owner orders the merge, which is why the `Defining Administrative Categories` row stays PARTIAL. `route_privilege()` was checked and left alone: it covers `/p6` and the beside-`/p6` families only, so Administration writes are gated inside the API layer, as the currency box already was |
| Second gate closed on branch | The same pass took the preferences half of §4 p.36 ("While all users can view these settings, a user must have special security privileges to edit them"): `global.edit_admin_preferences` (catalogued at p.66) decided nothing, because `update_preferences` ran on the coarse `Permission.PROJECT_ADMIN` alone. `PREFERENCE_WRITE_PRIVILEGE` (`src/construction_pm/administration_api.py:62`) and `_require_preference_write()` (`:571`, call site `:147`) now guard `PUT /administration/preferences`, and a payload that renames the WBS category additionally needs the p.61 categories box, because p.45 edits that name on the Admin Categories dialog even though CUBI keeps it on the preferences row (`administration_persistence.py:297`). New module `tests/test_admin_preferences_v26.py` - two scenarios (reads open, write denied → granted → cleared, owner unaffected; and the split between the two boxes at the one route, with the §5 tab label following the rename) - committed on `feat/eng-admin-module-access-enterprise` at `1a8f61a49`. Neutering the guard turns the denial back into 200, so the test measures the gate. **No Chapter 12 row moved for this**: none of rows 2-13 claimed a missing preferences gate, and each of those settings is still absent as data (consent notices, invalid file types, clickable websites, global code separator, week start day, default activity duration, maximum ID lengths, time abbreviations, Online Help location, industry type), so they stay GAP on their own grounds. Help is explicit that only an Admin Superuser may change the base currency and *define* view currencies (p.52, already gated) but silent on who may *choose* the view currency, so `PUT /administration/preferences/view-currency` keeps its existing check rather than being given an invented gate - the open question is recorded in the WS-2 discrepancy report, not closed here |
| Third change on branch: a command, not a gate | `Delete a financial period (P6 Professional Only)` (Help p.478) and the p.56 non-overlap note were missing behaviour rather than a mis-recorded verdict: origin/main exposes GET list, GET one and POST for the period register and nothing else. `3ccebb0d9` on `feat/eng-admin-module-access-enterprise` adds `delete`/`delete_many` (`src/construction_pm/p6_financial_period_api.py:121,145`) over `delete` in both stores (`src/construction_pm/p6_financial_period_repository.py:154,195,282`), the p.57 past-period-actual block through the same actuals store the Progress path writes (`:116`, wired in `src/construction_pm/preview/runtime.py:2301` and `src/construction_pm/deployment/production_runtime.py:1097`), the p.56 overlap refusal (`_ranges_overlap`, `:57`) and the HTTP surface at `src/construction_pm/http/project_lifecycle_routes.py:1620-1690`. The single gate rule for the family (`src/construction_pm/privilege_gates.py:413-417`) went from POST-only to every write method, which is what pp.55-57 state - the same box owns add, edit and delete in the Financial Periods dialog. Six HTTP scenarios in `tests/test_p6_financial_periods_v26.py`: delete leaves the register, a period with actuals survives with 409 and its actuals intact, a blocked batch deletes none of itself, overlapping ranges are refused, the p.67 box decides all three writes, and the owner under a read-only profile still deletes. Neutering the gate rule turns the DELETE denial into 200 == 403, so the scenario measures the gate. Regression across fourteen suites (`test_p6_financial_*`, `test_p6_earned_value_period_series`, `test_p6_activity_period_actual_*`, the two privilege-gate suites, `test_admin_categories_v26`, `test_admin_preferences_v26`, `test_admin_currencies_v26`, `test_reference_persistence`, `test_reference_projects_import`, `test_dam_reference_project`) on `3ccebb0d9`: **168 passed in 384.33s**. Two documents changed because of it, both in place: the stale §7 route anchors in three ledger rows (1391-1465 / 1436-1465 predate PR #2283/#2284; main measures 1527-1605) and the still-ungated wording of `global.add_edit_delete_categories` in §7. **No Chapter 12 verdict moved**: the ledger counts rows against `origin/main`, and `Delete a financial period` stays GAP and `Managing Financial Periods` stays PARTIAL until `3ccebb0d9` merges - after merge the delete row can reach PARTIAL at most, because the dialog's Delete control belongs to the protected `apps/web/src/workspace-administration.ts:3398` `renderPeriods`. Batch Create (p.56) followed on `e06ff989c` and is recorded in the next row. The shipped reference schedule was checked before enabling the overlap rule - `src/construction_pm/importing/dam_reference_project.py:734-744` builds twelve disjoint monthly periods, so enforcing the p.56 rule cannot break the Preview import path. |
| Fourth change on branch: the batch half of §7 | `Create a batch of financial periods (P6 Professional Only)` (Help p.477, guide p.56) had no endpoint at all: origin/main accepts one period per POST. `e06ff989c` on `feat/eng-admin-module-access-enterprise` adds `P6FinancialPeriodBatch` (`src/construction_pm/p6_financial_period_repository.py:135-239`), which expands Batch Start Date / Batch End Date over Every n Weeks, Every n Months or Every Year under the guide's own constraints - at least one week per period, ends on the picked weekday, month ends for months (Period Ends On is disabled there, so a supplied value cannot move a boundary), the picked month for years, and Every Year with no count field because step 4 offers no such option - then `create_batch` (`src/construction_pm/p6_financial_period_api.py:117`) writes the cadence through `save_many` inside one transaction, so the p.56 no-overlap rule refuses a colliding batch instead of half-filling the register. Route `src/construction_pm/http/project_lifecycle_routes.py:1580-1639`; no gate rule was added because the financial-periods rule already maps every write method of that family to the p.67 box (`src/construction_pm/privilege_gates.py:413-417`), which the batch scenario re-tests as deny → grant → deny. Tests: six HTTP scenarios in `tests/test_p6_financial_periods_v26.py` (weekly weekday anchoring, monthly month-ends across a leap February, yearly month anchoring, a colliding batch rolling back, the refusals the dialog cannot express, and the box on the batch route) and twelve store-level cases in `tests/test_p6_financial_period_repository.py` (21 passed in 1.03s). Removing the transaction wrapper from `save_many` turns the rollback scenario into a register left holding 2038-01-01 to 2038-03-01, so that assertion measures the batch write. Regression on the same fifteen suites: **186 passed in 419.64s**. **No Chapter 12 verdict moved**: row 21 stays GAP until the branch merges, and it can reach PARTIAL at most, because the Batch Create section of the Financial Periods dialog sits behind the protected `apps/web/src/workspace-administration.ts:3398` `renderPeriods`. |
| Fifth change on branch: the ID Lengths tab | `Define maximum ID lengths (P6 Professional Only)` (Help p.460, guide p.39) had no tab, no column and no reader - identifiers were checked for presence only. `9dc5fed84` on `feat/eng-admin-module-access-enterprise` adds `src/construction_pm/p6_id_lengths.py` (six dialog fields, 1-40, the Note's add/edit timing, unset tab = 40), an `id_lengths` column on the preferences row of both stores (appended last so the positional SELECT indexes held by other readers stay put), and `check()` calls on the WBS (id and code), activity, resource, role and cost-account add/edit paths, wired through `P6IdLengthPolicy` in `preview/runtime.py`, `http/production_composition.py` and `deployment/production_runtime.py` so a saved maximum is read live rather than at process start. Refusals keep their own code: `error_dto` now passes `P6IdLengthError` through, the Administration block and the cost-account block answer the length refusal instead of collapsing it into `ADMIN_REQUEST_INVALID` / `P6_COST_ACCOUNT_REQUEST_INVALID`. No new privilege: the tab rides the already-gated `PUT /administration/preferences`, and the scenario proves a profile without `global.edit_admin_preferences` reads the tab (p.36: "all users can view these settings") and cannot change it, with the grant and the removal both observed. Four falsifications: ignoring the stored maxima reddens the three enforcement scenarios, answering an omitted tab with defaults reddens the keep-the-stored-maximum scenario, and writing an empty blob reddens all eight. **No Chapter 12 verdict moved**: the row stays GAP until the branch merges, and it cannot reach MATCH on code alone: the window has no ID Lengths tab and adding one means `workspace-administration.ts` (one of the five protected files), so the functional Preview evidence for this row is blocked by that dependency, not by missing logic. Regression: the eighteen Administration and P6-master suites (`test_p6_id_lengths_v26`, `test_admin_preferences_v26`, `test_admin_categories_v26`, `test_admin_currencies_v26`, `test_administration_api`, `test_administration_production_composition`, `test_global_administration`, `test_global_administration_http`, `test_p6_activity_master_http_routes`, `test_p6_financial_periods_v26`, `test_p6_resource_master_api`, `test_postgres_administration_store`, `test_privilege_gates_v26`, `test_privilege_gates_http`, `test_security_profiles_v26`, `test_user_directory_v26`, `test_wbs_master_repository`, `test_activity_master_repository`) measured **301 passed, 2 skipped, 1 failed in 1047.09s**. That failure was this change's own and real, not artificial: `tests/test_postgres_administration_store.py`::test_update_currency_rekeys_the_preferences_alongside_the_row pins the preferences INSERT parameter for parameter, so the 14th column moved the CAS parameter from index 13 to 14. It is repinned in `9dc5fed84` and strengthened at the same time - the re-key now has to prove it carries the ID Lengths blob rather than blanking the tab, the failure mode its own `password_policy_enabled` comment warns about - after which `tests/test_postgres_administration_store.py`, `tests/test_admin_currencies_v26.py` and `tests/test_admin_preferences_v26.py` passed **34 in 170.28s**, and no other suite needed a second run |
| Decision surfaced by that row (open, owner) | p.36 introduces the tab as "application-wide parameters and values that apply to all projects", but CUBI keys Admin Preferences on (tenant, project): the tab of one project cannot bound the ID of a project that does not exist yet. Five of six fields are enforced. For the sixth, `9dc5fed84` deliberately ships no `create_project` guard - a guard reading a row that can only be defaults would be decorative. Two ways out, owner's choice: (a) add a tenant-scoped Admin Preferences row (new storage scope, a route that writes it, and a place in the Administration window), or (b) accept that CUBI's maxima are per project and drop the Project ID field from the tab. Help is explicit about the field and silent about CUBI's scoping, so this is a modelling decision, not a gap to code around. **Resolved 2026-12-06 against the Help rather than returned to the owner** (owner rule: no question goes back unanswered): §4 p.36 defines the whole dialog as "application-wide parameters and values that apply to all projects", and the procedures repeat it for the other General-tab fields (p.38, "for new activities added in all projects"; "This setting applies to all global, project, and resource calendars"). So the Project ID maximum is enforced over an application-scoped preferences row that `create_project` reads, while the project-keyed row stays for the fields that do belong to a project. Recorded as D-47 in `docs/branding/design-system/11-decision-log.md`; the guard itself is the next unit on `feat/eng-admin-module-access-enterprise` |
| Sixth change on branch: the Data Limits tab | `Define maximum hierarchy levels`, `Define maximum project activity codes` and `Define maximum baselines` (Help pp. 460-461, guide pp. 38-39) shared one root cause: the Data Limits tab did not exist as data, so no reader, no stored ceiling and no refusal were possible. 4a674bcb9 on `feat/eng-admin-module-access-enterprise` adds `src/construction_pm/p6_data_limits.py` (thirteen fields transcribed with the range each field states on G57535-02 pp. 565-566, `chain_depth` for the ten tree fields, `check_count` for the three count fields, unset tab = the widest documented value, `baselines_per_project` = `None` because the Help refuses to bound it), a `data_limits` column on the preferences row of both stores, and enforcement calls on the WBS, OBS, resource, role, cost-account, activity-code and baseline write paths, wired through `P6DataLimitPolicy` in `preview/runtime.py`, `http/production_composition.py` and `deployment/production_runtime.py` so a saved ceiling is read live. Each refusal keeps its own code (`WBS_LEVEL_LIMIT_REACHED`, `OBS_LEVEL_LIMIT_REACHED`, `RESOURCE_LEVEL_LIMIT_REACHED`, `ROLE_LEVEL_LIMIT_REACHED`, `COST_ACCOUNT_LEVEL_LIMIT_REACHED`, `ACTIVITY_CODE_COUNT_LIMIT_REACHED`, `BASELINE_COUNT_LIMIT_REACHED`) and names the tab field in `details`, which needed the `except P6DataLimitError` clause to sit *before* the `except ValueError` collapse in the OBS block - falsification F2 proves the collapse swallows the documented code otherwise. No new privilege: the tab rides the already-gated `PUT /administration/preferences`, and `tests/test_p6_data_limits_v26.py` (11 scenarios, 5 falsifications) shows a profile without `global.edit_admin_preferences` reading the tab and being refused a write to it. Four of the thirteen fields stay storage-only, with the reason recorded in §8.4 rather than counted as enforced: the five *Code tree maximum levels* need a hierarchy that `P6CodeValue` does not have, and `Maximum baselines copied with project` needs a project-copy operation CUBI does not implement. **No Chapter 12 verdict moved**: rows 26/27/28 stay GAP until the branch merges, and the functional Preview evidence for all three is blocked by the protected `workspace-administration.ts`, exactly as the ID Lengths row above. Regression: 365 passed, 2 skipped, 0 failed across all 25 suites (serial, 1088.84s of measured suite time, 1136s wall) |
| Owner invariant recorded on 2026-12-06 (D-44) | The owner ruled that his own account - the platform owner - is the single exception to every restriction surface: no security profile, ceiling, viewer restriction or permission gate may block it, while every documented P6 role stays native. The architecture already honoured that for the security gates (`privilege_gates.py:541,593`, `administration_api.py` `security_write_allowed`), so this pass extended the same predicate to the two Admin Preferences tabs instead of inventing a second notion of ownership: `for_actor()` in `p6_data_limits.py` and the id-lengths equivalent return a view whose checks are inert only when `is_platform_owner` is true, the flag is not transportable in a payload or in the stored blob, and the enterprise tier remains bound. Two named scenarios pin it (`test_p6_data_limits_v26.py::test_the_platform_owner_account_is_not_restricted`, `test_p6_id_lengths_v26.py::test_the_platform_owner_account_is_not_restricted_by_a_stored_maximum`); falsification F4 - restricting the owner like any other role - reddens them. The row is not a GAP closure: no Chapter 12 verdict depends on the exemption, and the residual risk the decision has to carry is that ownership is keyed to a role name (`global_admin`), so the existing "no actor can change the owner security state" tests are what keep the exception from being closed by someone else |
| Owner adjudication rule recorded on 2026-12-06 (D-54) | The owner ruled that his own account's exemption - global admin, no profile filter, no resource ceiling, no hidden menu - is **not** a Help mismatch: no Chapter 12 row, no `help-topic-verdicts.tsv` cell and no §5 verdict may read PARTIAL or GAP because of it, and equally no row may be promoted because the owner can reach the surface. Applied as a check, not as a re-verdict: the 17 PARTIAL/GAP rows of the §5 table (ids 1-24 and 26-30, which re-read to 6 MATCH / 6 PARTIAL / 17 GAP) and the five `owner` hits in `help-topic-verdicts.tsv` were re-read, and in every case the stated missing part is something else - `Module access` rests on "the Visualizer module itself is not a product surface, so its checkbox cannot exist here", ledger rows 23/24 rest on the protected renderer and the unmerged branch, and the added §4 rows rest on absent tabs. Two of the five verdict-file hits are unrelated words ("code owner", "the exact owner/code/value key"), and the other three use the exemption as a scope note ("while the platform owner is exempt") rather than as the missing part. Counting the verdict column of `help-topic-verdicts.tsv` over its 30 Chapter 12 rows (the same `awk` recipe §8.2 records) still reads **7 MATCH, 6 PARTIAL, 17 GAP**, so **no verdict cell moved and no histogram number changed in this pass**. The runtime guard is unchanged and still asserted by name (`test_the_platform_owner_account_is_not_restricted` in the two §4 suites, `test_the_owner_is_not_restricted_by_a_missing_row` and `test_the_owner_is_granted_a_project_no_row_covers` in the security suites, and the owner-session leg of `test_the_activity_code_dictionary_follows_project_access`); the residual risk D-44 already carries stays: ownership is keyed to the `global_admin` role name, so the "no actor can change the owner security state" scenarios are what keep the exception from being closed by another account |
| Seventh change on branch: the Time Periods tab | `Set default workhours (P6 Professional Only)` and `Set abbreviations for displaying time (P6 Professional Only)` (Help pp. 460-461, guide pp. 39-40) are one tab, and CUBI had none of it: the only conversion factor in the schedule path was read from the assigned calendar snapshot with a literal `"8"` behind it (`authoritative_schedule_input_composer.py:201`), and the same fallback sat inside the resource-leveling replay, so the administrator could state neither the global Hours per Time Period factors of guide p.39 nor which source decides. `030a443d5` on `feat/eng-admin-module-access-enterprise` adds `src/construction_pm/p6_time_periods.py` - the four factors with the range each one states in its own G57535-02 p.607 sentence (1-24, 1-168, 1-744, 1-8784), the `Use assigned calendar to specify the number of work hours for each time period` checkbox, the five abbreviations of p.694, and `TimePeriods.resolve_hours_per_day` as the **single** predicate both converters call (`authoritative_schedule_input_composer.py:208` and `assignment_calendar_hours()` in `p6_persisted_resource_leveling_resolver.py`), deliberately: if the composer used the tab while the replay kept using the calendar, every cleared-checkbox project would fail its own leveling replay. Marked is the default because G57535-02 p.161 recommends it (`To avoid unexpected display results, an administrator should mark the ... checkbox`) and because that is CUBI's behaviour today - an unset tab changes no number - and the two modes are measured against the Help's own worked example on pp.160-161: 30h over an 8h/d tab is `3d6h`, over a 10h/d calendar it is `3d`. The tab is one JSON cell on the revision-guarded preferences row of both stores, kept by a payload that omits it and carried by a row rebuilt from the category-rename and view-currency paths; a database whose row predates the tab converges through the `ALTER TABLE` and reads back an unset tab instead of failing the record. No new privilege: the tab rides the already-gated `PUT /administration/preferences` (p.36), and no `owner_exempt` exists on it - the tab converts rather than gates, so D-44 is honoured by proving the owner converts through the same number as every other account, and a payload that sends the flag is refused `UNKNOWN_ADMIN_TIME_PERIOD_FIELD`. **No Chapter 12 verdict moved**: ledger lines 10/11 stay PARTIAL and GAP until the branch merges, and neither can reach MATCH on code alone because the window has no Time Periods tab and one means `apps/web/src/workspace-administration.ts` (protected). Regression: 135 passed, 0 failed across the ten suites that touch a patched file (serial, three batches: 27 in 359.73s, 34 in 132.64s, 46 in 14.31s) plus 28 in 96.18s for the new suite and the Postgres twin, which was repinned for the 16th preferences column; three falsifications, all red, tree restored byte-identical. Open items are listed in §8.5: `importing/reference_persistence.py:1286` builds a composer with no policy, no end-to-end leveling replay over a non-daily rate exists, and the abbreviations have no consumer in the web display layer |
| Eighth change on branch: the Users half of p. 60 | `Managing Users (P6 Professional Only)` (Help p. 480, guide pp. 58-61) protects the owner **account** (`GLOBAL_ADMIN_PROTECTED`, PR #2277) and nothing else: a row that *holds* the Admin Superuser profile was open to any account with `global.add_edit_delete_users`, who could rename it, deactivate it, change its password, re-module it or delete it - exactly the four acts p. 60 reserves to an Admin Superuser. `0334845ae` on `feat/eng-admin-module-access-enterprise` adds one predicate (`src/construction_pm/security_profiles.py:249-280`) and calls it from the two places that decide user maintenance: `user_directory.py:635 _assert_writable` (which `update_user:816`, `set_password:899`, `delete_user:935` and `set_modules:950` all funnel through) and `security_profiles.py:1192 _assert_target_writable` (which `assign_global_profile:1071`, `assign_project_profile:1108`, `unassign_project_profile:1134` and `set_module_access:1241` all funnel through), so the Users window and the profiles service cannot answer differently for the same pair of rows. The same commit removes a guard that was **too strict** for the Help: `_assert_profile_assignable:1167` allowed only the platform owner to apply a built-in profile, where p. 60 says "Only an Admin Superuser can apply the Admin Superuser profile to a user" and p. 61 says "You can assign the Admin Superuser profile to as many users as you like". The p. 60 / p. 78 disagreement about Project Superuser is resolved from the documents themselves - G57535-02 p. 488 prints both rules, one per database mode, and CUBI's Administration area is the EPPM-shaped one - and recorded as D-48. No new privilege, no new role, no schema change: the rule reads the assignment rows that already exist. D-44 holds by construction: `GLOBAL_ADMIN_PROTECTED` is still checked before the new refusal in both guards, so the owner is never restricted, and the owner leg of the HTTP scenario succeeds on the same PUT that returns 403 for an ordinary administrator. Tests: `tests/test_admin_superuser_maintenance_v26.py` (10 scenarios, 10 passed in 3.93s), 37 with `test_security_profiles_v26.py`, and `tests/test_user_directory_http.py::test_only_an_admin_superuser_maintains_an_admin_superuser_over_http` over the shipped preview composition. Regression: 158 passed in 252.60s (seven Administration/privilege suites), 14 passed in 187.65s (the two user/profile HTTP suites), 10 passed in 97.79s (`test_privilege_gates_http`, `test_administration_production_composition`) - 0 failed. Three falsifications, all red (the rule never bites → 7 failed / 3 passed; the owner gets restricted → 1 failed; a Project Superuser counts as an Admin Superuser → 1 failed), tree restored byte-identical. **No Chapter 12 verdict moved**: rows 23/24 stay PARTIAL → PARTIAL until the branch merges. Two dependencies this row cannot clear from the server: the refusal's localized copy lives behind the protected `apps/web/src/workspace-administration.ts:1650,2122`, and the OBS-keyed project-profile assignment of pp. 60/77, which needed a binding `assign_project_profile` did not have - closed by D-49 on `58ca30aeb`, recorded in §8.7 | 
| Ninth change on branch: the OBS element becomes the key of a project profile | `Managing Users (P6 Professional Only)` (guide pp. 58-61) and `Assign a project profile to a user` (p. 77) never store a project profile against a project: the profile is associated with an **OBS element/responsible manager**, and the privileges then reach "only those elements of the EPS that are assigned to the OBS element/responsible manager you selected" (p. 60; G57535-02 pp. 487-488 says the same from the product side). `assign_project_profile` stored `(scope, project_id, profile_id)`, so every element row had to share the empty project_id and the second assignment overwrote the first - the administrator could hold exactly one project profile per user, which is not what any of the four pages describes. `58ca30aeb` widens `user_security_profiles` to a five-column primary key through an idempotent repair that runs before the schema (SQLite transactional rebuild, Postgres constraint swap) so a deployed database converges instead of failing on the index, accepts `obs_id` on both the assign and the unassign verbs with the same one-key rule, refuses an unknown element as `OBS_ELEMENT_NOT_FOUND` (404, `not_found` category) rather than as a malformed request, and resolves a project through its own element **inside** `assigned_profile_ids` so `privilege_gates.py:545` and both runtime compositions gate element-keyed rows with no wiring change at all. The ancestor/child question is answered from the wording and recorded as D-49: the pages name the selected element and "a project profile assignment includes a WBS element's responsible OBS", so no downward grant is documented and the boundary is the exact element. p. 78's Note ("A user is not required to have a profile for every OBS element") stays true because the rows are additive, and an Admin Superuser still needs no project profile at all. The Visualizer row of pp. 58/60 is closed the same pass but in the opposite direction: it ships as a **documented refusal** (D-50) because the flag "controls whether users can attempt to log into the Visualizer application" and CUBI has no Visualizer sign-in target - the name exists only in the generated reference catalogue and as the unmapped VIZ-001 gap - so a third checkbox would gate nothing and would fake parity. No new privilege, no new role, no protected file: the module list stays `[engineering, enterprise]`. D-44 holds and is asserted: an element ceiling subtracts nothing from the owner, and the owner's row is still refused. Tests: `tests/test_obs_project_profiles_v26.py` (13 scenarios, 13 passed in 3.32s) and `tests/test_user_directory_http.py::test_a_project_profile_keyed_on_an_obs_element_over_http` over the shipped preview composition (element through `/p6/obs-nodes`, 200 assign, list row, 404 for a ghost element, removal, account deleted, list empty). Regression: **182 passed in 142.29s** across the eight security/user/gate/OBS suites, then **45 passed / 2 failed in 236.32s** in the runtime batch - both failures are in `test_postgres_administration_store.py` on a **preferences** parameter index and belong to the uncommitted §4 work of the Preferences line in this working tree, which this unit neither stages nor reverts. Four falsifications, all red, file restored byte-identical. **No Chapter 12 verdict moved**: row 24 stays PARTIAL and row 23 stays PARTIAL until the branch merges, and neither reaches MATCH on code alone because the element rows show an empty project label until the protected `apps/web/src/workspace-administration.ts:1736-1747` parser learns `obs_id`. §8.7 holds the row-by-row record |
| Tenth change on branch: resource security becomes an access rule | G57530-01 chapter 9 (pp. 79-83, with the summary on p. 58 and the control on p. 59) describes a grant that CUBI stored but never consulted: `user_directory_extras.resource_all_access` and `resource_nodes` were written by the Users window, read back into it, and read by nothing else, so every account saw the entire `p6_resource_master` dictionary and p. 80's "Roy cannot see any resources in the Resource Administration page" was not reproducible. `78bbdc265` adds `src/construction_pm/resource_security.py`, which resolves the stored rows into the Help's own three modes - All Resources, No Resources, Selected Resources - with the two sentences that outrank them (p. 67 "resource access settings will be ignored" for an Admin superuser, D-44 for the platform owner) and a subtree walk over `parent_resource_id` for p. 79's "the root node and all of its children". `P6ResourceAPI` - the Resource Administration page - is the enforcement point: `list` returns the visible branch, a hidden id reads, patches and deletes as absent (p. 81, "you can update existing resources only if you have access to them"), and a No Resources account is refused on add (p. 79, "all global resource-related privileges are ignored", with p. 81, "If you have no resource access, you cannot import new resources"). The assignment, capacity, rate, spread, expense and period surfaces are deliberately **not** filtered, which is p. 81's carve-out for the Resource Assignments View stated in both docstrings. The field is optional and the resolver returns nothing when unwired, so the resolver is injected at the four composition sites over the connection the Administration window writes, following the `*_policy_from_store` pattern, and no existing resource unit had to be loosened. Two divergences are stated as such (D-51): the Help applies the settings at the next login while CUBI reads per request, and an account with no directory row at all reads as unconfigured rather than locked out, because p. 58's default belongs to a user the administrator created and every Add-created account gets that row. **No Chapter 12 verdict moved**: chapter 9 is not among the 30 rows of §5, so this closes no row and re-evidences none; rows 23/24 stay PARTIAL. Tests: `tests/test_resource_security_v26.py` (16 scenarios, 16 passed in 2.92s, two of them over `ProjectLifecycleHttpRoutes` for status codes) and the strengthened `tests/test_privilege_gates_http.py::test_a_profile_grants_exactly_the_box_it_marks`, the only pre-existing assertion the new rule touched - it asserted that the privilege box alone opens the resource command, chapter 9 says it needs the grant too, and the scenario now shows both steps instead of having its assertion relaxed. Regression: 38 passed in the four resource suites, 171 passed / 1 failed -> 8 passed after that scenario was corrected, 25 passed across admin-categories/reference/production-composition, 27 passed in `test_preview_runtime`, and 29 passed / 2 failed in the administration-store batch where **both** failures are the Preferences line's `general_settings` parameter index (`assert params[16] == 1` receives the JSON cell) that the previous unit already reported from the uncommitted §4 files in this working tree. Seven falsifications, all red, both files restored byte-identical |
| Eleventh change on branch: the Project Access tab can be read | The Users window could write a project profile against an OBS element (`58ca30aeb`) and could enforce a resource grant (`78bbdc265`), but the Project Access tab itself had no server answer: the only shape available was `user_security_view`'s two-id rows with `governs_projects` truncated to 50, carrying neither the responsible manager that p. 75 uses to label and remove a row, nor the profile name or kind, nor the access conclusion p. 78 states. `80fd73c83` adds `SecurityProfileService.project_access` - one row per element, keyed on `obs_id`, labelled by the element's `manager_user_id` resolved through `identity_users.display_name`, carrying its project profile (with the p. 73 Project Superuser flag) and the projects that name that element under D-49's exact-element boundary - plus `access` (`mode`/`reason`/`help_page`/`decision`), `elements_without_a_row` for the Assign dialog of p. 77 step 4, and CUBI's per-project rows beside the element rows so the tab never contradicts `assigned_profile_ids`. It is exposed as `AdministrationAPI.user_project_access` behind `GET {ADMIN}/users/<id>/project-access`, authorised like the window's other reads (`PROJECT_READ`; writes keep p. 63's `Add/Edit/Delete Users`), and no schema, no new privilege and no protected file is involved. The owner exemption is reported as `decision = "D-44"` with **no** page number, because no page of the guide states it - the alternative was to cite a page that does not own the claim. Three divergences are stated instead of smoothed over (D-52): a row whose element was deleted is flagged and still governs the projects that name the id (the guide is silent, the gate behaves this way), the manager name comes from a table the security store does not own and degrades to the id, and `obs_id` versus `obs_responsible_manager` is a reference versus a label. **No Chapter 12 verdict moved**: rows 23/24 stay `PARTIAL → PARTIAL`, because the tab's rendering lives in the protected `apps/web/src/workspace-administration.ts` and Preview evidence needs a merge. Tests: `tests/test_project_access_tab_v26.py` (15 scenarios, 15 passed in 7.27s) and `tests/test_user_directory_http.py::test_the_project_access_tab_reads_back_over_http` over the shipped preview composition (element, project naming it, assignment, row read, Admin Superuser widening, Remove, unknown-account 404, both accounts deleted and the list confirmed empty). Regression: **91 passed in 170.35s** (six security/users suites), **71 passed in 128.73s** (gates, resource security, OBS, hardening), **9 passed in 124.71s** (user-directory HTTP), **56 passed in 8.08s** post-refactor, and **41 passed / 2 failed in 8.44s** in the store batch where both failures are the Preferences line's uncommitted `general_settings` parameter index that the previous two units already reported. Five falsifications, all red, source restored byte-identical. §8.9 holds the row-by-row record |
| Twelfth change on branch: chapter 10 puts project access on the read path | G57530-01 p. 84 is the only paragraph in the guide that makes a *read* depend on the profiles - "The EPS-level activity codes that a user has access to is based on their project access", with step 3, "Assign a project profile to the user. The project profile determines the privileges for all aspects of a project", committed again at G57535-02 p. 503 - and until now the enforcement path was mutation-only: `_check_privilege_gate` looked at POST/PUT/PATCH/DELETE, so a session that cleared the coarse `project.read` policy read the whole activity-code dictionary and the code-value assignments of projects its profiles never covered, which is exactly the disagreement §8.9 recorded as open. `79353b4a2` adds `SecurityProfileService.project_access_for` (the tab's four answers, asked one project at a time, through the same `assigned_profile_ids` call `can()` makes, with `has_assigned_profiles` for the bridge) and `privilege_gates.project_access_route` + `evaluate_project_access_gate`, which govern only `GET .../p6/codes[/<id>]` and `.../p6/code-assignments` and keep chapter 8's precedence: no store, untouched account, then the matrix. `AdministrationApi.project_access_gate` and `_check_project_access_gate` refuse a matrix-negative read under the new privilege name `project.access` (pages 84/503, `PRIVILEGE_DENIED`, a `project.access.denied` audit row) and report nothing else, so no existing route changed its answer. Ten scenarios over three files, 174 + 124 + 18 + 126 passed in the four batches and six falsifications red, all files byte-identical after restore. Chapter 10's other two sentences stay recorded as silences rather than faked: CUBI has no EPS-scoped code dictionary to list (p. 523) and no secure-code flag on any row (p. 84, G57535-02 p. 731), and `p6_code_api.py` is held by the Preferences line. Ledger §8.10, decision D-53; **no Chapter 12 verdict moved** - rows 23/24 remain PARTIAL for the same two reasons: the rendering is a protected file and the branch is unmerged |
| Thirteenth change on branch: the Users window shows the tab and the picker | `apps/web/src/workspace-administration.ts` is no longer a protected file - the owner lifted it on 2026-12-06 - and `43fecd467` uses that to close the rendering half of rows 23/24: the Users window now renders the **Project Access** tab from `GET users/<id>/project-access` (rows keyed on the OBS element with its responsible manager, profile, governed projects and p. 75, plus the Assign panel that lists only `elements_without_a_row`, p. 78's "not required to have a profile for every OBS element") and rebuilds Resource Access as p. 79's three modes over the hierarchy, with p. 59's five-node cap refused in the panel before it can be sent. The summary line cites the page that decides it - p. 60, p. 78 twice - and for the platform owner it cites `(D-44)` with no page, because none states it; the owner's panel shows the exemption instead of controls at all. `assignUserProfile` now carries `obs_id` (empty for a global row, which the route has accepted since `80fd73c83`), and the resource dictionary client parses `parent_resource_id` so the tree can show the children a root carries. Thirteen scenarios added, 72 passed (68 in the Users window, 4 in the resource dictionary) green with `tsc --noEmit` clean, eight falsifications red with byte-identical restores, and the server suites re-run as a guard only (test_administration_api, test_project_access_tab_v26, test_privilege_gates_v26: 117 passed in 58.19s). **No Chapter 12 verdict moved**: rows 23/24 stay PARTIAL for one remaining reason - the branch is unmerged, so there is no functional Preview witness - and never because of the owner exemption, which is the invariant D-54 |
| Fourteenth change on branch: the Permission Matrix becomes a witness | The matrix tab already shipped, but nothing tied its cells to the model that enforces every API call, so §8.11's second open half was a trust claim rather than evidence. `be1457d3d` on `feat/eng-admin-module-access-enterprise` (unmerged, no push, no merge, no deploy) adds `tests/test_permission_matrix_authority_v26.py` - five scenarios: the columns are exactly `sorted(default_role_permissions())` (`planner`/`project_admin`/`viewer`); every cell equals the policy mapping; every cell equals `RoleBasedAuthorizationPolicy.is_allowed` for the same role and permission; no `enterprise_*` role is a column (CUBI-ARCH-ROLE-001) and `global_admin` is not a column either, because the owner's authority is `effective_project_roles`'s union and every permission is allowed through it (D-44); and the shipped `GET .../permission-matrix` returns the same dict over `open_preview_runtime`. No production code changed. **5 passed in 16.75s**, guards `test_administration_api` + `test_administration_production_composition` **6 passed in 45.61s**; falsification - adding `enterprise_admin` to `default_role_permissions()` reddens the column scenario (1 failed / 4 passed), then `authorization.py` is restored byte-identical at `ac9ec8977a53` and the suite is green again. The web test file was not touched because the Preferences line holds it dirty; its two existing assertions already render the tab. D-56; ledger §8.12. **No Chapter 12 verdict moved**: rows 23/24 stay PARTIAL for the merge reason alone |
| Decision recorded without code: p. 84's activity-access sentence (D-57) | §8.10 and §8.11 carried p. 84's last sentence as the next step; reading it in its paragraph shows it is the closing clause of the *secure-code* bullet ("To assign and remove EPS-level activity code values to/from an activity you have access to... **and access to the activity**. Activity access is based on the OBS security settings"). Both referents are absent and measurably so: no code row carries a Secure flag (`grep -rn -i "secure" src/construction_pm/p6_code_*.py` is empty; the word lives only in `security_privileges.py` and the G57535-02 p. 731 glossary) and no activity/WBS row carries an OBS binding (`p6_obs_node` is a separate tree; `grep -rn "obs" src/construction_pm/activity_master_repository.py` is empty). A gate over an empty input, or an invented secure checkbox, would fake parity. No code is written for the sentence; D-57 (`e5a3602d4` on the design branch) records the silence and the revisit condition, and the enforceable half of p. 84 keeps its gate at `79353b4a2` (D-53). This closes §8.11's third open half as a record. **No Chapter 12 verdict moved** |
| Fifteenth change on branch: the CUBI-ARCH-ROLE-001 inventory and the platform-owner lockout | The owner made CUBI-ARCH-ROLE-001 the basis for this line, so the Administration surfaces were inventoried against it. Aligned: the Permission Matrix (D-56), Security Profiles (the `security_privileges` catalogue), Module Access (a sign-in gate that grants no role), Admin Preferences (no role vocabulary) and the owner exemption (D-44). Inconsistent and **outside this line**: `enterprise_workbench_http.py:39-45,53-54,282` defines `ENTERPRISE_READ/WRITE/ADMIN_ROLES` and serves `roles`/`grants` kinds with their own permission strings; `enterprise_dashboard.py:14` defines `ENTERPRISE_ROLES` with `enterprise_admin` checks; `enterprise_organization_access.py:10,95-97` defines `TEAM_ROLES` and a `pro_monthly_active` + `enterprise_admin` entry rule; `preview/storage.py:77-84` seats the Enterprise demo account as `project_admin` + `enterprise_admin`. The one safe fix taken is the owner non-regression: a session holding only `global_admin` was refused `ENTERPRISE_ACCESS_DENIED` by the workbench gate and `ACCESS_DENIED`/`WRITE_DENIED` by the dashboard gate although the document gate admits it to the Enterprise area. `f44687155` adds `PLATFORM_OWNER_ROLE` to those sets and to `_require_enterprise`/`_is_admin`/`_can_view` (mirroring `enterprise_task_application`), with one scenario per surface - read 200 and team create 201 for the owner, dashboard create/list plus a tenant-b refusal that keeps ownership tenant-bound. **115 passed, 15 subtests passed** across the seven enterprise/matrix suites; two falsifications red, both sources restored byte-identical at `c38fa5b586a7` and `dcea0d8feaeb`. The remaining migration (remove the parallel vocabulary, convert writers to reporting-only) is CUBI-ARCH-ROLE-001 §5 steps 2-4 and needs the Enterprise line's dependency analysis; no Enterprise writer was converted here. D-58; ledger §8.14. **No Chapter 12 verdict moved** |
| §4 row-set correction (audit defect, no code) | G57530-01's contents page for §4 (p.4) lists fifteen topics; `help-topic-verdicts.tsv` carried ten §4 rows, so five procedures - maximum hierarchy levels, maximum project activity codes, maximum baselines, default earned value settings, global summarization options - had never been audited, and every count derived from the ledger silently understated the domain. All five were measured against `origin/main = 462856311` with the code anchors quoted in their evidence, appended at file lines 27-31 so no cited line number moved, and added to the §5 table as rows 26-30: four GAP, one PARTIAL (percent-complete technique exists per project, `routes:2612-2646`). Histogram 7/5/13 over 25 rows → **7/6/17 over 30 rows** (four of the five added rows are GAP, earned value is PARTIAL); no existing verdict moved. §5, §7, the GAP record and the environment matrix counts were corrected in place, and §8.3 records the comparison method so the next pass can re-run it rather than trust this one |
| Out of scope | the unresolved `workspace-activity-details.ts` conflict, the five protected files, PR #2254, Preview, deployment, merge |
| Cross-branch dependency | `build-toolbar-parity.mjs --check` **failed** in this worktree before the pass: the committed `help-toolbar-parity.tsv` was stale in its derived columns (`rail_gate`, `menu_command`, proposed command ids) for rows 9, 13, 92, 93 and 105, because the registry and shell grew after it was generated. It was regenerated here, which moved **no verdict** (72 MATCH / 32 GAP / 18 PARTIAL before and after) and now passes `--check` together with the coverage check. The only remaining cross-branch difference is intentional: the three toolbar **verdict** rows (9/10/13) that the WS-2 branch edits in `toolbar-verdicts.tsv`, which read 74 MATCH / 31 GAP / 18 PARTIAL there. Neither `help-topic-verdicts.tsv` nor `toolbar-verdicts.tsv` was edited in both branches, so the merge has no ledger conflict to resolve |
