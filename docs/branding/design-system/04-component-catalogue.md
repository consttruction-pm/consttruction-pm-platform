# 04 — Component catalogue

**Evidence:** Design system screen (`12-system-en-light.png`) and all product screens.
Every component below is implemented with the same tokens; states are demonstrated in the
prototype where noted.

## 1. Inventory

| # | Component | Implemented | Key states |
|---|---|---|---|
| 1 | Application shell (top bar, rail, status bar) | Yes | default, mobile bottom nav, tablet |
| 2 | Environment switcher | Yes | default, open (native select) |
| 3 | Breadcrumbs | Yes | default, current |
| 4 | Buttons (primary, secondary, ghost, danger, copper) | Yes | hover, pressed, focus, disabled |
| 5 | Icon button | Yes | hover, pressed, selected, focus |
| 6 | Segmented control | Yes | selected, hover, keyboard |
| 7 | Tabs | Yes | selected, hover, focus; details tabs |
| 8 | Text input / search | Yes | default, focus, error, disabled |
| 9 | Select | Yes | default, focus, disabled |
| 10 | Switch / checkbox | Yes | on/off, focus, disabled |
| 11 | Chips and badges | Yes | static, pressed, status tones |
| 12 | Card / panel | Yes | default, hover, elevated |
| 13 | KPI tile | Yes | neutral, bad, good, sparkline |
| 14 | Data table (dense) | Yes | zebra, hover, selected, summary, sort, empty |
| 15 | WBS tree rows | Yes | summary, collapsed visual, indentation |
| 16 | Gantt chart | Yes | bar, summary, critical, baseline, milestone, today, links, selected |
| 17 | Split view + resizer | Yes | split, table-only, gantt-only, dragging |
| 18 | Details drawer | Yes | open/close, four tabs, read-only footer |
| 19 | Context menu | Yes | enabled, disabled with reason |
| 20 | Dialog | Yes | default, warning confirmation, wide form |
| 21 | Toast | Yes | success, info, warning |
| 22 | Progress / mini-bar | Yes | accent, success, warning, danger |
| 23 | Skeleton / empty / error / read-only | Yes | in Design system screen |
| 24 | Charts (line, grouped bar, waterfall, sparkline, heatmap) | Yes | hover title, legend |
| 25 | Calendar grid | Yes | weekend, today, exception |
| 26 | AI message, evidence table, citation, proposal, composer | Yes | verified, estimate, proposed, confirm |
| 27 | Command palette | Yes | closed, open, filtered |

## 2. Shell

**Anatomy:** top bar (brand plate, environment switcher, search, theme, language, device,
assistant, user) · rail (Workbench, Engineering, Enterprise, Scenario, Reports, CUBI AI,
Design system, Settings) · status bar (demo label, project, theme, density, direction,
device, build).

- **Keyboard:** brand → environment → search → utility actions → rail → main. Skip link is
  the first focusable element. `Ctrl/Cmd+K` opens the palette; `/` focuses the activity
  search when not in a field.
- **RTL:** top bar order mirrors; rail sits on the right; active indicator moves to the
  inline-start edge.
- **Responsive:** ≤900px the rail stays; mobile turns it into a 7-destination bottom bar and
  hides low-priority top-bar controls behind “more”.
- **Anti-pattern:** do not add a second horizontal toolbar of icons above Engineering. The
  current product’s dense icon toolbar is not carried forward; advanced actions belong in
  context menus, the layout menu and the command palette.

## 3. Tables and grids

**Anatomy:** sticky header, selection column, ID, name (with WBS indent), domain columns,
row action, sticky footer where needed.

- **Density:** comfortable 44px / standard 36px / compact 29px. Compact data text is 12.5px.
- **States:** zebra (even rows), hover, selected (`bg-selected` + 3px inline bar), summary
  (sunken + 600 weight), critical (red marker + bold float), empty (state box), read-only.
- **Sorting:** click a sortable header; `aria-sort` updates; a visible arrow indicates the
  direction. Keyboard: header is a button-like `th` with `data-action="sort"` and focus.
- **Selection:** checkbox per row and select-all; row click selects; details open from the
  activity name, the row menu or double-click/Enter.
- **RTL:** first column on the right; numeric cells end-aligned; selection bar on the right.
- **Mobile:** replaced by a card list (`.m-act`) with ID, status, critical badge, name, date
  range, duration, float and progress. No horizontal squeeze of 13 columns.
- **Performance:** the demo renders 17 activities. Production tables need virtualization
  above ~200 rows; the visual rules (sticky header, fixed row height) are compatible.
- **Anti-pattern:** hiding float or status to “fit” a narrow pane; truncating an ID; using
  colour alone for critical.

## 4. Gantt

**Anatomy:** sticky two-row timescale (months + week ticks), body rows aligned to the table,
bars, baseline ghost, progress fill, summary bars with end caps, milestone diamonds,
dependency connectors (FS/SS), today line and label, legend.

- **Critical:** diagonal stripe pattern + danger colour + a critical badge in the details
  panel, so colour is not the only signal.
- **Baseline:** 2px dashed line under the live bar; baseline finish is also a table column
  when enabled.
- **Selection:** clicking a bar opens the activity drawer; clicking a row selects it;
  selected bar gets a 2px accent outline and its label.
- **Zoom:** month and week. Week widens the timeline and shows 7-day ticks.
- **RTL:** the timeline remains chronological LTR; the table mirrors. The scroll container
  is forced LTR so both languages start at the project start.
- **Responsive:** on mobile the Gantt is a horizontally scrollable view reachable from the
  Table/Gantt switcher; split view is not offered. Complex drag-editing is desktop-first
  and not implemented in the prototype.
- **Accessibility:** each bar has an accessible name with activity, dates and percent; the
  chart has a text alternative in the table and details panel. Relationship lines are
  decorative (`aria-hidden`); the same relations are listed in the drawer.
- **Anti-pattern:** implying that bars were dragged or rescheduled in the prototype. No
  scheduling calculation or persistence exists.

## 5. Drawers and dialogs

**Details drawer**
- Width 440px desktop, 400px tablet, 100vw mobile.
- Header: activity name, status, critical, ID, project, context.
- Tabs: General, Relationships, Resources, Costs.
- Footer: read-only lock, Close, Edit (prototype opens a warning toast).
- Keyboard: focus moves into the drawer; Esc closes; Tab cycles inside the dialog.
- Anti-pattern: covering the whole schedule when a side panel is enough; hiding the
  activity ID.

**Confirmation dialog**
- Used for applying a scenario, opening a scenario from AI, and the design-system demo.
- Structure: icon, title, why it matters, consequences list, permission line, Cancel and
  primary action.
- Primary action never claims success; the prototype shows “Simulation only — no project
  data was changed.”
- Destructive styling uses danger-solid tokens; no red body text.

## 6. Forms

- Labels above fields; hint below; error replaces hint and includes an alert icon plus text.
- Required fields are marked in the label, not only by colour.
- Validation is on blur and submit; the error example shows “Invalid date for the project
  calendar.”
- Disabled fields keep their value visible and explain the lock in a note; a disabled
  control never disappears.
- Numeric fields use tabular numerals and inputmode; date fields will use the project
  calendar in production.
- The add-activity dialog is a representative form but read-only by design.

## 7. AI components

| Component | Behaviour |
|---|---|
| Assistant header | Geometric C mark, name, “Verified” badge, context line, compact/expand/close |
| Context chips | Environment/project, selected activity, data scope (17 activities, data date) |
| Message | User bubble aligned to the end; AI message with sections |
| Evidence table | ID citation chip, name, finish, total float; citations open the activity drawer |
| Uncertainty box | Warning-tinted, labelled “Estimate”; never styled as success |
| Tool trace | Read activities · read relationships · read calendar · 3 sources |
| Proposal card | “Proposal · not executed”, title, consequence, Review/Dismiss |
| Composer | Textarea, attach (disabled demo), disclaimer, send; quick prompts |
| Sources / guardrails rail | Read scope, source counts, permission, four guardrails |
| Confirmation | Dialog explains what opens, what changes (nothing), and permission |

Compact mode narrows the drawer to 360px; expanded opens the dedicated AI workspace. The
assistant never covers the details drawer and vice versa.

## 8. State recipes

| State | Visual recipe |
|---|---|
| Hover | `bg-hover`, border strong on interactive cards |
| Focus | 2px focus ring, 2px offset; optional always-on ring setting |
| Selected | `bg-selected`, 3px inline-start accent bar, checked control |
| Pressed | `bg-pressed`, no translate/scale on data surfaces |
| Disabled | 50% opacity, not-allowed cursor, title/hint reason |
| Loading | Skeleton blocks, no spinner over data; preserve layout |
| Empty | Icon, title, explanation, one recovery action |
| Error | Alert icon + text, danger-soft background, recovery instruction |
| Read-only | Lock label and explanation; no disabled-looking entire surface |
| Success | Toast + inline confirmation; never a full-screen takeover |
| Danger | Danger-solid action + explicit object and consequence |

## 9. Keyboard and focus order

- Tab order follows reading order: shell → toolbar → table → details.
- `Esc` closes menus, dialogs and drawers, in that priority.
- Arrow keys resize the split when the resizer is focused (3% steps).
- Dialog focus is trapped; the previous focus is restored on close.
- Table header sorting is keyboard reachable; checkbox rows are reachable and labelled.
- The current prototype does not implement roving tabindex inside the Gantt; bars are
  focusable buttons but arrow-key navigation between bars is an enhancement (open D-12).

## 10. Anti-patterns (global)

- A toolbar with 40 unlabelled icons (the legacy pattern) instead of contextual tools.
- Colour-only health or critical path.
- Green WBS bands and blue selection used together as decoration.
- Modal dialogs for read-only inspection.
- Hiding advanced controls entirely instead of disabling them with a reason.
- Tiny text in compact mode; sub-12px data.
- Mascots, chat bubbles everywhere, or conversational copy in operational surfaces.
- Faux progress, fake save confirmations, or AI answers without sources.
