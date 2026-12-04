# 10 — Implementation handoff

**Status:** Proposal for a future, separately approved implementation. No production file is
changed by this branch.

## 1. Current production surface (observed)

| Area | File(s) | Current behaviour |
|---|---|---|
| Brand anchors and shared CSS | `apps/web/styles.css` | Registers `--cubi-deep-navy`, `--cubi-engineering-blue`, `--cubi-copper-orange`, `--cubi-brushed-titanium`; Inter/Vazirmatn stack; a 10k-line component sheet |
| Workspace themes | `apps/web/src/workspace-theme.ts` | Six skins: classic, modern, graphite, arctic, copper, midnight; `data-cubi-theme` + `data-cubi-color-scheme` |
| Shell | `apps/web/app.html` | Dense P6-like desktop shell: top bar, icon toolbar, activity grid, Gantt, tools rail, details grid |
| Enterprise | `apps/web/enterprise.html`, `src/enterprise*` | Separate enterprise pages |
| AI | `apps/web/ai-workbench.html`, `src/ai-*` | Assistant surfaces |
| Brand tests | `apps/web/src/cubi-visual-system.test.ts`, `cubi-brand-assets*.ts` | Guard anchors, logo references, palette |
| Public site | `apps/web/index.html` | Marketing site and login entry |

The existing six themes are **presentation skins**. The proposal keeps that architecture but
introduces semantic tokens beneath it and maps only two complete themes plus context accents.
Whether to keep all six skins is a product decision (D-07).

## 2. Mapping

### Tokens
1. Introduce `tokens.css` (or a `:root` layer at the top of `styles.css`) with the semantic
   tokens from `design/cubi-prototype/assets/css/tokens.css`.
2. Keep the registered brand anchors exactly as they are. Add derived semantics as a new
   layer; do not delete the anchors that `cubi-visual-system.test.ts` guards.
3. Map existing theme attributes:
   - `classic`, `arctic` → Titanium Light surface tones with Engineering accent.
   - `graphite`, `midnight` → Deep Navy Dark tokens.
   - `copper` → keep as an Enterprise/executive accent, not a global theme.
   - `modern` → retire or keep as a marketing skin; it should not create a second component
     language.
4. Add a context attribute (e.g. `data-cubi-context="engineering|enterprise|scenario|ai"`)
   that only sets `--cubi-context-accent` and the kicker/active-nav colour. Do not fork
   status colours by context.

### Typography
- Self-host Inter and Vazirmatn woff2 (OFL). Keep the current `font-family` fallback chain.
- Replace fixed px with the scale; enforce the 12.5px floor in compact grids.
- Add `font-variant-numeric: tabular-nums` globally to data cells and `.num`-like classes.

### Shell and components
| Prototype component | Production target |
|---|---|
| Top bar / environment switcher | `app.html` top bar, replacing the icon toolbar with contextual tools |
| Rail + bottom mobile nav | New shared navigation shell; preserve deep links |
| Activity grid | Existing activity renderer; replace colours with tokens, add summary/selection bar semantics |
| Split + resizer | Existing Gantt/table split; add keyboard resize and RTL-aware direction |
| Gantt | Existing Gantt renderer; apply bar/baseline/critical tokens, stripe pattern, today token, LTR scroll fix |
| Drawer | Existing details panel; convert to drawer with tabs and focus trap |
| Context menu | Existing menu system; add disabled reasons |
| Dialogs | Existing modals; adopt confirmation anatomy |
| Enterprise summary | `enterprise.html`; apply copper context, do not alter permissions |
| Scenario | Existing scenario views (if any) or new comparison view; keep simulation label |
| Reports | Existing report output; add paper layout, metadata, print CSS |
| AI | `ai-workbench` / assistant chrome; adopt evidence/uncertainty/proposal; retire mascot per D-02 |

## 3. Staged adoption

**Stage 0 — audit and guardrails (no visual change)**
- Add token files and a lint/snapshot test that every new colour comes from a token.
- Record current screenshots for the surfaces to be touched.
- Confirm the six-theme product decision (D-07).

**Stage 1 — tokens and typography (low risk)**
- Introduce semantic surface/text/status tokens mapped to current values.
- Self-host fonts; enforce tabular numbers; no layout change.
- Verify contrast in both themes with the same 17-pair matrix.

**Stage 2 — shell and Engineering grid**
- Replace the legacy icon toolbar with contextual toolbar + layout menu.
- Apply table density/selection/summary/critical recipes.
- Keep column behavior and saved layouts unchanged.
- Add the details drawer as an alternative to the bottom grid; preserve deep links.

**Stage 3 — Gantt**
- Apply bar/baseline/critical/today tokens and stripe pattern.
- Fix RTL scroll origin and resizer direction.
- Add keyboard focus to bars; keep scheduling logic untouched.

**Stage 4 — Enterprise, Scenario, Reports**
- Enterprise: KPI strip, portfolio table, heatmap, attention list; read-only labels.
- Scenario: assumptions + comparison; keep simulation labelling and confirmation.
- Reports: paper layout + print CSS; validate A4 pagination.

**Stage 5 — AI assistant**
- Evidence anatomy, citations, uncertainty, proposal + confirmation.
- Remove mascot usage; define a neutral mark.
- No backend execution until permissions/audit are designed.

**Stage 6 — mobile**
- Bottom navigation, activity cards, full-screen drawer, scrollable Gantt.
- Do not claim parity for editing workflows.

## 4. Token naming rules for implementation

- Never introduce a raw hex in a component. Use `--cubi-*` semantic tokens.
- Status text and solid fills stay separate (`danger` vs `danger-solid`).
- Context accents use `--cubi-context-accent`; components do not branch on environment.
- Logo cyan is not imported into UI tokens.
- Density is a data attribute on the root, not a component prop.
- RTL uses logical properties; no duplicated styles.

## 5. Acceptance checklist

- [ ] Registered brand anchors unchanged; logo tests pass.
- [ ] Derived tokens reviewed and approved (D-01, D-06).
- [ ] Light and dark fully tokenized; no unexplained hex in new CSS.
- [ ] Contrast matrix passes AA in both themes.
- [ ] EN LTR and FA RTL pass on table, Gantt, drawer, dialog, report.
- [ ] Keyboard: palette, filter, sort, views, resizer, drawer, dialogs, menu.
- [ ] Mobile: no page overflow; cards; bottom nav; Gantt reachable.
- [ ] No change to scheduling calculations, permissions, auth, data.
- [ ] Report print matches the paper layout and paginates cleanly.
- [ ] AI answers cite the same data as the grid; no write without confirmation.
- [ ] Existing deep links, saved layouts and routes preserved.
- [ ] Feature flags or a preview route used for staged rollout; production untouched until
      explicit approval.

## 6. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Professional users rely on the dense icon toolbar | Add a command palette and context menus before removing icons; keep keyboard accelerators; run task-based usability tests |
| Six themes fragment the product | Freeze new skins; map old skins to two bases + context; provide a deprecation plan |
| RTL regressions in a large stylesheet | Logical properties, visual regression at 1440/1024/430 in both directions |
| Token churn breaks tests | Keep anchors, add a token lint and a snapshot for computed values |
| Mobile expectations exceed capability | State “review/inspect” scope in release notes; keep editing desktop-first |
| Logo on dark backgrounds | White plate until an authorised variant exists (D-03) |
| AI trust | No execution in phase 1; evidence and confirmation mandatory |

## 7. Known gaps

- No code has been merged; this is a design proposal and a standalone prototype.
- High-fidelity AI-generated design assets (if desired) are not part of this package.
- Full locale coverage beyond EN/FA is specified, not rendered.
- No performance/virtualization work for large schedules.
- No backend, model, permission or audit implementation.
