# CUBI design-system prototype

A zero-dependency, clickable demonstrator of the CUBI Global Design Identity. Synthetic
data only. No production connection, no writes, no network requests.

```bash
node serve.mjs 4173
# http://127.0.0.1:4173/
```

Why a server: the app uses ES modules; `file://` blocks them in Chrome.

## What is inside

- `index.html` — shell, logo, icon sprite, top bar, rail, status bar.
- `assets/css/tokens.css` — brand anchors, semantic tokens, light/dark, contexts, density,
  typography, motion. Fonts are self-hosted.
- `assets/css/app.css` — components, tables, Gantt, split panes, drawer, dialogs, reports,
  AI surfaces, responsive and print rules.
- `assets/js/i18n.js` — EN/FA strings, `Intl` formatters, working-day helper.
- `assets/js/data.js` — synthetic Northwind Rail project, WBS, activities, portfolio,
  scenario, report series. Every person, cost and date is invented.
- `assets/js/charts.js` — SVG line/bar/waterfall/sparkline primitives.
- `assets/js/screens-core.js` / `screens-other.js` — screen templates.
- `assets/js/app.js` — hash router, state, overlays, keyboard, interactions.
- `tokens/cubi.design-tokens.json` — machine-readable semantic tokens.
- `assets/brand/cubi-platform-logo-primary.svg` — unmodified canonical logo copy.

## Useful URLs

```
?screen=workbench&theme=light&lang=en&device=desktop
?screen=engineering-activities&theme=dark&lang=fa&drawer=A220
?screen=scenario&theme=dark&lang=en
?screen=assistant&theme=light&lang=fa
?screen=system&theme=light&lang=en
```

`screen` is an initial route only; navigation takes over afterwards. Other parameters:
`density=compact|standard|comfortable`, `assistant=1`, `motion=reduced`.

## Boundaries

- The prototype is read-only. Add/edit/delete, baseline changes and AI actions are disabled
  or explained; confirmations state that nothing is written.
- Scenario arithmetic is illustrative working-day addition, not a scheduling engine.
- Do not deploy this directory as the product or publish it as an official site.
- The full rationale and handoff are in `docs/branding/design-system/`.
