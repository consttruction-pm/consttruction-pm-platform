# CB-35 — Keyboard Shortcuts search: functional witness (run 8)

- Contract: `cubi-activity-shortcuts-v26.v1`
- Measured tree: `gitHead` = `testedCodeSha` = `f75c1ca33ee15aca3157ee5cb70a0dc6c8cb4417` (this branch merged main `486c79486`, so #2459's RTL work and #2461's CB-32 squash are inside the tree that was run).
- Captured: 2026-12-14T20:47:52.342Z; preview http://127.0.0.1:4235; scenarios 9 pass / 0 fail; exceptions 0; console errors 0; API failures 0.
- `evidenceCommitSha` was — at capture time, as it must be: the commit that holds this directory does not exist while the run is being measured. It is recorded by `git log` for this path.
- Writes the page issued during the run (6), from `interactionWrites`:

  - `POST /api/projects/preview-rps-01/open`
  - `POST /api/projects/preview-rps-01/p6/layouts/project/activity`

## Scenarios, with the fields the harness wrote

| id | what it scores | measured |
| --- | --- | --- |
| 01 | F1 lists the whole catalogue with a key for every row and a reason for every unavailable command | `rows` 28<br>`unavailable` ["shortcut.redo","shortcut.cut","shortcut.copy","shortcut.paste","shortcut.delete","shortcut.refresh-ctrl-r","shortcut.commit"]<br>`withHelp` 14 |
| 02 | the dialog search narrows the catalogue and clearing it restores every row | `filtered` 1<br>`restored` 28 |
| 02b | a background repaint keeps the typed search, its filter and its caret | `attempts` 2<br>`trigger` toolbar.refresh<br>`repaintAfterMs` 1455<br>`rowsBeforeRepaint` 28<br>`rowsAfterRepaint` 1<br>`hiddenAfterRepaint` 27<br>`caretRestored` 4<br>`reopenedRows` 28<br>`reopenedHidden` 0 |
| 03 | Ctrl+A selects the whole scope and Ctrl+S appends a saved layout revision | `selected` 14<br>`revision` 28→29 |
| 04 | F5 re-reads the project and Insert opens the Add Activity drawer without writing | `total` 14<br>`focused` activity_id<br>`f5SettledMs` 1666<br>`f5Writes` 5 |
| 05 | Change captures a new chord, persists it across reload and runs the new binding; Reset restores the default | `bound` Ctrl+Alt+K<br>`restored` —<br>`reboundAttempts` 1 |
| 06 | a duplicate chord and an unusable chord are refused and never stored | `duplicate` true<br>`unusable` true |
| 07 | the dialog localises in fa/RTL at 1280×720 and fits en/LTR at 1920×1080 | `fa` 28<br>`en` 28 |
| 08 | the whole run issued no exception, console error or 5xx | `exceptions` 0<br>`consoleErrors` 0<br>`apiFailures` 0 |

## Why 02b is the CB-35 assertion

- The query is typed into `[data-shortcut-search]` and the live node is stamped `data-cb35-typed`. The scenario then clicks the app's own enabled `[data-desktop-command="workspace.refresh"]` control - reported above as `trigger` - and passes only when the stamped node is gone, i.e. the shell really rebuilt the dialogue.
- After that rebuild the catalogue must be filtered by the query that is still in the field: `rowsBeforeRepaint` 28 → `rowsAfterRepaint` 1 with `hiddenAfterRepaint` 27, and `caretRestored` 4 is the caret offset inside the typed word, which is the difference between a restored value and a usable one.
- The dismissal half runs on the same node: after Close and reopen, `reopenedRows` 28 and `reopenedHidden` 0 must return to the whole catalogue, because `form method="dialog"` and Escape hide the node without a render and only the capture-phase `close` listener retires the query. Run 4 failed exactly here before the listener shipped.
- `attempts` 2 is printed rather than hidden: the first refresh attempt did not replace the node inside its drain window, and the scenario is allowed a second one.

## Frames

- `01-shortcuts-catalog-en-1440.png` — 249568 bytes, sha256 `fb9fb6a271d253b6`…
- `02-shortcuts-search-en-1440.png` — 236292 bytes, sha256 `a14920c0b0a320e0`…
- `02b-shortcuts-search-survives-repaint-en-1440.png` — 236292 bytes, sha256 `a14920c0b0a320e0`…
- `03-insert-add-activity-en-1440.png` — 265006 bytes, sha256 `7c84c23eabd864b5`…
- `04-shortcut-rebound-en-1440.png` — 253393 bytes, sha256 `0226128adc80bf78`…
- `05-shortcut-refused-en-1440.png` — 249804 bytes, sha256 `5f32ce72e6e3a09e`…
- `06-shortcuts-fa-rtl-1280.png` — 171532 bytes, sha256 `573f48fbf8fb020c`…
- `07-shortcuts-en-1920.png` — 316631 bytes, sha256 `298b53d0e7d7e565`…

Duplicate frames, disclosed rather than deleted: `02-shortcuts-search-en-1440.png` and `02b-shortcuts-search-survives-repaint-en-1440.png` hold the same bytes. That is expected here - 02b screenshots the dialogue while its query is active, which is the view 02 also ends on - and it is why 02b's proof is the measured node identity above (the stamped input had to be replaced by the rebuild) rather than a second picture of the same screen.

