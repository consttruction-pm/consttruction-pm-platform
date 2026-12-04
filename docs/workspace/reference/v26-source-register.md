# Version 26 Documentation Source Register for CUBI

- Epic: [#1722 - Complete CUBI window build catalog and Version 26 requirements traceability](https://github.com/consttruction-pm/consttruction-pm-platform/issues/1722)
- Baseline repository commit: 49201ddfbec83550e7147ce2fa3cc961e39eef55
- Purpose: use the official Version 26 documentation set as a controlled design and behavior reference for the single CUBI Visual Workspace.
- This file records source identity and applicability. It does not copy Oracle documentation or grant rights to redistribute it.

## 1. Authoritative official documents

| Priority | Official source | Document ID / date | Length | Use in CUBI |
|---|---|---|---:|---|
| Primary | [P6 Professional Help - PDF](https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-help/p6-professional-help.pdf) | G57535-02 / 9 Oct 2026 | 815 PDF pages | Primary inventory for workspace, menus, command enablement, toolbars, windows, dialogs, operations, shortcut menus, layouts, tables, Gantt, networks, tracking, profiles, reports, global change and administration entry points. |
| Supporting | [P6 Professional User Guide - PDF](https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-user/p6-professional-user-guide.pdf) | G57529-01 / Oct 2026 | 266 PDF pages | End-to-end project-management workflows, examples, project setup, WBS, activities, resources, progress, baselines, scheduling, grouping/filtering and layout usage. |
| Supporting | [P6 Professional Administration Guide - PDF](https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-admin/p6-professional-administration-guide.pdf) | G57530-01 / 9 Oct 2026 | 84 PDF pages | Administrative preferences, limits/configuration, dictionaries/categories, currencies, financial periods, users, security profiles and resource security. |
| Supporting | [P6 Professional Reporting Guide - PDF](https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-reports/p6-professional-reporting-guide.pdf) | G57532-01 / Oct 2026 | 47 PDF pages | Report authoring, data selection, layout, running and distribution behavior. |
| Supporting | [P6 Visualizer Help - PDF](https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-viz-help/p6-visualizer-help.pdf) | G57536-01 / Oct 2026 | 77 PDF pages | Advanced Gantt, time-scaled logic diagrams and schedule comparisons. |
| Supporting | [P6 Professional Licensing Information User Manual - PDF](https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/pro-help/p6-professional-licensing-information-user-manual.pdf) | Oct 2026 | 16 PDF pages | Entitlement identity only: licensed products, restricted-use licenses, prerequisite products and third-party notices. It defines no window, menu, command or calculation, so it is never cited as behavioral parity evidence — it is the authority only for a *genuine* license/entitlement-based disabled state. |

Official release index: [Version 26 - All Guides](https://docs.oracle.com/en/industries/construction-engineering/primavera-p6-professional/26/books.html).

### 1.1 Durable local copies (what the audit actually reads)

Every session reads the committed copy, never a re-upload, so a cited page number
means the same page in every report. Rebuild with
`python tools/index_v26_references.py --source "D:/کنترل پروژه"`.

| Document | Committed copy | SHA-256 | PDF pages | Bookmarks resolved |
|---|---|---|---:|---:|
| P6 Professional Help | `docs/reference/help/engineering-v26/P6_PROFESSIONAL_HELP_G57535-02.pdf` | `0746e8521d9f3bac85b1b6c4ec7fabfd139cc4bf79ae59b03a1a3ee1f8e9dc0b` | 815 | 988 / 988 |
| P6 Professional User Guide | `docs/reference/help/user-guide-v26/p6-professional-user-guide.pdf` | `4099c44a3010a1e6b3cb15cebc33ed1fc37784d08f2763a7558811d660a408ad` | 266 | 558 / 558 |
| P6 Professional Administration Guide | `docs/reference/help/administration-v26/p6-professional-administration-guide.pdf` | `2d89d2f798ee1b338c2b40407e05de8071d3b464be502ebf80d66754465bac26` | 84 | 132 / 132 |
| P6 Professional Reporting Guide | `docs/reference/help/reporting-guide-v26/p6-professional-reporting-guide.pdf` | `1ec06410bec53db4b72248e850b9b11ddd055b434abfc6ad2381666ba603454c` | 47 | 99 / 99 |
| P6 Visualizer Help | `docs/reference/help/visualizer-help-v26/p6-visualizer-help.pdf` | `4afa485acecd53bc5e28bbc0dbd3662cf15b81fce0a775f370851f58588d36f4` | 77 | 49 / 49 |
| P6 Licensing Information User Manual | `docs/reference/help/licensing-v26/p6-professional-licensing-information-user-manual.pdf` | `f204d64adeaf4d849ae021766cda5f32a7f29f182b9c6447785ecbd25b7154ca` | 16 | 15 / 15 |

Each directory carries `pages.txt` (the `pdftotext -layout` text layer, `\f`
between pages) and `outline.json` (the PDF bookmark tree in the same schema).
Page counts above were measured from the files themselves and agree with the
documented lengths in the table at the top of this section, which is the check
that a copy is the right edition and not a look-alike.

`Bookmarks resolved` means: the bookmark entry carries a `page` taken from the
PDF's own destination. An entry whose destination cannot be resolved is kept in
`outline.json` without a `page` key and is not counted as resolved, so the two
numbers are *resolved / total*. Every committed outline resolves all of its
bookmarks; the totals were re-measured from the committed files with
`qpdf --json <pdf> | grep -c '"title"'` and `python tools/help_pdf_lookup.py
docs` (which prints `bookmarks=resolved/total`): 988/988, 558/558, 132/132,
99/99, 49/49, 15/15. The earlier 555/558, 94/99, 44/49 and 10/15 rows predated
that check and are corrected here.

The Administration Guide was added on 2026-12-04 from the official Oracle PDF;
its text layer (`pages.txt`, Latin1 `-layout`), bookmark outline and the per-row
re-audit are recorded in
`docs/qa/CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md`.

The bookmark tree was validated against the already-committed Help outline
before any new document was trusted: reproducing 988 of 988 titles, depths and
page numbers from `engineering-v26/outline.json` exactly.

### 1.2 Closed gap in the local set (2026-12-04)

**The P6 Professional Administration Guide (G57530-01, 84 pages) was registered as
authoritative above but absent from the local reference folder until 2026-12-04.**
It is now downloaded from the official Oracle URL, verified (Document ID G57530-01,
October 2026, 84 pages, 132 bookmarks, SHA-256
`2d89d2f798ee1b338c2b40407e05de8071d3b464be502ebf80d66754465bac26`), committed
under `docs/reference/help/administration-v26/` and indexed. No other v26 document
covered its subject matter; the dependent rows were:

- Administrative preferences, limits and configuration.
- Dictionaries and categories — the `dict.resource-codes` / `dict.project-codes`
  GAP rows in `docs/qa/tools/v26-help-parity-audit/help-toolbar-parity.tsv`.
- Currencies and financial periods — the unpopulated Application-tab options
  recorded as DOCUMENTED DIVERGENCE in
  `docs/qa/CUBI_V26_USER_PREFERENCES_PARITY_2026-12-03.md`.
- Users, security profiles and resource security — the role/permission rows.

The document is now the authority for these semantics, but only the Chapter 12
verdict rows named in
[`CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md`](../../qa/CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md)
were re-audited in this change. No row was promoted merely because the source
became available: each re-audited row keeps its verdict with the guide's exact
section/page and the implementation and test evidence that still decide it.

The earlier absence register is retained as history at
[`CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md`](../../qa/CUBI_V26_ADMIN_GUIDE_GAP_G57530-01_2026-12-03.md);
its `OPEN` status is superseded by the closure record above.

## 2. Source authority and precedence

1. Use the current Version 26 English Help as the primary source for window, menu, toolbar, dialog, command and interaction inventory.
2. Use the Version 26 User Guide to clarify the full user workflow and examples; it does not replace command-level Help coverage.
3. Use Administration, Reporting and Visualizer guides for their distinct areas. Do not assume that a capability described in a companion product is automatically part of the core Activities window.
4. When a Help feature is marked Professional-only, EPPM-only, database-only, role-dependent or connection-dependent, record that applicability. Do not silently treat it as universally available.
5. For calculation semantics, the relevant Version 26 Help/User Guide sections must be cross-checked against current Version 26 API/schema documentation and CUBI's own approved shared-core contract. A UI guide is not sufficient evidence of numeric calculation parity.
6. If official documents disagree, record both references, identify release/date, and resolve the conflict before implementation. Never use screenshots from older releases as proof of Version 26 behavior.

## 3. Help chapter map and implementation use

The primary Help contains a 24-page contents section and the following functional groups. Printed page numbers below refer to the page numbers printed within the named chapter, not the PDF viewer page counter.

| Help area | Principal coverage | CUBI work packages |
|---|---|---|
| Welcome / Getting Started | Workspace basics, symbols, main windows, hint help, status/layout bars, window details, shortcut menus, multi-selection, hot keys, menus/toolbars | Global shell, window lifecycle, command registry, context menus, keyboard behavior |
| Working with Toolbars and Menus | File, Edit, View, Project, Enterprise, Tools, Admin and Help menus; command descriptions, enabled windows, shortcut keys, matching toolbar icons; toolbar families and customization | Menu map, toolbar groups, command availability and icon inventory |
| Structuring Projects | EPS, WBS, OBS, project/resource/activity codes, code colors, UDFs, calendars, resources, roles and resource curves | Projects, Business Domains, WBS, responsibility structure, dictionaries, calendars, resources and roles |
| Working with EPS | Project identity, dates, defaults, status, leveling priority, activity defaults and critical threshold | Project Details and project defaults |
| Developing Projects | Activity creation/types/dates, activity table/network, relationships, resource/role assignment, curves, costs/expenses, steps, notebooks and global change | Activities, Gantt, Network, Activity Details, assignments, expenses and editing tools |
| Managing Projects | Budgeting, baselines, updating/progress, actuals, EVM, schedule, float/critical paths, constraints, resource leveling, issues, thresholds, risks and documents | Schedule, Progress, Baselines, Cost, Resources, Issues, Risks, Thresholds and Documents |
| Customizing Activity Layouts | Layout lifecycle, Activity Details customization, Activity Table columns/fonts/colors/row height, Gantt bars/timescale/labels/legend/relationships/data date, network and trace logic, usage charts and spreadsheets | Full per-window layout system and every Activities top/bottom view |
| Tracking Projects | Tracking layouts, sharing/import/export, top/bottom pane visibility, columns, filtering, Gantt charts, profiles and spreadsheets | Tracking and monitoring windows |
| Grouping, Filtering and Summarizing | Grouping by field/hierarchy/WBS path, sort levels, grouping band presentation, expand/collapse, filters, summaries and totals | Reusable filter/group/sort engine shared by every applicable window |
| Publishing Project Web Sites | Project site setup, content selection and publication | Map only where CUBI has an approved publishing/export requirement |
| Tools | External tools, reporting, visualizer, timesheets/status updates where applicable, summary services, jobs, global change and period performance | Tools menu and dedicated tool windows |
| Reference / Security / Integration | Multiple projects, remote projects, offline/online behavior, security and product-specific integrations | Import/export, offline, access control and interoperability boundaries |

## 4. Command catalog evidence

The Help explicitly states that its menu reference tables describe each command's function, the active windows in which it is enabled and the toolbar containing its corresponding icon. It identifies File, Edit, View, Project, Enterprise, Tools, Admin (where applicable) and Help menus.

The CUBI mapping must preserve the useful command capability while using CUBI product vocabulary:

| Reference command family | CUBI menu family | Required treatment |
|---|---|---|
| File | Workspace | Project lifecycle, open/close, import/export, print and recovery actions that are supported by CUBI services |
| Edit | Edit | Selection-aware add/edit/delete/copy/paste, assignments, relationship commands, find and bulk editing |
| View | View | Layouts, top/bottom panes, columns, filters, grouping/sorting, timescale, bars, zoom, expand/collapse, toolbars and tabs |
| Project | Project | Activities, WBS, assignments, baselines, documents, expenses, issues, risks and project-level views |
| Enterprise | Organization | Business Domains, portfolios, resources, roles, calendars, codes, UDFs, cost dictionaries and organization-level records |
| Tools | Tools | Schedule, resource leveling, reports, global change, period performance, validation and CUBI tools |
| Admin | Administration | Users, access profiles, permissions, system defaults, dictionaries, categories and audit/recovery controls |
| Help | Help | CUBI help, context help, keyboard shortcuts, documentation, release notes and About CUBI |

Do not expose vendor/product names, external logos, source URLs or trademarked labels in customer-facing CUBI menus, help or branding. Source citations stay inside engineering documentation.

## 5. Copyright and use boundary

The official PDFs contain restrictive copyright/licensing notices. This repository stores original CUBI requirements, paraphrased behavior descriptions, source document identifiers, links and page/section references. The six official PDFs are kept verbatim in the restricted `docs/reference/help/` audit tree so that a cited page resolves identically in every session; they are not redistributed, published or exposed to customers, and no Help page is republished as product content. Do not reproduce proprietary screenshots, or translate substantial passages verbatim. Use screenshots only when the project has a lawful right to use them and they are clearly marked as internal reference evidence. CUBI's UI, labels, visual identity, icons and help content must be its own work.

## 6. Evidence record protocol

For each requirement in the build catalog, record:
- Source document ID and date.
- Chapter, section and printed page or page range.
- CUBI window key, view/layout and screen region.
- Component/control/dialog/command identifier.
- Expected appearance and behavior written in original CUBI language.
- Data source, service contract and permission condition.
- Empty, loading, error, disabled, dirty and conflict states.
- Unit/component/browser test identifiers.
- Screenshot/video evidence identifier and tested commit SHA.
- Status and reviewer decision.

No row may be marked complete from a title, icon, menu label, visual mock or passing isolated unit test alone.
