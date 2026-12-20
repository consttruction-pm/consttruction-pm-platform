# ACT-013 Copy From another Activity Layout unit register

- Date: 2026-12-20
- Branch: `feat/line3-act013-copy-from` (based on `origin/main` `1ce9f87df`)
- Matrix row: ACT-013 (line 54); status stays **WIRED_WRITE**; last open Help Ch.7 clause on the row.

## Help authority

Corpus: `docs/reference/help/engineering-v26/pages.txt` (P6 Professional V26, G57535-02).

- Ch.7 "Apply Activity Network settings from another layout", p.21 of 48, `:18819-18825`: Activity
  Network Options → Copy From → select the layout → Open.
- Ch.14 "Activity Network Options dialog box": Copy From applies the Activity Network settings from
  another activity layout (`:28333`).

## What ships

- `apps/web/src/workspace-network-options.ts`: `NetworkCopySource`, `parseNetworkLayoutObject`
  (validates `metadata.activityNetwork` stored by a layout), Copy From dialog
  (`renderCopyFromDialog` / `openNetworkCopyFromDialog`) listing stored project/user layouts,
  marking layouts without network settings as disabled with the reason, requiring a selection, and
  applying the chosen layout's options and positioned boxes; the options dialog footer gains the
  **Copy From…** button.
- `apps/web/src/workspace-view.ts`: `buildActivityNetworkLayoutMetadata` snapshots the current
  network options/box template/painted positions/positioned ids for layout metadata; the options
  dialog receives `loadNetworkCopySources` and applies a copied layout through
  `applyNetworkLayoutFile`, releasing the Auto-Reorganization hold and repainting.
- `apps/web/src/main.ts`: Save and Save As store `metadata.activityNetwork` next to the layout
  presentation; `loadNetworkCopySources` reads the stored project/user Activity Layouts via
  `loadLayoutCatalog` and maps their stored network settings into the chooser.
- `apps/web/styles.css` and `apps/web/public/styles.css`: Copy From list styles (byte-identical).

## Conservative decisions

- Only layouts whose metadata already carries Activity Network settings can be copied; older saved
  layouts are listed disabled with a reason instead of inventing settings from presentation.
- Opening a saved Activity Layout itself does not mutate network settings; Copy From is the explicit
  Help procedure that copies them.
- The layout metadata reuses the `.anp` layout shape (`cubi-activity-network-layout.v1`) and never
  carries project data.

## Tests and checks (this branch, 2026-12-20)

| Suite | Result |
|---|---|
| `workspace-network-copy-from.test.ts` (new) | 4 passed |
| `workspace-network-positions.test.ts` | 7 passed |
| `workspace-network-box-template.test.ts` | 7 passed |
| `workspace-network-layout.test.ts` | 12 passed |
| `workspace-network.test.ts` | 7 passed |
| `workspace-auto-reorg.test.ts` | 9 passed |
| `workspace-view.test.ts` | 144 passed |
| `tsc -p tsconfig.build.json --noEmit` | exit 0 |
| parity `--check` gates (shortcuts, toolbar, coverage) | exit 0 |

## Remaining / limits

- No served-browser witness on this head; the row stays WIRED_WRITE until one covers the saved
  layout metadata and Copy From flow.
- All Help Ch.7 Activity Network clauses are now implemented.
