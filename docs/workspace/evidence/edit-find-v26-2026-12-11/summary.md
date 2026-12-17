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
`tools-verify-summary-quotes.cjs` re-runs that check over the 15 clauses quoted in this file and writes
`summary-quotes-check.txt` (`SUMMARY-QUOTES-OK`).

### A second "find, find next" in the same corpus, for a different surface

The words are not unique to this command, and the difference matters for the next reader of this row. On
a page whose footer names `Page 113 of 187`, the Reflection Differences display lists among its
operations: "copy, select all, find, find next, print preview. expand all, and collapse all"
(`pages.txt:33859-33860`) — a *report* surface, where CUBI already implements its own search
(`findInReport`/`nextFinding`, tested at `apps/web/src/scenario-difference-report.test.ts:210`) and where
a collapsed band is deliberately not searched because the report only merges what it shows. Edit ▸ Find
is a different command with its own scope sentence, and that sentence says *active window*, which is why
this unit searches the window's model rather than its painted rows.

That same page footer is the reason a citation here is keyed `N of M` and never `N`: this one `pages.txt`
carries 15 different totals (5, 6, 16, 18, 28, 31, 48, 49, 61, 66, 68, 79, 93, 187 and 3), so "p.113" and
"p.30" are not even pages of the same document. The verifier keys each page by its footer text, so a
clause can only be found on the page that names itself.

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

Harness-side, the first runs found four failures of their own, all recorded so the next author does not
repeat them: escaped double quotes inside a `page.evaluate` template literal collapse to bare quotes on
the page side; `JSON.stringify` around a helper that returns page-side *source* compares a code string
to a key, so no window ever became active; the shortcut catalogue did not open from the first
`[data-desktop-command="help.shortcuts"]` match — two of those four controls are menu rows inside
closed popups that ignore a programmatic click, which `probe-shortcuts-open.txt` shows (the catalogue
opens from the visible control, and its two Find rows read `Ctrl+F` and `F3`); and the preview account's
stored locale is Persian, so a label assertion written for English fails on «یافتن…» unless the run sets
the language first — the report records `initialLocale` instead of assuming it.

## Witness: `apps/web/e2e/edit-find-v26.mjs`, 9 of 9 on the final head

Run against the local full-stack preview on `127.0.0.1:4377` — its own SQLite database at
`.preview/cubi-preview.sqlite3`, the preview persona picker, project `preview-rps-01`. The report names
the bytes it ran rather than a path someone guessed: `servedBundle` is read inside the browser from the
`src` attribute the document itself carries (`/dist/main.bundle.js`, app.html:29), and it reports
`status 200`, `5217180` bytes and sha256 `19d368e94657a2b12bb9846600ef854a7938d7a340426ea6320a6b9247915181`
— md5 `8aca5816888ff76dc8708c2fbe038c26`, the same hash as the file on disk and as the copy that answers
under `/dist/web/src/main.bundle.js`. Every figure in the table below is from `report.json` in this
folder, which is the last of the runs recorded here.

### Five runs, and what the middle one taught

Run 9 passed 9 of 9 on the pre-merge head (`report-run9-f5c5e00eb.json`, `witness-run9.log`). Run 10 —
same browser, same server, on the tree after `origin/main` was merged — failed scenario 01 with
`WAIT_TIMEOUT: shortcut catalogue` (`witness-run10-merged-red.log`), even though the merge changed no
client source: `git diff f5c5e00eb..692f59275 -- apps/web/src` is empty and the rebuilt bundle hashed
identically. `probe-shortcuts-merged.mjs` (output in `probe-shortcuts-merged.txt`) then reproduced the
exact activation on that served build and got the catalogue open from the first programmatic click on
the visible `button:Help` — 28 rows, the Find row present, node `connected: true`, no page errors — so
the red run was the shell replacing the dialog node between click and paint, not a regression.
`openDialog` says as much in its own comment: "A handler may re-render the shell, and a render replaces
every dialog node it held."

Run 11 was not the last word because the documentation kept being verified after it. Before the final run
the preview process that had served runs 9–11 had stopped — its access log ends at the last request of run
11 (`preview-stop-boundary.txt`) — so the server was restarted from the same command and the same SQLite
file, and two more runs were taken: 12 on the head carrying the keyboard-row correction, and 13 on the head
that also names those rows inside the report (`witness-run12-merged.log`, `witness-run13-final.log`). Both
passed 9 of 9 with the same served-bundle sha256 as run 11, which is the point of hashing the bytes: two
commits after the first merged-head pass, and the bundle the page loaded never changed.

The harness was changed instead of the assertion. `shortcutRows` now waits after the click, and when the
catalogue is not open it records a census of the miss (how many dialog nodes exist, which are open,
whether they are still connected, what else is modal, the active window), waits out the render, activates
once more, and screenshots the retry; `report.json` carries that as `catalogueRetry`, which is `null` in
the passing run — the retry did not happen there. Rows and the close click are read from
`dialog[data-desktop-dialog="shortcuts"][open]`, the same open-node selector the keyboard line's own
witness uses (`activity-shortcuts-v26.mjs:130`), so a closed leftover node cannot be mistaken for the
catalogue.

| # | scenario | measured |
|---|---|---|
| 01 | the command is reachable | menu row `Find…` with access letter `f`, rail title "Find in the active window", 5 Find controls, catalogue opened by `button:Help` of 4 candidates with no retry (`catalogueRetry: null`), rows `shortcut.find=Ctrl+F`, `shortcut.find-next=F3` |
| 02 | Ctrl+F searches the active window | active window `Calendars`, dialog line "Search in window: Calendars", buttons find/next/close, activity quick-search unchanged (`""` → `""`) |
| 03 | a row the table has not painted | painted 14 → collapse-all → **0** painted, yet the dialog lists `A200`; the reveal paints 1 band, `aria-selected` on `A200`, dialog still open, 0 API writes |
| 04 | Find Next walks and wraps | value `and` → 4 hits (`A120 A140 A180 A200`), F3 order `A140 → A180 → A200 → A120`, and the focused row matches that order with the dialog closed |
| 05 | match case is the user's choice | `project` = 2 hits insensitive, "No occurrence in this window." with case on |
| 06 | honest refusals | "Enter a value to find." for blank, "No occurrence in this window." for absent, 0 API writes |
| 07 | a register window searches its own rows | Calendars: 2 rows, 2 hits, hit `row:0` with the matching field named (`project field`), row selected (`CUBI-RPS-CAL`) |
| 08 | the WBS window | 14 painted nodes, 7 hits, 7 of them through the register's own columns, **0** hits outside the painted rows, node `wbs:WBS-RPS-ROOT` selected |
| 09 | Persian | `dir="rtl"`, labels «مقدار مورد جست‌وجو» / «حساس به حروف بزرگ/کوچک», buttons «یافتن» / «یافتن مورد بعدی» / «بستن», note «هیچ موردی در این پنجره پیدا نشد.» and no English string |

These are the final-run figures: `report.json` records `generatedAt` 2026-12-11T22:49:11Z and a
`testedCodeSha` that is the committed branch head, which itself contains the merge of `origin/main`, so the
witnessed bytes include the keyboard line's K013 work rather than only this unit's branch. 0 uncaught
exceptions, 0 console errors, 0 API failures. The only `/api/` POST recorded in the whole run
is `POST /api/projects/preview-rps-01/open`, issued by the login step; scenarios 03 and 06 additionally
assert zero writes across their own Find calls against a baseline taken before them. The account's stored
locale is Persian, so `initialLocale: "fa"` is recorded rather than assumed — a label assertion written
for English fails on «یافتن…» if the run does not set the language first.

## Two Help statements this unit records instead of implementing

The Tip printed inside both Find tables (`pages.txt:3016-3025`, `5061-5069`) narrows a window that shows
several views at once to the view the user selected. CUBI searches every row of the active window, which
is the wider reading; it is named on the verdict rows rather than written up as parity.

The matrix cell that called this "global search" is corrected by this unit's own commit, because this
unit is the evidence that contradicts it.

The keyboard rows for this command are the keyboard line's to re-measure, and naming them correctly matters: `docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` carries the pair as `ENG-KEY-K035` and `K036` for `Alt-E, F`/`Alt-E, N` and `ENG-KEY-K127` and `K128` for `Ctrl+F`/`<F3>`, all four marked VERIFIED. Two of them are stale in a way worth stating: K035's and K127's measured columns both name `focus-into-control:[data-activity-filter]` — the behaviour this unit removes, so the chord verdict records the old landing point rather than a failure of the new one. K036/K128 measure Find Next as selection stepping (`selection:A100->A110`) and as no visible effect without a prior search, which the remembered session still satisfies in kind. Their rows come from `build-key-matrix.mjs`, which this unit deliberately does not run or edit. `ENG-KEY-K011`/`K012`, by contrast, are File: Check In / Check Out and have nothing to do with Find. The
report itself carries the four ids in a `keyboardRows` field (`editMenu` K035/K036, `shortcuts`
K127/K128) with the stale pair named there too, so the correction lives in the artifact and not only in
this prose.

The design/demo surface `apps/web/src/workspace-visual-demo.ts` still titles a mock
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
