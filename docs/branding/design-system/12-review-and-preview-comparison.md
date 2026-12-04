# 12 — Review summary and official-preview comparison

**Mission status:** complete for the design-system package and clickable prototype; **not**
merged, deployed or promoted to production.  
**Branch:** `docs/cubi-global-design-identity-experience-system`  
**PR:** [#2254](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2254)
against `main` — open, mergeable, **not merged**. The design package and prototype are in
commit `6470dc8` on this branch.

## 1. What was built

A complete design-system package and a working prototype, all under a dedicated worktree:

- Semantic token system in CSS and machine-readable DTCG JSON, with two complete themes,
  four context accents, three densities, chart and Gantt tokens.
- Typography and localization rules with self-hosted Inter/Vazirmatn, tabular numbers,
  locale formatting and RTL/LTR behavior.
- Component catalogue covering shell, navigation, tables, Gantt, split panes, drawer,
  dialogs, forms, menus, toasts, charts, calendars and AI surfaces.
- Six environment specifications and a full AI assistant interaction contract.
- A zero-dependency clickable prototype with 15 routes and 24 demo parameters.
- 28 rendered screens, a print PDF, a contrast matrix, and automated interaction evidence.
- Handoff plan, decision log and this review.

## 2. Tools actually used — and not used

| Tool / capability | Availability | What happened |
|---|---|---|
| Qoder agent (files, shell, browser validation) | Available | Used for reading, implementation, self-hosted assets, Chromium/Playwright validation, PDF generation |
| Qoder **Design Workspace — High Fidelity** | **Not available in this session** | Not used; no AI-rendered high-fidelity boards were produced |
| Qoder **Design Planning** | **Not available** | Not used |
| Qoder **Auto Style Reference** | **Not available** | Not used |
| Qoder Sites / Sites Workbench | Present but site-bound | Inspected capability, did not create or publish a site. No public deployment. |
| Canvas artifacts | Not needed | Not used; the deliverable is a repo prototype |
| Headless Chrome + Playwright-Core | Available | 26 interaction assertions, 11 mobile/a11y assertions, 28 screenshots, console capture |
| Official Vercel preview | Read-only visual reference | Public `/login` page captured (HTTP 200); **no login attempted**, no preview configuration or data touched |

This is stated explicitly because the mission asked not to claim Design Workspace usage when
it is absent. The prototype is code-based and runnable.

## 3. Official-preview comparison

Reference: [`evidence/reference/official-preview-login-2026-12-04.png`](evidence/reference/official-preview-login-2026-12-04.png)
(public login page; title “CUBI Workspace — ورود”; Persian UI; 10 language options).
Authenticated product screens were not accessed; the comparison for operational screens uses
the repository’s existing reviewer screenshots and current code.

### 3.1 What is preserved

- Deep Navy, Engineering Blue, Copper Orange and Brushed Titanium are intact.
- Persian UI uses Vazirmatn and correct RTL form layout.
- The canonical logo is the same asset; no redraw or recolour.
- The calm, professional tone and the white-card-on-navy brand moment are preserved.
- Blue primary action and copper executive accent remain the palette’s two roles.

### 3.2 Key differences

| Area | Official preview / current product | Prototype proposal | Why |
|---|---|---|---|
| Login screen | White card on a navy gradient, blue “ورود” and copper “ثبتنام” buttons, logo inside card | No login screen in the prototype (environment scope) | Login is authentication, not one of the six product environments; not invented |
| Copper usage | Copper is used for a primary sign-up CTA | Copper is reserved for Enterprise hierarchy and selected scenario action; primary actions are blue | Mission says copper is an executive accent, not a general action/warning colour. **Conflict recorded** (D-08); the marketing CTA may be a deliberate exception |
| Logo treatment | Logo lockup sits inside the card, quite small | Header shows the same lockup on a white plate; dark theme keeps the plate | Only authorised asset is white-matted; a transparent/dark variant needs brand approval (D-03) |
| Shell density | Dense P6-like menu bar and a long icon toolbar; green WBS bands; right tools rail; bottom details grid | Calmer contextual toolbar, no green banding, critical pattern + red, copper today line, right details drawer | Reduces visual noise while preserving compact 29px professional density |
| Themes | Six workspace skins (classic, modern, graphite, arctic, copper, midnight) | Two complete base themes + four context accents | Prevents component fragmentation; product decision on migrating skins is open (D-06/D-07) |
| RTL Gantt | Screenshots show mirrored table/chart context; current scheduling conventions vary | Table mirrors; Gantt stays chronological LTR; scroll container forced LTR so it opens at project start | Reading time backwards is unsafe for engineering; this is a deliberate, documented rule |
| Details | Bottom grid with many tabs | Side drawer with four primary tabs, evidence note, read-only footer | Keeps the Gantt visible while inspecting; mobile becomes full-screen |
| Mobile | Desktop-first shell | Purpose-built activity cards, bottom navigation, full-screen drawer, scrollable Gantt | A 13-column table at 430px is not usable; review tasks remain possible |
| AI | Existing assistant chrome and cartoon avatar asset | Geometric C mark, evidence table, uncertainty, proposal + confirmation, no mascot | Mission requires a professional, non-mascot, evidence-led assistant (D-02) |
| Brand philosophy | Not visible in login | One understated line on Workbench, localized | Mission allows selected brand moments, not every screen |
| Reports | Existing report views | Paper layout with metadata, legends, footnotes, A4 print CSS | Formal, evidence-led output with explicit provenance |

### 3.3 Risks of the differences

1. Users of the current desktop shell may miss the menu bar/shortcut density. Mitigation:
   command palette, keyboard accelerators, and task-based usability testing before removing
   the toolbar.
2. The copper CTA in the public login conflicts with “copper is not a general action”. Decide
   whether marketing CTAs are an approved exception (D-08).
3. Migrating six skins to two bases is a visible user change. Keep saved theme preferences
   mapped or provide a compatibility period (D-07).
4. The logo white plate is visually heavier in dark mode; a brand-approved variant is needed.
5. Mobile review-only scope must be stated in release notes to avoid parity expectations.

## 4. Validation matrix

| Check | Method | Result | Evidence |
|---|---|---|---|
| Spec and PR read in full | 466-line spec, brand doc, PR #2254 metadata | Complete | This branch, `docs/branding/…` |
| Worktree isolation | Separate `cubi-design-wt`; main worktree untouched | Pass | `git worktree list`; main still on `feat/2047…` |
| 28 screens render | Chromium 1440/1024/430 | Pass | `evidence/screens/01…28` |
| Console/page errors | Playwright listener on every route | **0** | Capture output (27 screenshots, 0 errors) |
| Interaction suite | 26 assertions | **26 pass** | Filter/sort/views/drawer/dialog/theme/lang/palette/scenario/AI |
| RTL dialog containment | Persian scenario dialog bounding box | Pass (fully on screen) | Interaction suite |
| Mobile language access | More-actions sheet → English | Pass (sheet centred, RTL→LTR) | Interaction suite + `28-mobile-menu-fa-dark.png` |
| Mobile/tablet/a11y suite | 11 assertions | **11 pass** | Cards, no overflow, full-width drawer, Gantt reachable, tablet rail, names |
| Accessible names | Scan of buttons/links/inputs/selects | Pass | Engineering screen |
| Single h1 | DOM query | Pass | Engineering screen |
| Logo alt text | DOM query | Pass | Header |
| Contrast | 17 pairs × 2 themes, computed CSS | **34/34 AA** | `evidence/contrast-results.json` |
| Print | A4 PDF | Pass | `evidence/reports-monthly-nwx2-en.pdf` |
| Official login | Public GET + screenshot | HTTP 200, no auth | `evidence/reference/…png` |
| Production changes | `git status` in main worktree | None | Only untracked design/docs in the isolated worktree |
| Merge/deploy | Not performed | N/A | PR open, no merge |

Commands used for reproduction are documented in [08](08-prototype-guide.md). The browser
suites live outside the repository (temporary tooling) so no test dependency is added to the
product.

## 5. Limitations and unverified items

- **High-fidelity visual design tooling:** not available in the session; no claim of use.
- **Authenticated preview:** not accessed. Comparison beyond the public login relies on
  repository screenshots and code, not a live authenticated walkthrough.
- **Screen readers / real devices:** NVDA/JAWS/VoiceOver and physical tablet/phone testing
  were not performed.
- **Locales:** English and Persian are rendered end to end; the other eight languages are
  specified but not rendered.
- **Scenario arithmetic:** working-day arithmetic on fixed assumptions, not a scheduling
  engine, and clearly labelled.
- **AI:** no backend, model, retrieval, execution, audit or permission integration.
- **Scheduling writes:** drag, relationship edit, baseline set and delete are disabled.
- **Enterprise:** flat demo portfolio; no invented org hierarchy or role model.
- **Logo:** dark-theme presentation depends on a white plate until an authorised variant.
- **Existing cartoon avatar:** conflicts with the AI specification; retirement is an open
  brand decision.
- **Large schedules:** no virtualization or performance test beyond 17 rows.
- **Production parity:** explicitly not claimed.

## 6. Explicit statement of production changes

**None.** No production page, shared component, style, runtime, database, migration, seed,
auth, permission, role, project data, scheduling calculation, calendar, import/export or
Enterprise model was modified. The canonical logo is copied into the prototype but not
changed. The branch adds documentation and an isolated `design/cubi-prototype` directory
only. Nothing is merged or deployed.

## 7. Remaining work

**Blocking for promotion (owner decisions)**
- D-01 token approval; D-02 assistant identity; D-03 logo on dark; D-04 Jalali policy;
  D-06/D-07 theme catalogue; D-08 copper CTA conflict.

**Required before production implementation**
- Translate the prototype rules into the existing `apps/web` components via the staged plan.
- Add token linting and visual regression in CI.
- Add drag/keyboard parity for Gantt and production virtualization.
- Implement print pagination against real report templates.
- Define AI backend, citations, audit and permissions.

**Optional improvements**
- Add chart data-table toggles and Gantt arrow-key navigation.
- Add more locale screenshots (DE, AR, ZH, FR, JA, KO, RU, TR).
- Add a high-fidelity board if Design Workspace becomes available.
- Add automated axe-core checks once a test harness exists.
