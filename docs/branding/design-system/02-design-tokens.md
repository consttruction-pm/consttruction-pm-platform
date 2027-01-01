# 02 — Design tokens

**Status:** Derived values are proposals pending brand-owner review. Registered anchors are approved.
**Machine-readable:** [`design/cubi-prototype/tokens/cubi.design-tokens.json`](../../../design/cubi-prototype/tokens/cubi.design-tokens.json) (DTCG-style)
**Runtime CSS:** [`design/cubi-prototype/assets/css/tokens.css`](../../../design/cubi-prototype/assets/css/tokens.css)
**Contrast evidence:** [`evidence/contrast-results.json`](evidence/contrast-results.json)

## 1. How tokens are named

`--cubi-<category>-<role>[-<variant>]`

- Category: `bg`, `text`, `border`, `accent`, `copper`, `success`, `warning`, `danger`,
  `info`, `focus`, `chart`, `gantt`, `shadow`.
- Role: semantic, not visual. `--cubi-bg-surface` is a role; `#FFFFFF` is a value.
- Context accents use the same component tokens: `--cubi-context-accent` points at the
  environment accent, so a component does not need per-environment branches.
- Status text and status solid fills are separate (`--cubi-danger` vs
  `--cubi-danger-solid`) so dark-mode fills remain accessible.

## 2. Brand anchors (approved)

| Token | Value | Use | Not for |
|---|---|---|---|
| `--cubi-deep-navy` | `#0F2747` | Navigation, structural chrome, inverse surfaces, report rule | Body text on light surfaces |
| `--cubi-engineering-blue` | `#1976D2` | Primary action, links, focus, live schedule bars | Success or critical status |
| `--cubi-copper-orange` | `#F28C28` | Executive accent fills, "today" line, milestone brand moments | General warnings, destructive actions, body text |
| `--cubi-brushed-titanium` | `#B8BDC5` | Structural neutrals, dividers, chrome | Text on white (contrast fails) |
| `--cubi-titanium-light` | `#E8EBEF` | Light surfaces, table zebra | Large body areas without borders |
| `--cubi-logo-cyan` | `#00BFEA` | Logo only | Anything in the UI |

Copper text uses `--cubi-copper-text` (`#9A4C0B` light, `#F2A65A` dark), not the raw
orange, which reaches only 2.3:1 on white.

## 3. Semantic surfaces

| Role | Light | Dark | Rationale |
|---|---|---|---|
| `bg-canvas` | `#F4F6F9` | `#071322` | Calm titanium / navy depth behind surfaces |
| `bg-surface` | `#FFFFFF` | `#0E1E33` | Primary work surface |
| `bg-raised` | `#FFFFFF` | `#14273F` | Dialogs, menus, popovers |
| `bg-sunken` | `#EDF0F4` | `#0A1929` | Table headers, wells, inactive rails |
| `bg-hover` | `#EEF2F7` | `#172C46` | Hover wash |
| `bg-pressed` | `#E4EAF2` | `#1C3552` | Pressed / active |
| `bg-selected` | `#E8F1FC` | `#123457` | Selected row and navigation |
| `bg-inverse` | `#0F2747` | `#EAF0F7` | Inverse chips and contrast blocks |

Surfaces are deliberately close in value in dark mode so that borders, not glow, carry
structure. There is no glassmorphism and no decorative gradient behind data.

## 4. Text and contrast (measured)

Measured with the rendered prototype at 1440×1000 using Chromium and the actual computed
CSS custom properties. Full JSON: `evidence/contrast-results.json`.

| Pair | Light | Dark | WCAG AA |
|---|---|---|---|
| Primary text / surface | **17.26:1** | **14.62:1** | Pass |
| Secondary text / surface | **7.76:1** | **8.95:1** | Pass |
| Tertiary text / surface | **4.97:1** | **5.61:1** | Pass (normal text) |
| Accent text / surface | **4.60:1** | **5.89:1** | Pass |
| On-accent / accent solid | **4.60:1** | **6.55:1** | Pass |
| On-copper / copper solid | **6.15:1** | **8.87:1** | Pass |
| On-danger / danger solid | **6.57:1** | **7.53:1** | Pass |
| Copper text / surface | **6.15:1** | **8.29:1** | Pass |
| Success / surface | **5.35:1** | **8.98:1** | Pass |
| Warning / surface | **5.42:1** | **10.00:1** | Pass |
| Danger / surface | **6.57:1** | **7.05:1** | Pass |
| On-navy / deep navy | **14.98:1** | **14.98:1** | Pass |
| Text primary / canvas | **15.94:1** | **16.27:1** | Pass |
| Badge success / soft | **4.72:1** | **7.76:1** | Pass |
| Badge warning / soft | **4.94:1** | **8.64:1** | Pass |
| Badge danger / soft | **5.75:1** | **6.72:1** | Pass |
| Badge info / soft | **5.36:1** | **6.61:1** | Pass |

**Prohibited misuse**
- No white text on raw Copper Orange (2.3:1). Use copper solid with white only where the
  solid is `#9A4C0B`, or dark text on the light copper in dark mode.
- No tertiary text below 12px for essential labels; tertiary is for metadata.
- No accent text on `bg-selected` in dark without checking (rail uses `#4C9AFF` on
  `#123457`; verified visually and used only for the active icon + label).
- Status is never communicated by colour alone: badges include a label, critical Gantt
  bars include a diagonal pattern, summary rows change weight and background.

## 5. Status and selection

| Token | Light | Dark | Notes |
|---|---|---|---|
| success | `#1C7A46` | `#56D495` | Text; soft background `#E6F4EC` / `#0F2F22` |
| warning | `#8F6100` | `#ECC35C` | Used for watch/uncertainty |
| danger | `#B42318` | `#F38B83` | Critical path, destructive text |
| info | `#1462B4` | `#7DB8FF` | Informational badges and links |
| focus | `#1976D2` | `#6CABFF` | 2px ring, 2px offset, plus white gap on dark |
| selected | `#E8F1FC` | `#123457` | Row selection plus 3px inline-start bar |

## 6. Charts and Gantt

| Token | Light | Meaning |
|---|---|---|
| `chart-1` | `#1976D2` | Demand / actual / primary series |
| `chart-2` | `#0F2747` | Planned total / baseline bars |
| `chart-3` | `#B45F14` | Capacity / forecast / secondary series |
| `chart-4` | `#2A9D8F` | Additional qualitative series |
| `chart-5` | `#7A5AF8` | Scenario/qualitative |
| `chart-6` | `#9AA5B4` | Muted comparison |
| `chart-planned` | `#7F9DC4` | Dashed planned curve |
| `chart-actual` | `#1976D2` | Solid actual curve |
| `chart-forecast` | `#B45F14` | Dashed forecast curve |
| `gantt-summary` | `#0F2747` | Summary bars (dark: `#A9C6E8`) |
| `gantt-bar` | `#1976D2` | Task bars |
| `gantt-critical` | `#B42318` | Critical bar + diagonal stripe |
| `gantt-baseline` | `#8B98A9` | 2px dashed ghost under live bar |
| `gantt-milestone` | `#0F2747` | Diamond; critical milestone uses danger |
| `gantt-today` | `#B45F14` | 2px today line with a labelled badge |
| `gantt-link` | `#7A8699` | FS/SS connector; critical links use danger |

Series are distinguished by **line style as well as colour**: planned dashed grey-blue,
actual solid blue, forecast dashed copper. Reports use the same mapping, so a reviewer can
move between screens without relearning the legend.

## 7. Typography tokens

| Token | Value | Use |
|---|---|---|
| `font-latin` | Inter 400–700 | Latin UI and data |
| `font-arabic` | Vazirmatn 400–700 | Persian UI and data |
| `font-mono` | System mono | IDs, codes, keyboard hints |
| `fs-display` | 32px / 1.25 | Workbench greeting, report cover |
| `fs-h1` | 24px / 1.25 | Page title |
| `fs-h2` | 20px / 1.25 | Section title |
| `fs-h3` | 17px / 1.25 | Card/region title |
| `fs-body` | 14px / 1.4 | Standard UI |
| `fs-table` | 13px / 1.25 | Standard tables |
| `fs-table-compact` | 12.5px / 1.25 | Dense engineering tables (floor) |
| `fs-label` | 12px / 1.4 | Control labels |
| `fs-micro` | 11px / 1.4 | Uppercase metadata only |

Numbers use `font-variant-numeric: tabular-nums`. Activity IDs use the mono stack and stay
LTR in RTL layouts.

## 8. Spacing, radius, elevation, motion

- Spacing: 2, 4, 6, 8, 12, 16, 20, 24, 32, 40, 48, 64 (4px base).
- Radius: 3 / 5 / 7 / 10 / 14 / pill. Tables use square cells; cards use 10px.
- Elevation: sm `0 1px 2px`, md `0 4px 14px`, lg `0 18px 44px` on light; stronger black
  shadows on dark. No elevation is used to replace a border.
- Motion: 110ms (hover), 170ms (state), 240ms (drawer/dialog). Easing
  `cubic-bezier(.2,.7,.2,1)`. Reduced motion sets all durations to 0.

## 9. Density

| Mode | Row | Control | Cell padding | Use |
|---|---|---|---|---|
| Comfortable | 44px | 36px | 10 × 14 | Workbench, onboarding |
| Standard | 36px | 32px | 7 × 12 | Default |
| Compact | 29px | 28px | 4 × 8 | Engineering tables, long sessions |

Compact never reduces data text below 12.5px and keeps a 29px row, which still provides a
large-enough click target when combined with the row-width target. Icon buttons remain
28px and are spaced; touch layouts promote them to 36–44px.

## 10. Themes and contexts

Two base themes: **Titanium Light** and **Deep Navy Dark**. They are complete counterparts,
not inversions: dark surfaces are tinted navy, links and status colours are lightened and
desaturated, shadows deepen, and focus gains a dark gap ring.

Context accents are applied through `--cubi-context-accent`:

| Context | Light | Dark |
|---|---|---|
| Engineering | `#1976D2` | `#4C9AFF` |
| Enterprise | `#9A4C0B` | `#F2A65A` |
| Scenario | `#5B4BB5` | `#A99BF5` |
| AI | `#146C75` | `#63CFD6` |

They change the environment kicker, active navigation and selected highlights — never the
meaning of a status colour. Engineering stays blue even when Enterprise is open; the
Enterprise shell does not recolour Engineering components in its own tables.
