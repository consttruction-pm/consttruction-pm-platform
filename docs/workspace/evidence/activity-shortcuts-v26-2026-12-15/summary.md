# CB-35 — Keyboard Shortcuts search: functional witness (run 13)

- Contract: `cubi-activity-shortcuts-v26.v1`
- Measured tree: `gitHead` = `testedCodeSha` = `b20b1b475f4810bb83fc51e7b73ebfe5da642634` (a merge of main `0b5f12e86`, read from that commit's second parent, so everything main carried at capture time is inside the tree that was run).
- Captured: 2026-12-15T06:51:34.927Z; preview http://127.0.0.1:4235; scenarios 9 pass / 0 fail; exceptions 0; console errors 0; API failures 0.
- `evidenceCommitSha` was — at capture time, as it must be: the commit that holds this directory does not exist while the run is being measured. It is recorded by `git log` for this path.
- Writes the page issued during the run (5), from `interactionWrites`:

  - `POST /api/projects/preview-rps-01/open`
  - `POST /api/projects/preview-rps-01/p6/layouts/project/activity`

## Scenarios, with the fields the harness wrote

| id | what it scores | measured |
| --- | --- | --- |
| 01 | F1 lists the whole catalogue with a key for every row and a reason for every unavailable command | `rows` 28<br>`unavailable` ["shortcut.redo","shortcut.cut","shortcut.copy","shortcut.paste","shortcut.delete","shortcut.refresh-ctrl-r","shortcut.commit"]<br>`withHelp` 14 |
| 02 | the dialog search narrows the catalogue and clearing it restores every row | `filtered` 1<br>`restored` 28 |
| 02b | a background repaint keeps the typed search, its filter and its caret | `attempts` 1<br>`trigger` toolbar.refresh<br>`repaintAfterMs` 8310<br>`rowsBeforeRepaint` 28<br>`rowsAfterRepaint` 1<br>`hiddenAfterRepaint` 27<br>`caretRestored` 4<br>`reopenedRows` 28<br>`reopenedHidden` 0 |
| 03 | Ctrl+A selects the whole scope and Ctrl+S appends a saved layout revision | `selected` 14<br>`revision` 32→33 |
| 04 | F5 re-reads the project and Insert opens the Add Activity drawer without writing | `total` 14<br>`focused` activity_id<br>`focusAttempts` 1<br>`focusMs` 52<br>`focusFirstLook` {"name":"activity_id","tag":"INPUT","inDrawer":true}<br>`f5SettledMs` 841<br>`f5Writes` 3<br>`f5OpenSeen` true<br>`f5OpenIndex` 3<br>`afterOpenSettled` true<br>`afterOpenMs` 699 |
| 05 | Change captures a new chord, persists it across reload and runs the new binding; Reset restores the default | `bound` Ctrl+Alt+K<br>`restored` —<br>`reboundAttempts` 1 |
| 06 | a duplicate chord and an unusable chord are refused and never stored | `duplicate` true<br>`unusable` true |
| 07 | the dialog localises in fa/RTL at 1280×720 and fits en/LTR at 1920×1080 | `fa` 28<br>`en` 28 |
| 08 | the whole run issued no exception, console error or 5xx | `exceptions` 0<br>`consoleErrors` 0<br>`apiFailures` 0 |

## Why 02b is the CB-35 assertion

- The query is typed into `[data-shortcut-search]` and the live node is stamped `data-cb35-typed`. The scenario then clicks the app's own enabled `[data-desktop-command="workspace.refresh"]` control - reported above as `trigger` - and passes only when the stamped node is gone, i.e. the shell really rebuilt the dialogue.
- After that rebuild the catalogue must be filtered by the query that is still in the field: `rowsBeforeRepaint` 28 → `rowsAfterRepaint` 1 with `hiddenAfterRepaint` 27, and `caretRestored` 4 is the caret offset inside the typed word, which is the difference between a restored value and a usable one.
- The dismissal half runs on the same node: after Close and reopen, `reopenedRows` 28 and `reopenedHidden` 0 must return to the whole catalogue, because `form method="dialog"` and Escape hide the node without a render and only the capture-phase `close` listener retires the query. Run 4 failed exactly here before the listener shipped.
- `attempts` 1 is printed rather than hidden: it is how many refresh clicks the scenario needed before the dialog node was replaced inside its drain window, and a value above 1 means the first one did not (run 8 needed two).

## Frames

- `01-shortcuts-catalog-en-1440.png` — 249570 bytes, sha256 `2de4b2b807e6755e`…
- `02-shortcuts-search-en-1440.png` — 236308 bytes, sha256 `62ab4dbba8f99575`…
- `02b-shortcuts-search-survives-repaint-en-1440.png` — 236308 bytes, sha256 `62ab4dbba8f99575`…
- `03-insert-add-activity-en-1440.png` — 269217 bytes, sha256 `fba8b11c9214409f`…
- `04-shortcut-rebound-en-1440.png` — 253305 bytes, sha256 `bf9115a9d9b15f4a`…
- `05-shortcut-refused-en-1440.png` — 249719 bytes, sha256 `db9898b0e3305d0c`…
- `06-shortcuts-fa-rtl-1280.png` — 171515 bytes, sha256 `5796aafa9c28532f`…
- `07-shortcuts-en-1920.png` — 316537 bytes, sha256 `111d956b14fe811b`…

Duplicate frames, disclosed rather than deleted: `02-shortcuts-search-en-1440.png` and `02b-shortcuts-search-survives-repaint-en-1440.png` hold the same bytes. That is expected here - 02b screenshots the dialogue while its query is active, which is the view 02 also ends on - and it is why 02b's proof is the measured node identity above (the stamped input had to be replaced by the rebuild) rather than a second picture of the same screen.

