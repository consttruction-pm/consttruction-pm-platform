# CUBI V26 - Administration Guide G57530-01: documented GAP and dependent capabilities

Date: 2026-12-03
Status: **CLOSED 2026-12-04 - source obtained, verified and archived**; the
dependent Chapter 12 rows were re-audited in
[`CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md`](CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md).
The body below is the historical absence record and is not rewritten.
Related: [`v26-source-register.md`](../workspace/reference/v26-source-register.md) §1.2,
[`CUBI_V26_TOOLBAR_PARITY_2026-12-02.md`](CUBI_V26_TOOLBAR_PARITY_2026-12-02.md),
[`CUBI_V26_WAVE7_CHECKPOINT_2026-12-03.md`](CUBI_V26_WAVE7_CHECKPOINT_2026-12-03.md)

## 1. Source identity

| Field | Value |
| --- | --- |
| Official source | [P6 Professional Administration Guide - PDF](https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-admin/p6-professional-administration-guide.pdf) |
| Document ID / date | G57530-01 / 9 Oct 2026 |
| Length | 84 PDF pages |
| Registered role | Supporting authority for administrative preferences, limits/configuration, dictionaries/categories, currencies, financial periods, users, security profiles and resource security |
| Local committed copy | **none** |

## 2. Presence check (run for this document)

| Check | Command | Result |
| --- | --- | --- |
| Committed reference folders | `git ls-tree --name-only HEAD docs/reference/help/` | five folders only: `engineering-v26`, `user-guide-v26`, `reporting-guide-v26`, `visualizer-help-v26`, `licensing-v26` |
| Tool visibility | `python tools/help_pdf_lookup.py docs` | five documents; no `administration-v26` |
| Source folder named in the register | `find "D:/کنترل پروژه" -maxdepth 1 -iname "*.pdf"` | five v26 PDFs; the Administration Guide is not among them |
| Repository-wide filename search | `git ls-files | grep -i administration-guide` | empty |

The register has carried the gap since the set was indexed. This document makes it a
capability-scoped GAP instead of a one-line note, so the open rows have an address and a
closure test.

## 3. Why this stays a GAP

- Register §2.4: an area-specific requirement may not be inferred from a document that does
  not cover that area. The five committed documents do not define administration
  configuration, user/security models, currency dictionaries or fiscal-period rules.
- Audit directive §1: no capability is skipped because it is inconvenient. The blocker is
  the missing source file, so the remedy is to add G57530-01 and re-audit, not to relabel
  the dependent rows.
- The Help (G57535-02) names the **commands** and their windows; it does not define the
  **administrative semantics** (limits, templates, precision, security profiles) that the
  Administration Guide owns. A command that opens a real window is therefore MATCH for
  navigation, but not automatically parity for the content the guide governs.

## 4. Dependent capabilities (the whole scope of this GAP)

Row numbers refer to `docs/qa/tools/v26-help-parity-audit/help-toolbar-parity.tsv` at
`main @ 9a1e2f6`.

| # | Capability | Ledger row / current verdict | What the five committed documents establish | What needs G57530-01 | Closure criterion |
|---|---|---|---|---|---|
| A1 | Admin > Security Profiles | `:10` - **PARTIAL** | Help p.47 names the command; CUBI opens the Permission Matrix read from the enforced policy (`apps/web/src/workspace-administration.ts`) | Profile templates, privilege sets, resource-security rules and the edit surface the row records as missing | Add guide; enumerate profile/privilege fields; implement or explicitly retire the editor; re-verdict |
| A2 | Admin > Admin Preferences | `:11` - **MATCH (navigation)** | Help p.47; CUBI activates the real Administration window (`main.ts:2355`) | The preference set itself: limits, job-service configuration, password policy, auto-reorganization switches | Field-by-field table against the guide; each field either backed by a stored setting or recorded as divergence |
| A3 | Admin > Admin Categories | `:12` - **MATCH (navigation)** | Help p.47; `loadDictionaries` reads stored category entries (`workspace-administration.ts`) | Category kinds, scopes and allowed values | Same table as A2 for dictionary taxonomy |
| A4 | Admin > Currencies | `:13` - **GAP** | Help p.47 names the command only; Cost derives a currency list from stored expenses | Currency dictionary model, precision/decimal rules, base/display currency behaviour | Add guide; define the contract; implement dictionary; re-verdict |
| A5 | Admin > Financial Periods | `:14` - **MATCH (project-scoped)** | Help p.47/p.81; CUBI renders the project's stored financial calendar | Global vs project period rules, fiscal-year definition, period templates | Compare stored calendar semantics to the guide; record any scope divergence |
| A6 | Enterprise > Resource Codes | `:28` - **GAP** | Help p.49 names the command | Resource code types/values semantics (plus a CUBI storage contract that does not exist yet) | Guide + server contract; re-verdict |
| A7 | Enterprise > Project Codes | `:29` - **GAP** | Help p.50 names the command | Project code types/values semantics (same missing contract) | Guide + server contract; re-verdict |
| A8 | Admin > Users | `:9` - **DOCUMENTED_DIVERGENCE** | Help p.47; user administration ships in Global Administration (`/api/admin/users`, GLOBAL_ADMIN-gated) | User templates, password policy and directory rules | Confirm the divergence survives the guide's requirements; otherwise open a scoped row |
| A9 | User Preferences > Application tab: Startup Window, Job Alert Polling, financial-period columns | `CUBI_V26_USER_PREFERENCES_PARITY_2026-12-03.md` §3 - **DOCUMENTED DIVERGENCE** (no stored counterpart) | Help p.81 and pp.108-111 define the controls' placement | Default values and server-side behaviour of these options | Decide product scope from the guide; implement or keep the recorded divergence |
| A10 | Key routing for Alt+A, S / C / F (Security Profiles, Currencies, Financial Periods) | `CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md` K107 (BLOCKED), K110 and K111 (VERIFIED, routing only) | K110/K111 open the Administration window and select the tab; K107 is blocked because the editable profile dialog is recorded missing | Nothing for routing; content parity inherits A1 (K107), A4 (K110), A5 (K111) | No separate action; K110/K111 routing stays verified and K107 stays blocked with A1 |

No other ledger row depends on G57530-01. A1-A7 account for 3 of the GAP rows and 1 of the
PARTIAL rows of `help-toolbar-parity.tsv`; the rest name their own missing contract or surface
and are not blocked by this document. The counts written here on 2026-12-03 ("32 GAP / 19
PARTIAL", "remaining 29 GAP / 18 PARTIAL") are superseded by the 2026-12-05 measurement: over the
parity verdict column at `origin/main = 462856311` the file holds 139 rows - **72 MATCH / 32 GAP /
18 PARTIAL / 7 ENTERPRISE_SCOPE / 6 DOCUMENTED_DIVERGENCE / 4 P6_DESKTOP_ONLY** - so PARTIAL is 18
and the A-row share is 3 of 32 GAP and 1 of 18 PARTIAL, leaving 29 GAP / 17 PARTIAL. With the WS-2
toolbar corrections applied in the `cubi-eng-admin` worktree (§9) the same file reads 74 MATCH /
31 GAP / 18 PARTIAL. Counting is done with
`awk -F'\t' 'NR>1{c[$13]++} END{for (k in c) print k, c[k]}' help-toolbar-parity.tsv`; a plain text
search over the file over-reports, because those words also appear inside evidence prose.

## 5. What this GAP does not block

- Chapters 1-11 and 13 of the Help, and the four companion guides (User, Reporting,
  Visualizer, Licensing), remain auditable and are being audited from the committed copies.
- The Help chapter 12 "Administration" topics are **not** wholesale blocked: the command
  inventory (menus, windows, keys, gates) is Help-owned and stays in scope. Only the
  administrative-semantics rows A1-A9 above wait on G57530-01.
- Nothing in the product is to be built "to look complete" while the source is absent.

## 6. Closure procedure

1. Obtain G57530-01 (84 pages, 9 Oct 2026) and record its SHA-256.
2. Add `docs/reference/help/administration-v26/{pdf,pages.txt,outline.json}` produced by
   `python tools/index_v26_references.py --source "<folder>"`.
3. Re-run `node docs/qa/tools/v26-help-parity-audit/build-toolbar-parity.mjs` and update the
   verdicts for A1-A7 with cited printed pages.
4. Rebuild the coverage ledger (`build-help-coverage-matrix.mjs`) and refresh the counts.
5. Close this document with a dated verdict table; keep the row history, do not overwrite it.

## 7. Non-claims

- No row above is marked MATCH or PARTIAL on the strength of the Administration Guide.
- The MATCH rows (A2, A3, A5) assert navigation and the stored surface that exists today, not
  the full administrative behaviour the missing guide defines.
- The absence evidence in §2 was collected on 2026-12-03 from this checkout and the local
  source folder; it is reproducible with the commands shown.

## 8. Closure record (2026-12-04)

The source was downloaded from the official Oracle URL, verified and committed; the
dependent rows were then re-audited against it. The full 24-row verdict table is in
[`CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md`](CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md).

| Field | Verified value |
| --- | --- |
| Official source | `https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-admin/p6-professional-administration-guide.pdf` |
| Document ID / date | G57530-01 / October 2026 (footer: October 9, 2026) |
| Pages | 84 (form-feed count of `pages.txt`; matches the 84-page length in the source register) |
| Bookmarks | 132 / 132 resolved |
| File size | 533,607 bytes |
| PDF SHA-256 | `2d89d2f798ee1b338c2b40407e05de8071d3b464be502ebf80d66754465bac26` |
| `pages.txt` SHA-256 | `fddfd67b2b39a3db64ebd9d104f2f4d521c89285f0842e96ee26ea16235c2414` |
| Committed path | `docs/reference/help/administration-v26/` |

This section supersedes the `OPEN` status, not the historical absence record above.
No dependent row was promoted merely because the source arrived: A1-A7 and the 25
Chapter 12 rows keep the verdict their implementation and tests support.

## 9. 2026-12-05 WS-2 amendment (which A-rows the merged work moved)

§4 stays the 2026-12-03 absence record. Measured against main after PR #2277, #2279, #2280,
#2281, #2283 and #2284 merged, four of its rows no longer describe the product; the ledger holds
the corrected text (the toolbar verdicts live in `toolbar-verdicts.tsv`, which the WS-2 branch
`feat/eng-admin-module-access-enforcement` edits), and this table only records what changed and
why, so the historical body stays readable:

| Row | 2026-12-03 | Now | What moved it |
| --- | --- | --- | --- |
| A1 `:10` Admin > Security Profiles | PARTIAL | **MATCH** | PR #2277 ships the editable profile dialog; `tests/test_security_profiles_v26.py::test_admin_creates_and_edits_a_profile_with_the_auto_select_closure`, `::test_catalogue_matches_the_guide_counts_and_order`, `::test_seed_ships_the_two_locked_superuser_profiles`, `::test_catalogue_pages_stay_inside_the_documented_sections`; menu row enabled at `workspace-desktop-shell.ts:1155` |
| A4 `:13` Admin > Currencies | GAP | **MATCH** | PR #2280 ships the currency dictionary, rates and appearance fields (`administration_persistence.py:816-832` `AdminCurrency` with appearance fields `:826-829`, store CRUD `:1450-1496`; `administration_api.py:462-607`); `tests/test_admin_currencies_v26.py` (five named tests); menu row enabled at `:1159` |
| A8 `:9` Admin > Users | DOCUMENTED_DIVERGENCE ("user administration ships in Global Administration") | **PARTIAL** | PR #2279 put an Admin > Users window on the Engineering side (`apps/web/src/workspace-administration.ts:6944` renderUsers, `src/construction_pm/user_directory.py:1072` set_modules), so the divergence label is gone. Still PARTIAL for what the guide adds: LDAP import (G57530-01 pp.73-74), the Project Access tab (pp.75-76), the OBS responsible-manager assignment (p.59 step 5, p.75 step 4) |
| A10 K107 | BLOCKED ("the editable profile dialog is recorded missing") | **reason stale, cell unchanged** | The dialog exists now, but `CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv`/`.md` are both generated from the stage-41 browser probe by `build-key-matrix.mjs` (`:1015-1016`); K106/K107 change only when that probe is re-run. Not hand-edited, and not closed - see closure §7 |

A2, A3, A5, A6, A7, A9 keep their recorded state. The Chapter 12 side of the same re-audit is in
closure §5 (7 MATCH / 6 PARTIAL / **17 GAP** over **30 rows** after the §4 row-set correction; the second 2026-12-05 pass read 7/5/13 over 25 rows and the first 4/7/14). The five added rows are listed in closure §8.3 - they were never audited before, so this is coverage the ledger was missing, not a verdict that moved.
