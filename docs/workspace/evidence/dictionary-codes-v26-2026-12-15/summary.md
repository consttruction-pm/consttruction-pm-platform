# CB-36 — the two enterprise code dictionaries on the Dictionaries rail: functional witness (run 9)

- Contract: `cubi-dictionary-codes-v26.v1` (`apps/web/e2e/dictionary-codes-v26.mjs`)
- Measured tree: `gitHead` = `testedCodeSha` = `7ee4f4356f94a9ac4aff009342b0bb079650c2af`, and the harness records `appsWebStatusAtCapture` =
  `[]` before it opens a browser (it refuses the run otherwise), so the served bundle is
  the one that commit holds — the tree that answered is the tree that lands.
- Captured: 2026-12-15T20:52:05.938Z → 2026-12-15T20:53:30.247Z. Preview http://127.0.0.1:55040 — the harness booted it
  (`python -m construction_pm.preview --web-root apps/web --database <temp> --port <free> --reset`) on a temporary database,
  with `<clone>/src` first on `PYTHONPATH` (`apps/web/e2e/preview-e2e.mjs:1813`), so the merged runtime is the one that
  answered; no other line's preview (4216/4299/4226) was read or restarted.
- Result: 11 scenarios, 11 pass / 0 fail; exceptions 0; console
  errors 0; 5xx 0; writes 4 = 2 `POST /api/projects/preview-rps-01/open` +
  2 `POST /api/projects/preview-rps-01/p6/codes`.
- `evidenceCommitSha` is `null` because, correctly, the commit holding this directory does not exist while the run
  measuring it is being made. It is recorded by `git log` for this path.

## Scenarios, with the fields the harness wrote

| id | what it scores | measured |
| --- | --- | --- |
| 01 | the Dictionaries rail enables both code rows and binds each to its own dialog command | `railRows` 4: `enterprise.udfs=admin.udfs`, `dict.activity-codes=tools.activity-codes`, `dict.resource-codes=dialog.resource-codes`, `dict.project-codes=dialog.project-codes`<br>every row `disabled: false` with an empty `reason`<br>`denialNodes` 0<br>`overflow` 0<br>sensor `publish.pdf` still `disabled: true` with its reason |
| 02 | the window opens on the *read* dictionary, and the read-and-empty sentence is not the not-read-yet sentence | `serverAreaRows` [] (no RESOURCE-area code exists on a fresh database)<br>`domRows` []<br>`empty` "No resource codes are stored in this project's dictionary yet. Define the first one below; this window lists what the project service returns and never shows a sample row."<br>`openAttempts` [{attempt 1, clicks 1, windowOpen true, openDialogs ["resource-codes"]}] |
| 03 | typing a code and pressing Add stores a RESOURCE-area row the server then answers | `typed` 5 fields, methods ["key-events"]: codeId=CB36RESPDEPT, name=Responsible Department, valueId=ENG, value=Engineering, description=Engineering department<br>`domRow.cells` ["CB36RESPDEPT", "Responsible Department", "RESOURCE / GLOBAL", "Engineering — Engineering department"]<br>`stored` `{"id":"CB36RESPDEPT","name":"Responsible Department","area":"RESOURCE","scopeKind":"GLOBAL","scopeKey":"cubi-preview-tenant","tenant":"cubi-preview-tenant","values":["ENG"]}`<br>`writes` 1 → `POST /api/projects/preview-rps-01/p6/codes` |
| 04 | the stored row survives a full reload, and a reopen does not reprint the previous visit's answer | `domRows` ["CB36RESPDEPT"]<br>`serverRows` ["ACTIVITY_STATUS", "CB36RESPDEPT", "DISCIPLINE"]<br>no `notice`, no `refusal`<br>`openAttempts` [{attempt 1, clicks 1, windowOpen true, openDialogs ["resource-codes"]}] |
| 05 | Project Codes lists its own area only, stores its own row, and leaves the seeded activity dictionary alone | `domRows` ["CB36PROJTYPE"]<br>`stored` `{"id":"CB36PROJTYPE","name":"Project Type","area":"PROJECT","scopeKind":"GLOBAL","scopeKey":"cubi-preview-tenant","tenant":"cubi-preview-tenant","values":["EPC"]}`<br>`activityRows` ["ACTIVITY_STATUS", "DISCIPLINE"] unchanged<br>`writes` 1 |
| 06 | an id the other window owns is refused by name with no request sent | `refusal` "That code id belongs to another subject area of the same dictionary; ids are unique across the project's codes, not per area."<br>`fields.codeId` still "CB36PROJTYPE" (kept for correction)<br>`writes` 0<br>`kept` ["CB36PROJTYPE:PROJECT"] |
| 07 | a same-area duplicate and a case-only value pair each say what is wrong | `duplicate` "This dictionary already stores a code with that id. Choose another id or edit the existing row's values in the database owner's tool."<br>`caseOnly` "The value id and the value differ only by letter case. The dictionary stores one value per spelling, so give them distinct text."<br>`writes` 0 |
| 08 | an incomplete form names the field and stores nothing | `refusal` "Fill every required field before storing the code."<br>`fields` `{"codeId":"CB36BLANK","name":"Blank probe","valueId":"","value":"","description":""}`<br>`writes` 0 |
| 09 | Reload re-reads the table, and Help's un-persistable controls are named instead of drawn | `rows` ["CB36RESPDEPT"] = `serverRows` ["CB36RESPDEPT"]<br>`maxLengthControls` 0, `deleteControls` 0, `shiftControls` 0<br>`limits` node quotes Max Length, Shift Up/Down and Delete |
| 10 | fa/RTL renders the same contract in Persian | `heading` «کدهای منابع»<br>`rows` ["CB36RESPDEPT"]<br>`lang` fa, `dir` rtl, `notice` "" |
| 11 | the run wrote only the two creates and left no error | `dictionaryWrites` 2<br>`writeCensus` 4<br>`dictionaryRows` ["ACTIVITY_STATUS:activity", "CB36PROJTYPE:project", "CB36RESPDEPT:resource", "DISCIPLINE:activity"]<br>`typed` 5/5 `key-events` |

## What makes this a witness rather than a smoke test

- Scenario 01 is a census over rails, not a spot-check of the two rows this unit changed: it reads
  `enterprise.udfs` and `tools.activity-codes` too, and each row carries its own `disabled` and `reason` fields. That
  structure is what lets the zero denial count mean anything — a
  harness blind to denials would also report zero here, so the sentence pairs the count with the live denial it can still see.
- Scenario 04 is the CB-36 product assertion. The first implementation patched only `{ busy: true, error: null }` onto
  the state left by the previous visit, so after a reload the reopened window still printed "Stored the resource code
  CB36RESPDEPT" over a row the read had not re-confirmed. `dictionaryReadResult`
  (`apps/web/src/workspace-code-dictionary.ts:94`, wired at `apps/web/src/main.ts:4522`) makes a read replace the notice,
  the refusal, the draft and the busy flag, and the scenario asserts both are absent while the row is present.
- Scenario 06 proves the schema's uniqueness rule from the UI: `PRIMARY KEY (tenant_id, project_id, code_id)`
  (`src/construction_pm/p6_code_repository.py:80`) is not per area, so the resource window must refuse
  CB36PROJTYPE even though its own listing never shows that row — and it must refuse it before sending, which
  `writes: 0` measures.
- Every value the form stores was typed with real `Input.dispatchKeyEvent` events (5 fields, all
  recorded `key-events`), so a pass cannot come from a `value` assignment the operator could never have produced.

## The press census

5 windows are opened in this run and each press is recorded (attempt index, what the capture-phase click sensor saw
reach the document, whether a dialog ended open, which dialogs were open): 5 presses opened the 5 windows, each on its first press, and the capture-phase sensor saw exactly 1 click reach the document for 5 of them. The reload-adjacent open (scenario 04) took one press this time, where run 5 on `505a8884e` recorded 6 presses for 5 opens and scenario 04 needed a second: the hazard is timing-dependent, so it is recorded per attempt here rather than asserted away in prose. The repaint
race itself is real: the boot-time render passes replace the rail rows wholesale, so a press can land on a node the next render discards,
which is what killed run 1 with `WAIT_TIMEOUT: resource-codes window open`. `openDictionaryWindow` waits until the row
owns its own press point (`document.elementFromPoint` containment), retries up to three real presses, and fails with the
whole attempt list if none opens. Nothing was relaxed: a keyboard-free, pointer-trusted press still has to open the window;
only the harness stopped racing the repaint silently.

Run lineage, disclosed rather than smoothed over: run 1 (`963ed38d6`) was red at scenario 04 for that reason; runs 2-3
(green) measured heads whose harness or comment edits were still uncommitted; run 4 (`1ca4850bc`) and run 5 (`505a8884e`)
were green on committed, clean heads, and run 5's artifact — 6 presses for 5 opens,
4 on the first press, scenario 04 needing a second — is the blob committed at `9ad3798b1`.
Run 9 measures `7ee4f4356`, which contains main: `git rev-list --merges --first-parent -1 7ee4f4356` is
`7ee4f4356`, main `9befc3418` merged in, and `git merge-base 7ee4f4356 origin/main` =
`9befc3418`, so nothing of main is outstanding. That merge brought 25 files:
6 of them under `apps/web/src` (`scenario-difference-report.test.ts`, `scenario-difference-report.ts`, `scenario-merge-dialog.test.ts`, `scenario-merge-dialog.ts`, `scenario-reasons.test.ts`, `scenario-reasons.ts`) and 2 under
`src/` (`scenario_diff.py`, `scenario_merge.py`). Neither half of that delta is this unit's own code — all 9 files it owns are bit-identical across `7ee4f4356`, asserted blob by blob — but the merge still moved 6 module(s) into the bundle this window runs in and 2 file(s) into the service it talks to (`<clone>/src` first on `PYTHONPATH`, `apps/web/e2e/preview-e2e.mjs:1813`), which is the runtime the browser exercises, so the run was repeated rather than carried: `apps/web/src` is `741a706ca` here against
`854173826` at run 5's head, and `7ee4f4356:src` equals `origin/main:src`
(`55200253019f6747a7c1bc1176fd20acea7bb711`). The merge is a superset rather than a replacement: the blobs at `7ee4f4356` still hold
`cmd("dict.resource-codes")`, `cmd("dict.project-codes")` and the `dictionaryReadResult(` wiring (the line numbers cited in
this document are read out of those blobs). Run 8 measured `6b06128ed` all-green with 5 presses for 5 opens and its artifact is parked beside this directory; it ran `apps/web/src` `ad83f8b79`, which this head no longer holds, so run 9 re-runs the whole scenario list against the merged tree instead of extending that record. Drift since run 5's head is 90 files in total. This run is
the artifact committed beside this document.

## Frames

| file | bytes | sha256 |
| --- | --- | --- |
| `01-dictionaries-rail-en.png` | 219289 | `3f49ecba363d3176`… |
| `02-resource-codes-opened.png` | 258320 | `3fbc7aaf834eb77d`… |
| `03-resource-code-stored.png` | 256161 | `a2d97713ae5b1a16`… |
| `04-resource-code-after-reload.png` | 254339 | `7a74a4d6a279ff68`… |
| `05-project-code-stored.png` | 255856 | `e22a22f1c8209f75`… |
| `06-cross-area-refusal.png` | 260201 | `365afb42d5ed6844`… |
| `07-duplicate-and-case-refusals.png` | 259266 | `72e685ad640eda34`… |
| `08-incomplete-refusal.png` | 255232 | `5e0082fecc5f54b1`… |
| `09-reload-and-honest-limits.png` | 254361 | `d5093064e44609e2`… |
| `10-resource-codes-fa-rtl.png` | 226295 | `7f4bb0010ab89a8d`… |

Every frame in this directory is byte-distinct from the others.

## What this unit does not claim

Help's dialog also edits a stored definition, deletes one, and carries Max Length and Shift Up/Down. The deployed contract
stores none of that: the repository raises `IMMUTABLE_CODE_DEFINITION` for any change to an existing row
(`p6_code_repository.py:99-100`), there is no DELETE route for a definition, and no column holds a max length or an order.
The window says so in `[data-code-dictionary-limits]` instead of drawing controls that could not store anything, and the
two register rows stay PARTIAL rather than being promoted to MATCH.
