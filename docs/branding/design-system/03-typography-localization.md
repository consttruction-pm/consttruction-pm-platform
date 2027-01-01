# 03 — Typography, localization and RTL/LTR

**Status:** Implemented in the prototype for English LTR and Persian RTL; remaining locales specified.
**Evidence:** `03-engineering-split-fa-dark.png`, `13-workbench-fa-dark.png`, `20-calendars-fa-light.png`, `22-reports-fa-dark.png`

## 1. Typefaces

| Role | Family | Weights | Source in prototype |
|---|---|---|---|
| Latin UI and data | **Inter** | 400, 500, 600, 700 | Self-hosted `woff2` subsets in `design/cubi-prototype/assets/fonts/` |
| Persian / Arabic script | **Vazirmatn** | 400, 500, 600, 700 | Self-hosted `woff2` subsets, with Latin fallback |
| Identifiers, IDs, shortcuts | System mono | 400 | No external dependency |

Both are OFL-licensed; licence texts are stored beside the files (`OFL-Inter.txt`,
`OFL-Vazirmatn.txt`). Production should self-host the same files and avoid a render-blocking
third-party request. The official product currently loads Vazirmatn from Google Fonts and
relies on a system fallback for Inter; moving to self-hosted Inter/Vazirmatn is recommended
in the handoff but is out of scope for this design branch.

## 2. Type scale

| Role | Size / line-height | Weight | Use |
|---|---|---|---|
| Display | 32 / 40 | 600–700 | Workbench greeting, report cover, brand moments |
| H1 | 24 / 32 | 600 | Page title |
| H2 | 20 / 28 | 600 | Section title |
| H3 | 17 / 24 | 600 | Card and region titles |
| Body large | 16 / 24 | 400 | Reading surfaces, onboarding |
| Body | 14 / 20 | 400 | Default UI |
| Table | 13 / 20 | 400–600 | Standard grids |
| Table compact | 12.5 / 18 | 400–600 | Engineering grids (hard floor) |
| Label | 12 / 16 | 500–600 | Form labels, buttons |
| Micro | 11 / 16 | 600 + 0.06em tracking | Uppercase metadata only |

Headings tighten letter-spacing slightly (`-0.011em`); micro labels expand it. The prototype
implements the scale as CSS custom properties and exposes it on the Design system screen.

## 3. Numbers and identifiers

- All numeric data uses `font-variant-numeric: tabular-nums` so columns align.
- Locale digits follow the locale by default:
  - English: `12,480`, `62%`, `20 Nov 2026`
  - Persian: `۱۲٬۴۸۰`, `۶۲٪`, `۲۰ نوامبر ۲۰۲۶`
- Activity IDs, WBS codes, contract numbers, currency codes and keyboard shortcuts stay
  **Latin** in every language and are isolated with `unicode-bidi: isolate` in RTL.
- Percent and currency signs attach to the formatted number; never concatenate a raw
  number with a translated unit without locale formatting.
- Durations in Persian use «روز» (day) rather than the Latin “d” to avoid bidi spacing
  artefacts.

## 4. Dates and calendars

- Schedule dates are **Gregorian** in the prototype for both languages, formatted with
  `Intl.DateTimeFormat` (`fa-IR-u-ca-gregory`). This keeps Engineering parity between the
  English and Persian views.
- Persian users often expect Jalali dates in reports. The current product does not define a
  schedule-date calendar policy. The prototype therefore **does not invent** one; Jalali
  display is recorded as open decision D-04.
- Week start: Monday for English; Saturday for the Persian calendar grid. The demo keeps a
  5-day Monday–Friday working week regardless of UI language, because the working calendar
  is a project-data decision, not a UI-language decision.
- `Intl.NumberFormat` and `Intl.DateTimeFormat` are the only formatters used; there are no
  hand-built date strings in screen markup.
- Time zone is displayed but not changed by the prototype (Europe/London, UTC+0).

## 5. RTL rules

### Layout
- Use CSS logical properties: `padding-inline`, `margin-inline`, `inset-inline-start/end`,
  `border-inline-start`. The prototype uses them for rails, drawers, table selection bars
  and split panes.
- The navigation rail moves to the right, the drawer opens from the left, and the table’s
  first column starts on the right.
- The split resizer direction is inverted in RTL: dragging left widens the table, and the
  grid columns are still the first two panes in DOM order.

### Iconography
- Directional icons mirror: chevrons, arrows, “next”, “back”.
- Non-directional symbols do not mirror: calendar, spark, warning, check, logo, Gantt
  diamonds.
- The Gantt timeline stays **LTR chronological** in Persian. The left pane table is RTL.
  This is a deliberate engineering convention (matching the current product’s scheduling
  tools) and avoids reading time backwards. The Gantt scroll container is explicitly
  `direction: ltr` so it opens at September, not at the end of the project.
- Charts keep LTR axes and time direction; legends and captions are localized.

### Mixed content
- Latin activity IDs inside Persian names are isolated. Column alignment remains end-aligned
  for numeric cells.
- The prototype includes a Persian activity name plus Latin ID in every row to test mixed
  direction.

### Expansion
- Persian strings are often 15–30% longer than English. Layout uses min/max widths, wrap
  where meaning is preserved, and ellipsis only for list cell names with a details path.
- Sidebar labels wrap to two lines at 9.5px; the rail never hides a destination.
- Toolbar groups wrap rather than clipping; mobile hides low-priority controls instead of
  producing a horizontal page scroll.

## 6. Locale scope

The product supports Persian, English, German, Chinese, Arabic, French, Japanese, Korean,
Russian and Turkish. The prototype demonstrates EN and FA end to end and is architected so
the same keys can be extended:

- One flat string catalogue per language (`assets/js/i18n.js`), no hardcoded screen copy.
- `dir` is derived from language, not environment.
- Locale formatters are centralized (`fmtDate`, `fmtNum`, `money`, `pct`).
- The business data (activity names, WBS names, risk descriptions) is bilingual objects,
  not concatenated strings.

**Remaining scripts** (German, Chinese, Arabic, French, Japanese, Korean, Russian, Turkish)
are not rendered in the evidence set. Arabic shares Vazirmatn and RTL; CJK needs dedicated
line-height tuning; Cyrillic is covered by Inter/Vazirmatn Latin-ext. This is listed as
unverified in the review.

## 7. Typographic do / don't

| Do | Don't |
|---|---|
| Use tabular numbers in every data table | Use proportional numerals in schedules |
| Keep 12.5px floor in compact mode | Shrink text to 10px to fit columns |
| Use the mono stack for IDs and codes | Translate activity IDs |
| Let Persian headings breathe with Vazirmatn | Force Inter onto Persian glyphs |
| Mirror directional icons | Mirror the Gantt timeline or the logo |
| Use logical CSS properties | Duplicate LTR/RTL stylesheets |
