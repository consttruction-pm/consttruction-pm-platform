# ACT-013 Save and Open Network Positions unit register

- Date: 2026-12-20
- Branch: `feat/line3-act013-network-positions` (based on `origin/main` `32b5e98f6`)
- Matrix row: ACT-013 (line 54); status stays **WIRED_WRITE**, gap narrowed.

## Help authority

Corpus: `docs/reference/help/engineering-v26/pages.txt` (P6 Professional V26, G57535-02).

- Ch.7 "Save and Open an Activity Network Layout", printed p.23 of 48, `:18965-18971`: Save Network
  Positions names the layout and saves it; Open Network Positions browses to the saved layout (ANP)
  file and opens it. Both entries sit on the Layout Options bar (Activity Network submenu).

## What ships

- `apps/web/src/workspace-network-options.ts`:
  - ANP format `cubi-activity-network-layout.v1` with layout options, box template, current painted
    box coordinates and the positioned-ids list; never any project data.
  - `sanitizeNetworkLayoutName` / `networkLayoutFileName` (`.anp`), `buildNetworkLayoutFile` /
    `serializeNetworkLayoutFile` / `parseNetworkLayoutFile` (format, name, 5000-position cap,
    normalization), async `readNetworkLayoutFile`, local unique-name registry per
    tenant/project/window (case-insensitive duplicate refusal), `applyNetworkLayoutFile` (writes
    options and only positioned boxes whose activity exists in the project),
    `downloadNetworkLayoutFile`, Save/Open modal dialogs with localized errors.
- `apps/web/src/workspace-view.ts`: Layout Options bar section with Save/Open Network Positions and
  matching context-menu rows; save snapshots the rendered SVG coordinates (so a held/dragged
  arrangement is saved as painted); open applies the file, releases the Auto-Reorganization hold
  and repaints.
- `apps/web/styles.css` and `apps/web/public/styles.css`: positions dialog and action-row styles
  (kept byte-identical).

## Tests and checks (this branch, 2026-12-20)

| Suite | Result |
|---|---|
| `workspace-network-positions.test.ts` (new) | 7 passed |
| `workspace-network-layout.test.ts` | 12 passed |
| `workspace-network-box-template.test.ts` | 7 passed |
| `workspace-network.test.ts` | 7 passed |
| `workspace-auto-reorg.test.ts` | 9 passed |
| `workspace-view.test.ts` | 144 passed |
| `tsc -p tsconfig.build.json --noEmit` | exit 0 |
| parity `--check` gates (shortcuts, toolbar, coverage) | exit 0 |

## Remaining / limits

- No served-browser witness on this head; the row stays WIRED_WRITE.
- Still open on ACT-013: Copy From another layout (`:18874-18878`).
