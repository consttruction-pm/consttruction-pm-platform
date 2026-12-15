# CB-36 — the two enterprise code dictionaries on the Dictionaries rail: functional witness (run 5)

- Contract: `cubi-dictionary-codes-v26.v1` (`apps/web/e2e/dictionary-codes-v26.mjs`)
- Measured tree: `gitHead` = `testedCodeSha` = `505a8884e2479049b3126b702527f0873bb85a5d`, with `git status --porcelain -- apps/web` empty at capture, so the tree that answered is the tree that lands. The branch descends from main `1623c51bc`, which is still `origin/main` and still the merge-base, so no merge of main was pending when this run was measured.
- Captured: 2026-12-15T19:01:51.217Z → 19:03:41.242Z. Preview http://127.0.0.1:56374 — the harness booted it (`python -m construction_pm.preview --web-root apps/web --database <temp> --port <free> --reset`), on a temporary database, and no other line's preview (4216/4299/4226) was read or restarted.
- Result: 11 scenarios, 11 pass / 0 fail; exceptions 0; console errors 0; 5xx 0; writes 4 = 2 `POST /api/projects/preview-rps-01/open` + 2 `POST /api/projects/preview-rps-01/p6/codes`.
- `evidenceCommitSha` is `null` because, correctly, the commit holding this directory does not exist while the run measuring it is being made. It is recorded by `git log` for this path.

## Scenarios, with the fields the harness wrote

| id | what it scores | measured |
| --- | --- | --- |
| 01 | the Dictionaries rail enables both code rows and binds each to its own dialog command | `railRows` 4: `enterprise.udfs=admin.udfs`, `dict.activity-codes=tools.activity-codes`, `dict.resource-codes=dialog.resource-codes`, `dict.project-codes=dialog.project-codes`<br>all `disabled: false`, all with empty `reason`<br>`denialNodes` 0<br>`overflow` 0<br>sensor `publish.pdf` still `disabled: true` with its reason |
| 02 | the window opens on the *read* dictionary, and the read-and-empty sentence is not the not-read-yet sentence | `serverAreaRows` [] (no RESOURCE-area code exists on a fresh database)<br>`domRows` []<br>`empty` "No resource codes are stored in this project's dictionary yet…"<br>`openAttempts` [{attempt 1, clicks 1, windowOpen true, openDialogs ["resource-codes"]}] |
| 03 | typing a code and pressing Add stores a RESOURCE-area row the server then answers | `typed` 5 fields, all `method: key-events`: `codeId=CB36RESPDEPT`, `name=Responsible Department`, `valueId=ENG`, `value=Engineering`, `description=Engineering department`<br>`domRow.cells` ["CB36RESPDEPT", "Responsible Department", "RESOURCE / GLOBAL", "Engineering — Engineering department"]<br>`stored` `{"id":"CB36RESPDEPT","name":"Responsible Department","area":"RESOURCE","scopeKind":"GLOBAL","scopeKey":"cubi-preview-tenant","tenant":"cubi-preview-tenant","values":["ENG"]}`<br>`writes` 1 → `POST /api/projects/preview-rps-01/p6/codes` |
| 04 | the stored row survives a full reload, and a reopen does not reprint the previous visit's answer | `domRows` ["CB36RESPDEPT"]<br>`serverRows` ["ACTIVITY_STATUS", "CB36RESPDEPT", "DISCIPLINE"]<br>`notice` absent, `refusal` absent<br>`openAttempts` [{attempt 1, clicks 1, windowOpen **false**, openDialogs []}, {attempt 2, clicks 1, windowOpen true, openDialogs ["resource-codes"]}] |
| 05 | Project Codes lists its own area only, stores its own row, and leaves the seeded activity dictionary alone | `domRows` ["CB36PROJTYPE"]<br>`stored` PROJECT / GLOBAL, `scope_key` = the tenant, values ["EPC"]<br>`activityRows` ["ACTIVITY_STATUS", "DISCIPLINE"] unchanged<br>`writes` 1 |
| 06 | an id the other window owns is refused by name with no request sent | `refusal` "That code id belongs to another subject area of the same dictionary; ids are unique across the project's codes, not per area."<br>`fields.codeId` still "CB36PROJTYPE" (kept for correction)<br>`writes` 0<br>`kept` ["CB36PROJTYPE:PROJECT"] |
| 07 | a same-area duplicate and a case-only value pair each say what is wrong | `duplicate` "This dictionary already stores a code with that id…"<br>`caseOnly` "The value id and the value differ only by letter case…"<br>`writes` 0 |
| 08 | an incomplete form names the field and stores nothing | `refusal` "Fill every required field before storing the code."<br>`fields` `{"codeId":"CB36BLANK","name":"Blank probe","valueId":"","value":"","description":""}`<br>`writes` 0 |
| 09 | Reload re-reads the table, and Help's un-persistable controls are named instead of drawn | `rows` ["CB36RESPDEPT"] = `serverRows`<br>`maxLengthControls` 0, `deleteControls` 0, `shiftControls` 0<br>`limits` node quotes Max Length, Shift Up/Down and Delete |
| 10 | fa/RTL renders the same contract in Persian | `heading` «کدهای منابع»<br>`rows` ["CB36RESPDEPT"]<br>`lang` fa, `dir` rtl, `notice` "" |
| 11 | the run wrote only the two creates and left no error | `dictionaryWrites` 2<br>`writeCensus` 4<br>`dictionaryRows` ["ACTIVITY_STATUS:activity", "CB36PROJTYPE:project", "CB36RESPDEPT:resource", "DISCIPLINE:activity"]<br>`typed` 5/5 `key-events` |

## What makes this a witness rather than a smoke test

- Scenario 01's zero denial strings is not taken on faith: the same census reads the
  `publish.pdf` rail row through the same code path, and it still reports
  `disabled: true` with its reason ("Publishing writes to an external target; this deployment
  exposes no publishing endpoint"). A sensor that can see a live denial cannot be blind here.
- Scenario 04 is the CB-36 product assertion. The first implementation patched only
  `{ busy: true, error: null }` onto the state left by the previous visit, so after a reload the
  reopened window still printed "Stored the resource code CB36RESPDEPT" over a row the read had
  not re-confirmed. `dictionaryReadResult` (`apps/web/src/workspace-code-dictionary.ts:93`,
  wired at `apps/web/src/main.ts:4484`) makes a read replace the notice, the refusal, the draft
  and the busy flag, and the scenario asserts `notice` and `refusal` are both absent while the
  row is present.
- Scenario 06 proves the schema's uniqueness rule from the UI: `PRIMARY KEY (tenant_id,
  project_id, code_id)` (`src/construction_pm/p6_code_repository.py:80`) is not per area, so the
  resource window must refuse `CB36PROJTYPE` even though its own listing never shows that row —
  and it must refuse it before sending, which `writes: 0` measures.
- Every value the form stores was typed with real `Input.dispatchKeyEvent` events, and the
  `method` per field is recorded, so a pass cannot come from a `value` assignment the operator
  could never have produced.

## The press census, and the one open that needed a second press

Five windows are opened in this run and each press is recorded (attempt index, what the
capture-phase click sensor saw reach the document, whether a dialog ended open, which dialogs
were open). Four opened on attempt 1. Scenario 04 — the open immediately after `page.reload` —
delivered 1 click on attempt 1 and left no dialog open, then opened on attempt 2. That is the
exact hazard that killed run 1 with `WAIT_TIMEOUT: resource-codes window open`: the boot-time
render passes replace the rail rows wholesale after a reload, so a press can land on a node the
next render discards. `openDictionaryWindow` waits until the row owns its own press point
(`document.elementFromPoint` containment), retries up to three real presses, and fails with the
whole attempt list if none opens. Nothing was relaxed: a keyboard-free, pointer-trusted press
still has to open the window; only the harness stopped racing the repaint silently.

Run history, disclosed rather than smoothed over: run 1 (`963ed38d6`) was red at scenario 04 for
that reason; run 2 (`963ed38d6`) and run 3 (`5abed55c0`) were green but measured a harness whose
retry edits were still uncommitted, and run 4 (`1ca4850bc`) was green with a press census that
happened to be all-first-press. This run is the one whose `gitHead` equals the committed, clean
head, so the numbers in `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` and in the verdict rows
come from this artifact and from nothing else.

## Frames

| file | bytes | sha256 |
| --- | --- | --- |
| `01-dictionaries-rail-en.png` | 219289 | `3f49ecba363d3176`… |
| `02-resource-codes-opened.png` | 258320 | `3fbc7aaf834eb77d`… |
| `03-resource-code-stored.png` | 256161 | `a2d97713ae5b1a16`… |
| `04-resource-code-after-reload.png` | 254339 | `7a74a4d6a279ff68`… |
| `05-project-code-stored.png` | 255856 | `e22a22f1c8209f75`… |
| `06-cross-area-refusal.png` | 260201 | `365afb42d5ed6844`… |
| `07-duplicate-and-case-refusals.png` | 259299 | `92e5a9a89ca00c9a`… |
| `08-incomplete-refusal.png` | 255236 | `af4e2a36521c5608`… |
| `09-reload-and-honest-limits.png` | 254339 | `7a74a4d6a279ff68`… |
| `10-resource-codes-fa-rtl.png` | 226295 | `7f4bb0010ab89a8d`… |

Duplicate frame, disclosed rather than deleted: `04-resource-code-after-reload.png` and
`09-reload-and-honest-limits.png` hold the same 254339 bytes with the same digest. Both scenarios
end on the resource window showing one stored row and the limits note, so the picture is the same
twice; what differs is the measurement above — 04 asserts the row survived a reload *and* that the
window carried no stale notice, while 09 asserts the listing equals a fresh server read *and* that
`maxLengthControls`, `deleteControls` and `shiftControls` are all 0.

## What this unit does not claim

Help's dialog also edits a stored definition, deletes one, and carries Max Length and Shift
Up/Down. The deployed contract stores none of that: the repository raises
`IMMUTABLE_CODE_DEFINITION` for any change to an existing row (`p6_code_repository.py:99-100`),
there is no DELETE route for a definition, and no column holds a max length or an order. The
window says so in `[data-code-dictionary-limits]` instead of drawing controls that could not store
anything, and the two register rows stay PARTIAL rather than being promoted to MATCH.
