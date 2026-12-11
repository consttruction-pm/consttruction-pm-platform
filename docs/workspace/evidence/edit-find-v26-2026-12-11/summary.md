# UTIL-002d / UTIL-002: Edit ▸ Find and Find Next over the active window, wired and witnessed (2026-12-11)

Roadmap unit after UTIL-002c (PR #2398, main `4223ae865`). Branch
`enterprise/util-002d-find-active-window`. Authority: Oracle Primavera P6 Professional Help v26
(G57535-02), `docs/reference/help/engineering-v26/pages.txt` — the Toolbars page (printed p.30 of 93),
the *Using Hot Keys* page (printed p.63 of 93) and the Edit-menu table (printed p.14 of 93).

## The measured gap, and the label that was wrong before the surface was

The acceptance matrix described this half of row UTIL-002 as absent and called it a **global search**.
Both halves of that description were wrong, and the first one is why the unit is small:

```
grep -c "global search" docs/reference/help/engineering-v26/pages.txt   →  0
```

Help never uses that phrase. It documents Find twice, in the same words, and scopes it to the window
the user is standing in:

> "Opens the Find dialog box." … "In this dialog box, you can search for a value you specify **in the
> active window**." — Toolbars, `pages.txt:3011-3015`, window column `All`, group `Find Toolbar`
> (printed p.30, footer at `3039`)

> "Opens the Find dialog box. **Ctrl+F** **Edit > Find**" and "Finds the next occurrence **F3**
> **Edit > Find Next** of the search criteria you previously entered in the Find dialog box." —
> *Using Hot Keys*, `pages.txt:5056-5060`, `5070-5073` (printed p.63, footer at `5114`)

The Edit menu carries the same two rows with their fly-out letters, `Alt-E, F Find` and
`Alt-E, N Find Next` (`pages.txt:2089`, `2090`; printed p.14, footer at `2112`), and Replace is printed
beside them (`3030-3032`, `5074-5076`) — that row closed with the Replace unit, and this one reuses its
dialog pair.

Page attribution here is derived rather than asserted: a printed page is the run of lines up to and
including the next `Page N of M` footer, and every citation in this file and in
`apps/web/src/workspace-find.test.ts` is re-read from the committed text before it is printed. That
rule caught a hazard worth recording for the next line that touches the corpus: six corpora ship a file
named `pages.txt`, and only `engineering-v26` has these rows — `user-guide-v26/pages.txt` line 3010 is
"Calculating cost when using multiple resource rates" while its line 3011 is blank, and
`administration-v26/pages.txt:3011` is "manager.". A citation number is meaningless without its file.
`tools-verify-summary-quotes.cjs` re-runs that check over the 13 clauses quoted in this file and writes
`summary-quotes-check.txt` (`SUMMARY-QUOTES-OK`).

## What was built

`apps/web/src/workspace-find.ts` holds the rules: the criteria type (a value plus the one option Help's
dialog implies, case), the per-window hit collectors (`activityFindHits`, `wbsFindHits`,
`findWindowRows` + `elementFindHits`), the wrapped Find Next cursor, the remembered Find session that
outlives the dialog, the escaped dialog body, and one English/Persian string table so both locales
render from the same source. `apps/web/src/main.ts` supplies the two things only the app knows: the
grid's own filter/sort order for the hit list, and a reveal that goes through the app's canonical
selection transition (`selectActivity`, the same one `onActivitySelect` at `main.ts:6165` takes) after
opening the collapsed WBS branch the row sits in (`wbsPathIds`, the helper "Collapse To…" already
exports). `case "edit.find"` and `case "edit.find-next"` dispatch the pair; `clearWorkspaceFindSession()`
runs on the project switch so a stale result set cannot survive into another project.

Labels moved off the old framing: the Edit-menu row and the Tools rail row read **Find…**, the rail
button and the shortcut-catalogue row read **"Find in the active window"**, the dead `"Search
activities"` key was deleted from the seven baseline catalogues, and `workspace-toolbar-registry.ts`
scopes the Find family's two rows to their own family and dispatches them instead of carrying a
disabled reason.

### Why the schedule and WBS hits come from the model, not the DOM

Measured in the running page (`probe-find-dom.txt`, and scenario 03 of the witness): the activity grid
paints **14** `<tr data-activity-id>` rows while `/preview/health` reports **560** activities for the
project, and collapsing the WBS branches takes the painted count to **0**. A DOM scan there would
silently miss rows, so those two windows are searched in the model the tables render, in the grid's own
order. A register window is different: each one stamps its own rows (`data-resource-row`,
`data-role-row`, `data-risk-row`, …), so there the search reads the displayed text, taking the window's
named marker first and `tbody tr, [role="row"]` inside that pane for a register the map has not named
yet. The marker map is pinned by an anti-rot test that fails if the module emitting a marker stops
emitting it, and the WBS search text is pinned to the cells the register paints (code, name, status,
sequence, `R<n>` revision).

## Four defects, three of them only visible to a real browser

1. **The command moved the user instead of searching where they stood.** Find focused the activity
   quick-search field and forced the schedule window, so a Find opened from Calendars or Resources
   jumped windows. The surface now takes the active window as its argument, which is what Help's scope
   sentence requires.
2. **A dismissed dialog stayed mounted.** `dialog.close()` hides a `<dialog>` but leaves the node in the
   document, so `[data-find-dialog]` kept answering queries after Close or Escape; the removal now
   happens in the `close` listener.
3. **A hit inside a collapsed branch was selected but invisible**, because the table paints only the
   expanded bands. The reveal opens the branch and its ancestors before rendering. The same edit
   removed a hand-written three-field selection and a re-implemented ancestor walk that
   `workspace-wbs-display.ts` already exports — selection and expansion each had two definitions that
   could drift.
4. **Stepping through the hit list dropped the keyboard out of the dialog.** A re-render replaces every
   node in the host, and the control the user was on — the value field mid-edit, the result they just
   activated — went with the old tree, so focus fell to `document.body` while the dialog was still modal.
   The render now records where focus was inside the host and restores it on the equivalent control of
   the new tree (scenario 03 asserts it).

Harness-side, the first runs found three failures of their own, all recorded so the next author does not
repeat them: escaped double quotes inside a `page.evaluate` template literal collapse to bare quotes on
the page side; `JSON.stringify` around a helper that returns page-side *source* compares a code string
to a key, so no window ever became active; and the shortcut catalogue did not open from the first
`[data-desktop-command="help.shortcuts"]` match — two of those four controls are menu rows inside
closed popups that ignore a programmatic click, which `probe-shortcuts-open.txt` shows (the catalogue
opens from the visible control, and its two Find rows read `Ctrl+F` and `F3`).

## Witness: `apps/web/e2e/edit-find-v26.mjs`, 9 of 9

Run against the local full-stack preview on `127.0.0.1:4377` — its own SQLite database at
`.preview/cubi-preview.sqlite3`, the preview persona picker, project `preview-rps-01`, the bundle served
from `dist/web/src/main.bundle.js` (md5 `8aca5816888ff76dc8708c2fbe038c26`, the same bytes the page
loads). Every figure below is from `report.json` in this folder.

| # | scenario | measured |
|---|---|---|
| 01 | the command is reachable | menu row `Find…` with access letter `f`, rail title "Find in the active window", 5 Find controls, catalogue rows `shortcut.find=Ctrl+F`, `shortcut.find-next=F3` |
| 02 | Ctrl+F searches the active window | active window `Calendars`, dialog line "Search in window: Calendars", buttons find/next/close, activity quick-search unchanged (`""` → `""`) |
| 03 | a row the table has not painted | painted 14 → collapse-all → **0** painted, yet the dialog lists `A200`; the reveal paints 1 band, `aria-selected` on `A200`, dialog still open, 0 API writes |
| 04 | Find Next walks and wraps | value `and` → 4 hits (`A120 A140 A180 A200`), F3 order `A140 → A180 → A200 → A120`, and the focused row matches that order with the dialog closed |
| 05 | match case is the user's choice | `project` = 2 hits insensitive, "No occurrence in this window." with case on |
| 06 | honest refusals | "Enter a value to find." for blank, "No occurrence in this window." for absent, 0 API writes |
| 07 | a register window searches its own rows | Calendars: 2 rows, 2 hits, hit `row:0` with the matching field named (`project field`), row selected (`CUBI-RPS-CAL`) |
| 08 | the WBS window | 14 painted nodes, 7 hits, 7 of them through the register's own columns, **0** hits outside the painted rows, node `wbs:WBS-RPS-ROOT` selected |
| 09 | Persian | `dir="rtl"`, labels «مقدار مورد جست‌وجو» / «حساس به حروف بزرگ/کوچک», buttons «یافتن» / «یافتن مورد بعدی» / «بستن», note «هیچ موردی در این پنجره پیدا نشد.» and no English string |

0 uncaught exceptions, 0 console errors, 0 API failures. The only `/api/` POST recorded in the whole run
is `POST /api/projects/preview-rps-01/open`, issued by the login step; scenarios 03 and 06 additionally
assert zero writes across their own Find calls against a baseline taken before them. The account's stored
locale is Persian, so `initialLocale: "fa"` is recorded rather than assumed — a label assertion written
for English fails on «یافتن…» if the run does not set the language first.

## Two Help statements this unit records instead of implementing

The Tip printed inside both Find tables (`pages.txt:3016-3025`, `5061-5069`) narrows a window that shows
several views at once to the view the user selected. CUBI searches every row of the active window, which
is the wider reading; it is named on the verdict rows rather than written up as parity.

The matrix cell that called this "global search" is corrected by this unit's own commit, because this
unit is the evidence that contradicts it. The keyboard register rows K011/K012 stay the keyboard line's
to re-measure, and the design/demo surface `apps/web/src/workspace-visual-demo.ts` still titles a mock
window "Global Search" (lines 70, 972, 1185) — `renderVisualDemo` is imported only by tests, and
`main.ts:7695-7698` canonicalizes legacy demo URLs with the comment that the demo module "is never
mounted as a second application shell", so no deployed surface carries that wording.

## Status, blocker, limits

`WIRED_WRITE`, not `VERIFIED`. The witness ran on the local preview bundle; promotion needs the owner's
production test account. Find has no route of its own — it is a client-side surface — and `/app` is
served only after login, so no read-only pass can show whether the active-window scope is live on
production: `production-readonly-probe.txt` holds four unauthenticated GETs (health 200
`{"status":"ok"}`, remote-exchange catalogue 401, `/app?project=cubi-hq&view=live` 302, `/api/session`
401 `SESSION_REQUIRED`) that prove the missing account and nothing about the build. Nothing was written
to production and no production setting was changed.

Find matches a value as a substring, which is what "a value you specify" implies, and that is a limit
worth stating: an id like `A200` also answers for `A2001`. Every hit therefore names the field that
matched, so a hit is never an unexplained highlight.
