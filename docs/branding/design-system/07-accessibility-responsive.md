# 07 — Accessibility and responsive system

**Baseline:** WCAG 2.2 AA. Target sizes follow 2.5.8 (24×24 CSS px minimum); primary
controls are 28–36px and mobile cards are at least 44px tall.

## 1. Contrast (measured, not claimed)

The token pairs below were measured from the rendered prototype in both themes. Full data:
[`evidence/contrast-results.json`](evidence/contrast-results.json). All measured pairs pass
AA for normal text at their intended size.

| Pair | Light | Dark |
|---|---|---|
| Primary text / surface | 17.26:1 | 14.62:1 |
| Secondary text / surface | 7.76:1 | 8.95:1 |
| Tertiary text / surface | 4.97:1 | 5.61:1 |
| Accent text / surface | 4.60:1 | 5.89:1 |
| On-accent / accent solid | 4.60:1 | 6.55:1 |
| On-copper / copper solid | 6.15:1 | 8.87:1 |
| On-danger / danger solid | 6.57:1 | 7.53:1 |
| Success / surface | 5.35:1 | 8.98:1 |
| Warning / surface | 5.42:1 | 10.00:1 |
| Danger / surface | 6.57:1 | 7.05:1 |
| Badge text / soft background | 4.72–5.75:1 | 6.61–8.64:1 |

Borders are non-text UI; subtle borders are decorative and never the only boundary of an
interactive control. Focus rings use 3:1 against both the control and the surrounding
surface (2px accent ring + 2px offset, with a surface-colored gap on dark).

## 2. Keyboard

- Skip link is the first focusable element.
- Logical order: top bar → environment switcher → search → utilities → rail → main content.
- `Ctrl/Cmd+K` opens the command palette; `/` focuses the activity filter when focus is not
  in a field; `Esc` closes the topmost dialog/menu/drawer.
- Dialogs trap focus and restore the previous focus on close. Tab cycles only inside.
- Context menus are focusable; disabled items are announced as disabled with a reason in
  their title. The menu closes on Escape or outside click.
- The split resizer is focusable and resizes with Left/Right arrow keys in 3% steps.
- Sortable table headers expose `aria-sort`; rows are selectable by checkbox and the
  activity name is a button that opens details.
- The Gantt bars are focusable buttons with accessible names. Arrow-key movement between
  bars is **not** implemented (recorded as open enhancement D-12).

**Validated:** automated interaction test exercised search, filter, clear, view switch,
sort, drawer, tabs, add-activity dialog, theme, language, palette, scenario toggle, confirm
dialog, assistant drawer, quick prompt and AI confirmation. All passed with zero console
errors.

## 3. Screen readers and semantics

- One `h1` per screen (validated on Engineering). Sections use `h2`/`h3`.
- Tables use real `<table>`, `<thead>`, `<th>`, `<caption>`; charts are inline SVG with
  `role="img"` and `aria-label`, plus a text/table equivalent in the surrounding screen.
- Icons are decorative (`aria-hidden`) unless they carry the only label; icon buttons have
  `aria-label`.
- Status badges include text, not just a dot. Critical path has a pattern plus text.
- Toasts use `role="status"` and `aria-live="polite"`.
- Dialogs use `role="dialog"`, `aria-modal`, and `aria-labelledby`.
- All controls were scanned for accessible names: no unnamed buttons, links, inputs or
  selects were found on the Engineering screen (see validation report).

## 4. Non-colour communication

| Meaning | Colour | Additional signal |
|---|---|---|
| Critical path | Danger red | Diagonal stripe on bars, “Critical” badge, bold float |
| Health | Green/amber/red | Text label + dot |
| Status | Blue/green/grey | Text label |
| Warning/uncertainty | Amber | Alert icon, “Estimate” text |
| Selected row | Blue tint | 3px bar + checked control |
| Success | Green | Check icon + label |
| Forecast vs actual | Blue/copper | Dashed vs solid line + legend |

## 5. Motion

- Durations 110/170/240ms; no parallax, bounce or decorative looping.
- Reduced motion is honoured via `prefers-reduced-motion` and an explicit Settings switch;
  CSS variables collapse durations to 0.
- Charts do not animate by default.

## 6. Zoom and reflow

- Layout uses minmax grids, wrapping toolbars and scrollable data regions.
- No fixed page width at 320px; the mobile card list removes the 13-column squeeze.
- At 400% zoom, tables and Gantt remain scrollable rather than clipping; primary actions
  stay reachable.
- Long translations wrap; only list cell names truncate, with a details path.

## 7. RTL accessibility

- `lang` and `dir` are set on `<html>` and change with the language selection.
- Persian numbers and dates are formatted with `Intl`; Latin IDs are bidi-isolated.
- Mixed-direction tables and the Gantt are usable end to end (`03-engineering-split-fa-dark.png`).
- Directional icons mirror; non-directional icons and the logo do not.

## 8. Responsive system

Breakpoints are derived from content behavior, not device names:

| Range | Behaviour |
|---|---|
| ≥1280px | Full shell; split 62/38; 13-column tables; right rail visible |
| 900–1279px | Workbench and Enterprise collapse to one column; AI threads hide; split remains |
| 640–899px | Project grid 2-up; KPI 2-up; split collapses to table; Gantt available via view switch |
| <640px | Bottom navigation; single column; activity cards; full-screen drawer/dialog; assistant full-screen |

The prototype also simulates tablet (1024×800) and mobile (430×932) via the device control,
and was tested at those viewport sizes with no document-level horizontal overflow.

### Navigation transformation
- Desktop/tablet: left (RTL: right) rail with icon + label.
- Mobile: bottom bar with seven destinations; Design system is hidden; “more” in the top bar
  opens a sheet for secondary items.

### Data adaptation
- Desktop: full table + Gantt split.
- Tablet: split retained; drawer narrows to 400px.
- Mobile: activity card list; Gantt is a horizontally scrollable focus mode; details drawer
  is full width. Drag/edge-edit operations remain desktop-first and are not claimed on mobile.

### Not claimed
- Full mobile parity for schedule editing, relationship dragging, column resizing or
  resource levelling is **not** implemented. The mobile experience is review, navigation
  and inspection focused, as the specification permits.

## 9. Accessibility checklist

| Check | Method | Result |
|---|---|---|
| Token contrast (17 pairs × 2 themes) | Chromium computed CSS + WCAG formula | Pass (AA) |
| Accessible names on controls | Browser scan of buttons/links/inputs/selects | Pass |
| Single h1 | DOM query | Pass |
| Keyboard: palette, filter, dialogs, drawer | Playwright interaction test | Pass |
| Focus trap / Escape | Manual + automated | Pass |
| Reduced motion | CSS variables + system media query | Pass (visual) |
| RTL layout and Gantt | Rendered FA screenshots | Pass |
| RTL dialog containment | Persian scenario dialog bounding box | Pass |
| Mobile language reachability | More-actions sheet → English, retained RTL→LTR | Pass |
| Table/summary semantics | Markup inspection | Pass |
| Screen-reader announcement of toasts | `role=status` implemented | Not tested with a screen reader (unverified) |
| Real device touch targets | Simulated 430×932 only | Not tested on hardware (unverified) |
| Print accessibility (PDF tags) | PDF generated | PDF tagging not validated (unverified) |

## 10. Known accessibility gaps

1. Gantt bar-to-bar arrow navigation is not implemented.
2. The chart SVGs have titles/labels but no long text description beyond the surrounding
   table; a dedicated “data table” toggle is recommended for production.
3. The heatmap cells are qualitative and use title text only; production needs a named
   table equivalent.
4. Screen-reader testing with NVDA/JAWS/VoiceOver was not performed in this environment.
5. The login page and authenticated product were not audited; only the public login was
   viewed as a visual reference.
