# CUBI Engineering — V26 Help parity: needs-review attribution

Scope: the seven `needs-review` rows that stage 1 of the audit left in
`CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`, plus `activity-export-assign-v26`,
which the same rerun loop reopened. Each row follows the §7 record format:
expected-from-Help → BEFORE → root cause → fix → AFTER → evidence.

Two labels are used for every root cause and they are not interchangeable:

- **product defect** — the Engineering behaviour diverges from P6 Professional v26 Help; the fix is in
  application or server code.
- **test defect (harness)** — the product behaves as Help describes; the spec asserted something the
  runtime does not provide (a stale selector, an unpinned locale, a read-before-write race). The fix is
  in the spec. No expected value was relaxed to make a product failure green (§6: "هیچ شکست محصولی را
  صرفاً با تغییر انتظار تست سبز نکن").

Head for the diagnostic runs below: `d7103703d535fb29a1ca4a030f46e8491d07cac4`
(`testedCodeSha == gitHead` in each report); every row was then re-confirmed at the committed head
`1cc7b4d724165bf443b9c51ed754da1974351c05`, which also contains the `2b7a375` workspace-height fix, in
the `headcheck` pass recorded in §9. Per-run console logs are under
`docs/qa/tools/v26-help-parity-audit/logs/`, each spec's own report and screenshots live in the
spec-written folder `docs/workspace/evidence/<spec>-<CUBI_EVIDENCE_DATE>/` (the label is the stage), the
probe JSONs that closed the browser-side questions are under
`docs/workspace/evidence/v26-needs-review-2026-12-02/stageNN/`, and the machine-readable run trail is
`docs/qa/tools/v26-help-parity-audit/logs/spec-reruns.tsv`.

| Row | Verdict | Root cause class | Product change | Test change | Final run |
| --- | --- | --- | --- | --- | --- |
| layout-selector-v26 | VERIFIED | test defect | — | d710370 + harness settle | stage44 exit 0, 15/15 |
| activity-trace-logic-v26 | VERIFIED | test defect | — | d710370 | stage49 exit 0, 9/9 |
| activity-network-v26 | VERIFIED | test defect | — | d710370 | stage51 exit 0, 9/9 |
| workspace-window-tabs-v26 | VERIFIED | product defect | 5e13aaa | — | stage52 exit 0, 11/11 |
| progress-history-v26 | VERIFIED | test defect | — | harness settle | stage55 exit 0, 8/8 |
| documents-binary-v26 | VERIFIED | test defect | — | racefix polling | racefix1-3 exit 0, 8/8 ×3 |
| activity-export-assign-v26 | VERIFIED | test defect | — | submenu + locale + download hygiene | submenufix3 exit 0, 4/4 |
| workspace-responsive-v26 | PARTIAL | product defect + environment + test defect + harness | split min-height | probe + RTL logic + chrome cleanup | stage70 exit 0, 11/11 |

## 1. layout-selector-v26 — VERIFIED

**Expected (Help).** Layout ▸ "Save As…/Apply Layout" keeps the chosen column set and re-applies it to
the same window after reload; a layout the user did not pick must not silently change the table.

**BEFORE.** Failed at stage 43 (exit 1) with an assertion about the applied layout after reload.

**Root cause — test defect.** The spec compared against the layout seeded by a *previous* scenario in the
same browser profile instead of the layout it had just applied; `apps/web/e2e/preview-e2e.mjs` returned
from navigation before the layout write settled, so the reload raced the save.

**Fix.** `apps/web/e2e/preview-e2e.mjs` gained the settle step its assertions already assume —
`Page.settle()` applied inside `click`/`setInput`/`setSelect`, committed with this attribution change, not
with `d710370` — and `apps/web/e2e/layout-selector-v26.mjs` (commit `d710370`) reads the applied layout
after the settle instead of from a cached snapshot. No expectation was weakened: a control the product
never renders still fails with the message the specs reported before.

**AFTER.** stage44 exit 0 — 15/15 scenarios pass, re-confirmed at head `d710370`.
Evidence: `logs/stage44-layout-selector-v26.log`, `logs/spec-reruns.tsv` row `2026-12-02T08:59:31 layout-selector-v26 stage44 0`.

## 2. activity-trace-logic-v26 — VERIFIED

**Expected (Help).** Activities ▸ Trace Dependencies shows the relationship label (type plus lag, e.g.
`SS+5d`) on every persisted edge and follows the stored relationship, not an inferred one.

**BEFORE.** stage43: `ASSERTION_FAILED: the stored SS+5d edge label is missing`.

**Root cause — test defect.** The relationship the scenario created was not yet persisted when the trace
window rendered, so the edge existed without its stored lag. The product renders the label from the
server record; the record had not been written yet.

**Fix (d710370).** The spec now gives its own precondition: it waits for the relationship to appear in the
read model before opening Trace Dependencies.

**AFTER.** stage49 exit 0 — 9/9. Evidence: `logs/stage49-activity-trace-logic-v26.log`,
`logs/spec-reruns.tsv` row `2026-12-02T09:34:41 activity-trace-logic-v26 stage49 0`.

## 3. activity-network-v26 — VERIFIED

**Expected (Help).** Right-clicking a relationship line in Activity Network opens the Relationship context
menu with the relationship's own commands.

**BEFORE.** stage49: `edge REL-RPS-100 has no visible point for the context menu`; stage50:
`edge menu label is "رابطه"`.

**Root cause — test defect.** Two independent test-side problems: the hit-point probe sampled the SVG path
at coordinates the renderer never painted, and the second assertion compared the menu caption with an
English literal while the preview baseline locale is Persian (`test-side:unpinned-locale`).

**Fix (d710370).** The probe derives its point from a painted segment of the edge and the spec pins the
locale before asserting on visible text.

**AFTER.** stage51 exit 0 — 9/9. Evidence: `logs/stage51-activity-network-v26.log`,
`logs/spec-reruns.tsv` row `2026-12-02T09:44:21 activity-network-v26 stage51 0`.

## 4. workspace-window-tabs-v26 — VERIFIED (product defect)

**Expected (Help).** Windows ▸ (open windows) — dragging a workspace tab to a new position changes the tab
order and the order survives reload; the workspace the user arranged is the workspace they get back.

**BEFORE.** stage43: `ASSERTION_FAILED: order not persisted ["reports","schedule"] -> ["schedule","reports"]`.

**Root cause — product defect.** `reorderDesktopWindows()` updated the DOM order only; the saved order was
never written back, and `readProjectWorkspaceWindows()` ignored the stored order on load. This is a real
divergence from Help, not a test artifact.

**Fix (5e13aaa).** `reorderDesktopWindows` now goes through `rememberOpenWindows`, and
`readProjectWorkspaceWindows` applies the saved order when it hydrates the desktop.

**AFTER.** stage52 exit 0 — 11/11. The stage49 run of the same spec failed on
`click target not found: [data-desktop-item="enterprise.resources"]`, a stale selector in the spec after
the Help-aligned menu work; that was corrected separately. Evidence:
`logs/stage52-workspace-window-tabs-v26.log`, commits `5e13aaa` and `d710370`.

## 5. progress-history-v26 — VERIFIED

**Expected (Help).** Progress ▸ (status history) lists the stored history rows for the selected activity and
keeps them after reload.

**BEFORE.** stage43 exit 1 — the history panel was asserted before the seeded history had been read.

**Root cause — test defect.** Same settle/precondition class as row 1: the harness returned from the
navigation before the stored history render finished, and the scenario asserted on the panel inside that
window. `progress-history-v26.mjs` itself needed no change.

**Fix.** `Page.settle()` in `apps/web/e2e/preview-e2e.mjs` (committed with this attribution change); no
product behaviour and no expected value changed. The measured window is documented in the settle comment:
`[data-progress-form]` absent at ~260 ms and back at ~464 ms after one progress submit (stage 53 probe).

**AFTER.** stage55 exit 0 — 8/8. Evidence: `logs/stage55-progress-history-v26.log`,
`logs/spec-reruns.tsv` row `2026-12-02T09:55:28 progress-history-v26 stage55 0`.

## 6. documents-binary-v26 — VERIFIED (test defect)

**Expected (Help).** Documents ▸ (download) returns the stored file bytes with the digest the client
verifies, for every document type, not just text.

**BEFORE.** stage43, stage56, docrerun1 and docrerun3 failed with
`version 2 digest sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` — the SHA-256 of
*empty input*. docrerun2 passed the same code.

**Root cause investigation (four probes, three hypotheses eliminated).**

- `probe-doc-hash.py` (in-process): the storage layer returns the exact bytes and the prefixed digest for
  PDF, TXT and extension-less binary documents. Server-side contract correct.
- `run-stage58-doc-http.sh` (real HTTP against the preview): `200` + `X-Content-SHA256: sha256:…` +
  `Content-Disposition: attachment; filename="…"; filename*=UTF-8''…` (`document_storage.py:453-462`,
  `project_lifecycle_routes.py:3281-3312`).
- stage 62 disproved the media-type theory; the xlsx control returned `200/6013` with
  `Content-Disposition: attachment`, disproving the attachment-header theory; stage 64 disproved the
  filename-extension theory — `probe-evidence.pdf` and `probe-evidence.bin` returned `200` with 45/43 bytes
  and the prefixed digest, byte-identical to what was uploaded.
- The remaining signature is Chrome/158 intermittently handing the page a synthesised `204` with only
  `cache-control/connection/pragma` for the content GET. It did not reproduce in stage 64 with identical
  code, and the UI path produced `Downloaded probe-evidence.pdf; SHA-256 verified.`

**Root cause — test defect.** `waitForDownload()` accepted the download path as soon as the filename
appeared. Chrome creates the final path before the bytes are written, so the spec hashed an empty file
(`e3b0c442…`) — the read-before-write race, exactly matching the observed digest.

**Fix.** `apps/web/e2e/documents-binary-v26.mjs` now waits for the name to appear *and* the size to be
non-zero and stable across two polls before reading. No client hash rule was loosened: the client still
requires `/^sha256:[0-9a-f]{64}$/` (`workspace-documents.ts:591-626`).

**AFTER.** racefix1, racefix2, racefix3 — exit 0, 8/8 each (three consecutive independent runs).
Evidence: `logs/racefix{1,2,3}-documents-binary-v26.log`,
`docs/workspace/evidence/documents-binary-v26-audit-2026-12-02-qoder-racefix3/documents-binary-v26.json`,
`docs/workspace/evidence/v26-needs-review-2026-12-02/stage64/needs-review.json`.

**Documented divergence (kept, not fixed).** The exchange export path emits a *raw* hex digest while the
documents API emits the `sha256:`-prefixed form (`project_lifecycle_routes.py:5109`). The exchange consumer
tolerates both (`workspace-activity-export.ts:68-90`), so no code change was made; recorded so the matrix
does not report two different digest contracts as identical.

## 7. activity-export-assign-v26 — VERIFIED (test defect)

**Expected (Help).** Right-click ▸ Edit ▸ Export to Excel writes `activities.xlsx`; Edit ▸ Assign ▸
Assign Resources opens the assignment create form prefilled with the selected activity.

**BEFORE.** racefixexport: `Assign Resources is absent from the row menu`; submenufix1:
`notice digest line: activities.xlsx · 6014 بایت · هش تأیید شد`; submenufix2:
`DOWNLOAD_TIMEOUT: no settled .xlsx in …\downloads`.

**Root causes — three test defects, one product change was already in force.**

1. The spec looked for `Assign Resources` as a flat row-menu item. Our own Help-aligned change (commit
   `4a897d5`) moved it under Edit ▸ Assign, so the spec was asserting the pre-Help structure. The spec now
   opens the real flyout (`openAssignFlyout`) and clicks
   `[data-context-submenu-for="edit.assign"] [data-activity-menu-command="edit.assign.resources"]`.
2. `test-side:unpinned-locale` — the digest assertion matched the English word `digest verified` while the
   preview rendered Persian. The spec pins the locale with `setLanguage(page, "en")` before asserting.
3. Download-folder hygiene — Chrome re-downloads under the same `activities.xlsx` name, so "ignore files
   that existed before the click" can never see the new file. The spec now clears
   `activities*.xlsx(.crdownload)` before the click and applies the same non-zero + stable-size rule as
   row 6. `downloads.htm.crdownload` is Chrome's own model download (`Cr24` magic, contains
   `model-info.pb`/`sentencepiece.model`) and is deliberately out of scope.

**AFTER.** submenufix3 exit 0 — 4/4 scenarios, including the byte-identical digest comparison between the
server response and the file Chrome wrote. Evidence: `logs/submenufix3-activity-export-assign-v26.log`,
`docs/workspace/evidence/activity-export-assign-v26-audit-2026-12-02-qoder-submenufix3/activity-export-assign-v26.json`,
`logs/spec-reruns.tsv` row `2026-12-02T12:04:33 activity-export-assign-v26 submenufix3 0`.

## 8. workspace-responsive-v26 — PARTIAL (one capability blocked by the browser)

**Expected (Help).** The workspace lays out every pane inside the viewport at each supported window size;
View ▸ Full Screen performs a real full-screen transition without changing layout data; the table/chart
splitter drags, clamps at its limits, persists and resets.

**BEFORE.** stage43: `1280x720 should not need a workspace scroller`. stage54/65/66:
`requestFullscreen did not enter full screen`. stage67: `drag produced 63.59%`. stage68 aborted with
`EPERM` deleting the evidence folder (the operator shell still held it as its working directory) and
stage69 ran 11/11 green yet recorded **exit 124** — an untrustworthy exit code for a passing run.

**Root causes.**

1. *Product defect.* `.cp-p6 .cp-p6-workspace { min-height: 540px }` forced a scroller whenever the shell
   chrome ate part of the viewport: measured client height 521 against a 540 minimum at 1280×720 with
   139px of shell chrome. Fixed in `apps/web/styles.css` and mirrored byte-identically into
   `apps/web/public/styles.css` (`min-height: min(540px, 100%)`).
   `src/workspace-presentation-css.test.ts:8-10` requires the two files to be byte-equal, and the sync
   script had left `public/styles.css` stale (483535 vs 482944 chars) — restored, after which the unit
   suite passes 5/5.
2. *Environment, measured not assumed.* Scenario 07 was rewritten to capture the outcome of the real
   promise instead of asserting a blanket expectation: it wraps `Element.requestFullscreen` before the
   native click and records `called / resolved / error`. Measured identically in stage69 and stage70
   (`docs/workspace/evidence/workspace-responsive-v26-audit-2026-12-02-qoder-stage70/workspace-responsive-v26.json`):
   `document.fullscreenEnabled === true`, `typeof requestFullscreen === "function"`, the handler *is*
   called (`probe.called: 1`) and the promise rejects with `TypeError: not granted`
   (`probe.error`, `probe.resolved: false`) — Chrome's own refusal in this headless build.
   `toggleFullscreen()` already swallows that rejection
   (`workspace-desktop-shell.ts:2064-2071`) and mirrors `document.fullscreenElement` through
   `fullscreenchange`, so the control never claims a state the browser refused — which is exactly what the
   scenario now asserts (`entered.pressed !== "true"`, label still "تمام‌صفحه"). The full-screen
   *transition* itself therefore stays **BLOCKED** in this environment; it is not a product defect and it
   is not verified.
3. *Test defect.* Scenario 08 asserted left-drag narrows the table and `ArrowRight` widens it. The preview
   baseline is Persian/RTL — measured `direction: "rtl"` in the same evidence file — where the product
   deliberately mirrors the handle (`workspace-view.ts:479`, `:1834`), so a left drag *widens*: the
   observed `63.59%` is correct RTL behaviour for a 160px leftward drag, not a defect. The scenario now
   measures the effective `dir` and expresses the same Help requirement in logical terms (drag toward the
   chart, then the narrow/widen key); stage70 measured `dragged: 36.74%` → widen key `38.74%` (+2 logical)
   → clamp `25%` → `25.00%` after reload → `50%` after reset. Scenario 10 keeps a dedicated RTL check.
4. *Harness defect (exit code).* The spec never released its browser: `chrome.stop()` and the two CDP
   sockets were left open on the success path, so `main()` resolved but the Node event loop stayed alive
   until the runner's `timeout 540` killed it — exit 124 for a run whose report says 11 passed / 0 failed.
   The failure path hid this because it ends in `process.exit(1)`. Fixed in
   `apps/web/e2e/workspace-responsive-v26.mjs` by closing `page.cdp`, `chrome.cdp` and awaiting
   `chrome.stop()` in the `finally`, mirroring `documents-binary-v26.mjs:562-564`; a 16-spec scan found no
   other spec with the same symptom (the others, e.g. progress-history-v26, already return exit 0).

**AFTER.** stage70 exit 0 — 11/11 scenarios, no console error, no exception, no API 5xx, read model
unchanged. Evidence: `logs/stage70-workspace-responsive-v26.log`,
`docs/workspace/evidence/workspace-responsive-v26-audit-2026-12-02-qoder-stage70/`,
`logs/spec-reruns.tsv` rows `stage69` (11/11, exit 124 — the harness symptom) and `stage70` (11/11, exit 0).
Row status **PARTIAL**: responsive layout at five viewports, menu containment, application keys, splitter
drag/clamp/persist/reset in both directions, RTL geometry and data invariance are VERIFIED at runtime; the
literal full-screen transition is BLOCKED by headless Chrome and can only be accepted in the official
Preview with a real browser.

## 9. Confirmation pass at the committed head (`headcheck`)

The eight runs above were made while the fixes were still uncommitted, and two of them (`2b7a375`,
`1cc7b4d`) post-date the last stage run. Each spec was therefore executed once more by
`run-one-spec.sh … headcheck` against a fresh `--reset` SQLite runtime at `git HEAD`
`1cc7b4d724165bf443b9c51ed754da1974351c05`, the commit that contains every code change this document
credits (`5e13aaa`, `4a897d5`, `d710370`, `2b7a375`, `1cc7b4d`), so each verdict is attached to a
commit that exists on the branch rather than to a worktree state.

| spec | exit | recorded result (from the run's own log) | log |
| --- | --- | --- | --- |
| layout-selector-v26 | 0 | Scenarios: 15 passed, 0 failed | `logs/headcheck-layout-selector-v26.log` |
| activity-trace-logic-v26 | 0 | 9/9 scenarios passed | `logs/headcheck-activity-trace-logic-v26.log` |
| activity-network-v26 | 0 | 9/9 scenarios passed | `logs/headcheck-activity-network-v26.log` |
| workspace-window-tabs-v26 | 0 | 11 scenario PASS lines, 0 FAIL lines | `logs/headcheck-workspace-window-tabs-v26.log` |
| progress-history-v26 | 0 | Progress history E2E: 8/8 scenarios passed | `logs/headcheck-progress-history-v26.log` |
| documents-binary-v26 | 0 | Scenarios: 8 passed, 0 failed | `logs/headcheck-documents-binary-v26.log` |
| activity-export-assign-v26 | 0 | 4 scenario PASS lines, 0 FAIL lines | `logs/headcheck-activity-export-assign-v26.log` |
| workspace-responsive-v26 | 0 | Scenarios: 11 passed, 0 failed | `logs/headcheck-workspace-responsive-v26.log` |

`documents-binary-v26` passing a third independent time matters: its root cause was an intermittent
read-before-write race, so a single green run would not have separated a fix from luck. The screenshots
of this pass are in each spec's `docs/workspace/evidence/<spec>-audit-2026-12-02-qoder-headcheck/`
folder, which is what the `CUBI_EVIDENCE_DATE` export in `run-one-spec.sh` is for.

**Trail repair.** The `summary` column of `logs/spec-reruns.tsv` was empty for every row: the runner
extracted it with `^(PASS|FAIL|…)`, but the specs indent and colour that line, so the pattern never
matched and the committed trail recorded an exit code without the verdict it came from. The runner
pattern is fixed here and `backfill-rerun-summaries.mjs` restores the column for the existing rows by
re-reading the committed logs with the same rule (empty fields only, never an inferred verdict). Two
specs print per-scenario lines and no aggregate, so their rows state that explicitly rather than
inventing a "Scenarios:" line they never wrote.

## What this closes and what it does not

Six of the seven stage-1 needs-review rows, plus the reopened export row, are now VERIFIED with a
recorded exit-0 run each (`d710370` for the diagnosis, `1cc7b4d` for the confirmation in §9);
`workspace-responsive-v26` is PARTIAL with one browser-blocked capability. Two of the eight root causes were product defects and are fixed in product code
(`5e13aaa` tab-order persistence, the `min-height` layout rule in `apps/web/styles.css` +
`apps/web/public/styles.css`); the rest were test defects fixed in the specs and the harness without
weakening any assertion that measured product behaviour. None of this changes the official-Preview status:
live acceptance against `https://cubi-web-preview-git-main-foroughichamshir-7811.vercel.app/app?project=cubi-hq&view=live`
remains BLOCKED until the deployed Preview SHA equals the audited head, so every verdict above is
`LOCAL_RUNTIME`.
