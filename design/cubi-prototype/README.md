# CUBI design-system prototype

A zero-dependency, clickable demonstrator of the CUBI Global Design Identity. Synthetic
data only. No production connection and no backend calls — the only requests the page makes
are for its own static files.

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
- `assets/js/screens-eng.js` — the Engineering workspace: command bar, view bar, grid, Gantt,
  details drawer, relationships register, mobile cards.
- `assets/js/eng-model.js` — `buildRows`: the one row model shared by grid, Gantt and mobile cards.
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

- Project data is read-only. Add/edit/delete, baseline changes, drag-reschedule and AI actions
  are refused with the reason instead of being hidden, and confirmations state that nothing is
  written.
- The single exception is the clipboard on the Engineering grid: Copy/Cut → Paste and Delete
  change name, % complete and cost **in this browser session only**. Touched cells are marked,
  a session chip counts them with Undo beside them, and a reload restores the shipped values.
  Nothing leaves the page.
- Display state (theme, language, density, device in `localStorage`; collapsed branches, open
  toolbars and the active view in `sessionStorage`) is user preference, not data. Collapsed
  branches and toolbar visibility survive a reload; cell edits deliberately do not.
- Scenario arithmetic is illustrative working-day addition, not a scheduling engine.
- Do not deploy this directory as the product or publish it as an official site. This
  prototype's acceptance environment is its own local preview on
  `http://localhost:4173/#/engineering/activities`; the official product Preview, `main`,
  Production and the database are out of scope for this line.
- The full rationale and handoff are in `docs/branding/design-system/`.

## Functional acceptance harness

`docs/branding/design-system/evidence/engineering-prototype-checks.js` is the suite behind the
Help → Prototype matrix. It runs inside this page — no install, no build, no driver:

```js
// open http://localhost:4173/#/engineering/activities, paste the harness, then:
__cubiEngFresh();                    // clear stored prefs + session state + prior results
// reload, re-inject, then one phase at a time:
__cubiEngRun({ phase: "main" });     // 82 checks: structure, views, details/relationships, CPM block, clipboard, timescale drags, Customize Bar
__cubiEngRun({ phase: "reload" });   // persistence of collapsed branches, toolbars, command bar, session edits
__cubiEngRun({ phase: "mobile" });   // device switch → cards (workspace + WBS explorer), collapse, drawer, Gantt
__cubiEngRun({ phase: "rtl" });      // FA-RTL + dark, Gantt stays time-directed
__cubiEngRun({ phase: "nudge" });    // density reaches row height and cell padding
__cubiEngProgress();                 // { phase, count, total, done, pass, fail, stored, pageErrors }
__cubiEngResults();                  // [{ id, name, pass, detail, steps }] — steps = recorded clicks
```

Every check drives a real control (click, change, keydown, contextmenu, pointer drag) and reads
back the rendered DOM; a missing control is recorded as a failure rather than skipped, so a passing
id means the interaction actually happened. `13-help-parity-matrix.md` cites these ids, and
`build-engineering-prototype-matrix.mjs` fails if a cited id is missing or did not pass.

95 checks in total. Reload the page between phases — that reload *is* the persistence test — and run
the `reload` phase exactly once after it: `A82` resets the Command Bar for the phases that follow, so
a second pass would report the state the first pass consumed. The pure CPM engine is tested separately, without a browser: `node docs/branding/design-system/evidence/engineering-cpm-tests.mjs` (15 checks).
