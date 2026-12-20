# ACT-013 / TOOLS-002 — Activity Network layout unit register

- Date: 2026-12-20
- Branch: `feat/line3-act013-network-layout` (based on `origin/main` `fdc2327c6`)
- Matrix rows: ACT-013 (line 54) and TOOLS-002 (line 112); status stays **WIRED_WRITE**, gap narrowed.

## Help authority

Corpus: `docs/reference/help/engineering-v26/pages.txt` (P6 Professional V26, G57535-02).

- Ch.7 "Customize the Activity Network layout", printed page 22 of 48, `:18850-18873`:
  Organization Options (Organize Along the Top / Organize Centered, `:18855-18857`),
  Adjust to Show All Relationships (`:18858-18861`), Always Zoom to Best Fit After Reorganize
  (`:18862-18863`), Show Progress (`:18864`), vertical and horizontal spacing factors
  (`:18865-18866`), Network Order Options Longest on Top / Shortest on Top (`:18867-18870`),
  Apply preview (`:18871`).
- Ch.7 "Reorganize the Activity Network layout", `:18883-18895`: Reorganize moves every box
  except the operator-positioned ones (`:18892-18893`); Reorganize All moves every box
  including the positioned ones (`:18894-18895`).
- Ch.7 `:18820-18821`: the dialog opens from View ▸ Activity Network ▸ Activity Network Options.
- Ch.11 "Reorganizing window data automatically", printed page 26 of 31, `:24285-24303`, and
  "Enable or disable auto-reorganization", `:24317-24339`: the switch is per active window and
  temporally persisted; view change, filter, cut, copy, paste and refresh reorganize regardless
  (`:24299-24301`).

## What ships

- `apps/web/src/workspace-network-options.ts`: options defaults/normalization/storage, positioned
  box storage, `resolveNetworkPositions` / `releaseNetworkHold` (Auto-Reorganization hold),
  `movedNetworkPosition` (drag math), options dialog markup + open/Apply/OK/Cancel, menu descriptor.
- `apps/web/src/workspace-network.ts`: `layoutActivityNetwork` applies the layout tab; rendering
  carries the coordinates, `data-network-positioned`, layout attributes and the Options entry.
- `apps/web/src/workspace-auto-reorg.ts`: controller `epoch` advances on toggle/reorganize/reset so
  the network hold follows the same always-reorganize actions.
- `apps/web/src/workspace-view.ts`: View Options command opener, network Options button, box drag,
  Reorganize / Reorganize All, network context menus (node, edge, and blank `network-empty`), hold
  wiring in the render, Always-Zoom-to-Best-Fit after a layout change.
- `apps/web/src/workspace-desktop-shell.ts`, `workspace-command-icons.ts`, `main.ts`: View ▸
  Activity Network ▸ Activity Network Options row (`view.network-options`).
- `apps/web/styles.css` and `apps/web/public/styles.css`: dialog + grab cursor styles (kept
  byte-identical).

## Conservative decisions where Help states an outcome without an algorithm

- Organize Centered: each box is moved to the mean centre of its predecessors (or successors when
  it has none yet); collisions resolve downward by one row gap, clamped to the canvas padding.
- Adjust to Show All Relationships: boxes inside a level are ordered by the mean row of their
  predecessors (stable barycenter) and the row gap grows by half when a relationship skips a level.
- Longest/Shortest on Top: connected groups are stacked by longest linked path length; ties keep
  the visible activity order.
- Options and user positions persist per tenant/project/window in browser storage, like the
  existing zoom and top-layout preferences; they are not written into the server's saved layout.

## Tests and checks (this branch, 2026-12-20)

Run with `tsx --test` on each file because this host's free commit memory (~0.5–2.6 GB) aborts
combined runs; product typecheck is clean.

| Suite | Result |
|---|---|
| `workspace-network-layout.test.ts` (new) | 12 passed |
| `workspace-network.test.ts` | 7 passed |
| `workspace-auto-reorg.test.ts` | 9 passed |
| `workspace-auto-reorg-shell.test.ts` | 4 passed |
| `workspace-desktop-shell.test.ts` | 84 passed |
| `workspace-desktop-hotkeys.test.ts` | 12 passed |
| `workspace-command-help.test.ts` | 4 passed |
| `workspace-icons.test.ts` | 4 passed |
| `workspace-view.test.ts` | 144 passed |
| `tsc -p tsconfig.build.json --noEmit` | exit 0 (no diagnostics) |

## Remaining / limits

- No served-browser witness on this head: the host's free memory stayed below the ~2.6 GB floor a
  preview walk needs during this unit; the row stays WIRED_WRITE until line 4 / a later browser
  witness measures it.
- Help Ch.7 clauses still open on ACT-013: Save/Open Network Positions (ANP files, `:18965-18971`),
  Copy From another layout (`:18874-18878`), Activity Box Template and its fonts/colors
  (`:18900-18975`).
