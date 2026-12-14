# THR-002 — disable and re-enable a threshold: clause-by-clause audit and build notes

Branch `feat/line3-thr002-threshold-toggle`, code head `bd9610374` (parents `c6b0022b3`,
`c2b895101`; base `d691164c7`, ISSUE-002's squash-merge on main). Matrix row 120 of
`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`, 2026-12-14. Work
line 3. Owner of the remaining decisions: the platform owner.

## 1. The Help pages that decide this row

Corpus: `docs/reference/help/engineering-v26/pages.txt` (Oracle Primavera P6 Professional
Reference Manual G57535-02, v26), blob `45e98cc3780cbdbad0fecc60bac248b62b20b128` at
`eddb86fd1`. Every sentence quoted below is grepped line-for-line in
`thr002-help-citations-grep.txt` (which also records that a first pass looked in
`user-guide-v26` by mistake and is superseded by the engineering volume).

Ch. *Adding and Assigning Thresholds* > *Disable or enable a threshold*, printed page 47 of 61
(PDF page 309), pages.txt:16907-16910:

> Disable or enable a threshold
>
> 1. Choose Project, Thresholds.
> 2. Select the threshold, then double-click in the Status column and select Disabled or
>    Enabled.

The Note beside it, pages.txt:16913-16915, and the Note under *Delete a threshold*,
pages.txt:16900-16903, carry the state rules this row audits:

> A disabled threshold does not generate new issues, but historical issue data are
> maintained. If you delete a threshold, historical issue data are also deleted.

> If you delete a threshold, historical issue data are also deleted. If you disable a
> threshold, new issues are not generated for it, but historical issue data are
> maintained.

And the Note under *Monitor thresholds*, pages.txt:16889-16890:

> If you monitor a threshold whose status is Disabled, no issues are generated.

Three clauses fall out of those lines: the Status-cell double-click gesture with its two words
(16907-16910), "no issues are generated" while disabled with history maintained (16889-16890,
16900-16903), and "If you delete a threshold, historical issue data are also deleted"
(16900-16903, restated at 16915).

## 2. Clause by clause: what Help says, what the code now does

| # | Help clause | Where it is implemented | How it was proven |
|---|---|---|---|
| 1 | Double-click in the Status column opens a Disabled/Enabled choice | `apps/web/src/workspace-thresholds.ts`: the `dblclick` handler on `[data-threshold-status-cell]` opens an in-place `<select data-threshold-status-editor>` whose two options are exactly `Disabled` / `Enabled` (Help's words; the wire keeps `active`/`inactive` — decision D1), blur or Escape restores the label | page witness scenario 11 (a real CDP double-click on the cell) and scenario 12/14's keyboard choice; `workspace-thresholds.test.ts` "status editor speaks Help's Disabled/Enabled and keeps the wire vocabulary"; the gesture probe in §6 |
| 2 | The choice persists | `change` on the editor → `runStatusChange` → `saveThreshold` PATCH at the record's current revision | served steps `status-editor-disable-patches-inactive` (`stored_status inactive`, `revision 2`) and `status-editor-enable-patches-active` (`stored_status active`, `revision 3`) — the served leg creates at revision 1 and has no edit step — and page witness scenarios 12-13 (`wireRevision` 3, the Disabled value survives a full page reload) with the re-enable at `wireRevision` 4 (the page witness edits in scenario 08, so its disable lands on 3) |
| 3 | A disabled threshold generates no issues | `threshold_application.monitor` refuses the run (`400 THRESHOLD_INACTIVE`) before anything is stored (decision D2: refused and visible, not silently skipped) | served steps `disabled-monitor-generates-nothing` (the 400) and `no-run-recorded-while-disabled` (the run list keeps exactly the two runs from before); page witness scenario 12 |
| 4 | …but historical issue data are maintained | the runs and the generated issue stay in their registers while the threshold is disabled | served step `historical-issues-stay-listed-while-disabled` (register `["SEED-…", "THR-…-R1"]` unchanged), page witness scenarios 12-13 (runs and history panels keep their rows) |
| 5 | Re-enabling resumes generation without losing the definition | the same PATCH back to `active`; the definition fields and revision chain are untouched | served step `monitoring-resumes-after-re-enable` (`level: "issue"`, `run_sequence 3`, `generated_issue_id: null` — the level resumed, no duplicate issue), page witness scenario 14 |
| 6 | Deleting a threshold deletes its historical issue data | `ThresholdApplicationService.delete_threshold` (`src/construction_pm/threshold_application.py:203-228`) reads the runs first and deletes each run's generated issue in the same transaction through the new `ThresholdIssueDeleter` protocol; `threshold_persistence.py:508-520` removes the run rows with the threshold row; both runtimes wire the deleter (`preview/runtime.py:2424-2443`, `deployment/production_runtime.py:1872-1890`) inside the delete's own `PROJECT_WRITE` check | served steps `delete-removes-the-threshold`, `delete-removes-the-generated-issue-from-the-register`, `run-history-left-with-the-threshold` (the runs read `404 THRESHOLD_NOT_FOUND`); page witness scenario 17 |

## 3. What this branch changed

Three commits over `d691164c7`, 11 files, +873/−32 (`git diff --stat d691164c7..bd9610374`):

- `c2b895101` — the row itself. The Status cell becomes Help's double-click editor
  (`workspace-thresholds.ts`, +112/−4) with the Disabled/Enabled vocabulary; the threshold delete
  cascades to the generated issues (`threshold_application.py` +37, `threshold_persistence.py`
  +10, both runtimes wired, `preview/runtime.py` +20 and `production_runtime.py` +17); the
  backend tests (`test_threshold_application.py` +40, `test_threshold_api.py` +7,
  `test_threshold_http_routes.py` +5) and the client tests (`workspace-thresholds.test.ts` +40)
  cover the cascade and the vocabulary; the pre-existing v26 page witness
  `apps/web/e2e/thresholds-v26.mjs` is extended in place with the row-120 gesture block
  (+260/−28), and the served HTTP witness `thr-002-served-witness.py` (+312) drives the whole
  clause set over real HTTP.
- `c6b0022b3` — the gesture fix the page witness found: `selectThreshold` no longer re-renders
  when the click changes nothing (see §6, run 4).
- `bd9610374` — the second gesture fix the page witness found: the editor select now carries
  `name="threshold-status-editor"`, without which the change handler's switch never matched it
  and "select Disabled or Enabled" was a dead choice (see §6, run 5).

## 4. Gates and witnesses, each from its own transcript

Every number below is quoted from a file in this directory, none carried over from an earlier
commit. All of them ran on code head `bd9610374`, which the page witness stamps itself:
`testedCodeSha=bd9610374 gitHead=bd96103741931165e697c0d398ed0c448af2b2c0`.

**Build** — `thr002-bd9610374-witness-build.txt`: `tsc -p tsconfig.build.json` plus the esbuild
bundle of the five entries, `Done in 4430ms`. Both witness legs run against this `apps/web/dist`,
built before either leg boots (the run-1 ordering fault of §6).

**Served HTTP witness** — `thr002-bd9610374-served-witness.txt` and `thr-002-served.json`
(`witness: thr-002-served`, `port 4192`, `tested_code_sha: bd9610374`,
`ran_at: 2026-12-14T03:50:11Z`): `THR002_SERVED_SUMMARY checks=17 passed=17 failed=0`.
The clause set over real HTTP: create `revision 1`; disable → `stored_status inactive`,
`revision 2`; the disabled monitor answered `400 THRESHOLD_INACTIVE` and the run list stayed at
the two pre-existing runs (`runs ["issue", "issue"]`); the issue register kept
`["SEED-035010", "THR-THR-W26-035010-R1"]` while disabled; enable → `stored_status active`,
`revision 3`; the resumed monitor `level "issue"`, `run_sequence 3`, `generated_issue_id: null`
(the level resumed and no duplicate issue); delete → the run history reads
`404 THRESHOLD_NOT_FOUND` and the register ends `[]` after the seed clean-up.

**Page witness** — `thr002-bd9610374-browser-witness.txt` and `thresholds-v26.json`
(`contract: cubi-thresholds-v26.v1`, `capturedAt: 2026-12-14T03:50:57Z`, threshold
`E2E-TH-MXMQJ9UM` on `preview-rps-01`):
`THR002_PAGE_SUMMARY checks=17 passed=17 failed=0`, `exceptions=0 consoleErrors=0 apiFailures=0`.
All 17 scenarios in one Chromium walk of the built bundle: the register starts empty; the create
lands `wireRevision 1`; the scenario-08 edit 2; the real Status-cell double-click opens the
editor with exactly the two options `Disabled`/`Enabled` and `Enabled` selected; the Disabled
choice stores `wireStatus inactive` at `wireRevision 3` and survives a full reload; the
re-enable stores `wireStatus active` at `wireRevision 4` and the fifth monitoring run comes back
`Normal`; the Viewer role sees no write controls and reads `403 THRESHOLD_PERMISSION_DENIED` on
the API; the 1280×720 Persian render is RTL with `statusLabel` "فعال", one row and 5 runs and no
overflow; the delete removes the threshold and its generated issue and the next read is 404.
The 17 PNG captures `01-empty-register.png` … `17-deleted-threshold.png` are the screenshots of
that one run.

**Client typecheck** — `thr002-bd9610374-typecheck.txt`
(`HEAD=bd9610374 GATE=typecheck STARTED=2026-12-14T03:55:27Z`): `tsc --noEmit`, `EXIT=0`, 84 s.

**Client tests** — `thr002-bd9610374-npmtest.txt`
(`HEAD=bd9610374 GATE=npmtest STARTED=2026-12-14T03:56:52Z`): `EXIT=0`, 340 s. Block 1
(`tsx --test src/*.test.ts`): `tests 2174`, `suites 11`, `pass 2174`, `fail 0`,
`duration_ms 246272.8395`. Block 2 (`node --test preview-server.test.mjs`): `tests 16`,
`pass 16`, `fail 0`, `duration_ms 1206.1241`. Two blocks, never summed into one figure.

**Python threshold suites** — `thr002-bd9610374-pytest-thresholds.txt`
(`HEAD=bd9610374 GATE=pytest-thresholds STARTED=2026-12-14T04:02:33Z`): the three files
`test_threshold_application.py`, `test_threshold_api.py`, `test_threshold_http_routes.py`
together — `12 passed in 13.16s`, `EXIT=0`, 19 s wall.

**compile() sweep** — `thr002-bd9610374-compile-sweep.txt`
(`HEAD=bd9610374 GATE=compile-sweep`, `EXIT=0`, 3 s): every Python file the branch touches,
`COMPILE_SCANNED=8 COMPILE_FAILED=0` (`compile()`, not `ast.parse` — §6's gate conventions; the
eighth file is this directory's `thr-002-served-witness.py`).

**CI on the PR head** — 9 of 9 real checks green on `84a13d420` (the two docs commits over the
witnessed code head; `git diff bd9610374..84a13d420 -- apps/ src/ tests/` is empty): `postgres`
1m38s, `test (3.11)` 7m37s, `test (3.12)` 7m41s, `test (3.13)` 7m32s, `web` 3m14s,
`typecheck (apps/web)` 1m22s, `typecheck (apps/desktop)` 39s, `typecheck (apps/mobile)` 37s,
`typecheck (apps/client-sync)` 37s. The one red check is `Vercel – cubi-web-preview`, whose
failing statement is `Deployment rate limited — retry in 24 hours.` — measured as a stale
ledger entry over a Ready build of this branch: `vercel ls` shows
`cubi-web-preview-qlm37vzay…` `● Ready` `Preview` (58 s, created 2026-12-14T04:09:49Z, alias
`cubi-web-preview-git-feat-line3-th-…`), and the deployment it serves was probed directly —
`GET …/dist/web/src/main.bundle.js` answers 200 with 5,312,361 bytes containing
`data-threshold-status-editor name="threshold-status-editor"`, the marker only `bd9610374`
introduces. The rate-limited status (posted 04:10:32Z by a duplicate PR-open deployment)
therefore contradicts the served artifact, which outranks it.

## 5. Open decisions for the owner (costed; nothing below was changed silently)

**D1 — Help's words at the window, the wire's codes on the line.** The editor offers exactly
`Disabled` / `Enabled` (corpus 16909-16910) while the stored contract stays `active` /
`inactive`, translated at the window through `thresholdStatusLabel`. Cost of changing the wire: a
contract version bump across the threshold API, the store, both runtimes and every witness. This
branch ships the translation; the wire codes are not touched.

**D2 — a monitoring run on a disabled threshold is refused, not silently skipped.** Help says
"If you monitor a threshold whose status is Disabled, no issues are generated" (corpus 16890),
which can be read as (a) the run happens and generates nothing, or (b) the run is refused. The
engine answers `400 THRESHOLD_INACTIVE` and stores no run row (option b), which is what the
served witness records (`disabled-monitor-generates-nothing`, `no-run-recorded-while-disabled`).
Both readings satisfy the clause; (b) keeps the run history free of rows that observed nothing.
If the owner prefers (a) — store a run with `level: "normal"` and `generated_issue_id: null` —
the change is one branch in `threshold_application.monitor` plus its tests and both witnesses.
Open, owner's call.

**D3 — a double-click that starts on an unselected row.** Help's own sequence is "Select the
threshold, then double-click in the Status column" (corpus 16909), and that gesture works. A
double-click aimed at the Status cell of a row that is *not* selected still re-renders on its
first click (the click selects), so the browser synthesizes no dblclick and the editor does not
open; the user's second double-click, now on the selected row, opens it. Making the direct
double-click work needs either a deferred selection (~the system double-click interval, which
lags every row click) or manual double-click synthesis in the click handler (which loses the
second click exactly when a reload render lands between press and release — the same synthesis
window, observed in the §6 probe). Both options are priced; the documented gesture is what this
branch guarantees.

## 6. Harness faults, probe corrections and the gesture root-cause

Six harness runs reached the transcripts in this directory: runs 1–5 each failed somewhere and
were root-caused as recorded below, and run 6 — on `bd9610374` — is the green run whose numbers
§4 quotes. What each run found, in the order the runs found it, is recorded here because a
reviewer meeting a green run deserves to know what was red before it:

1. **Run 1 — "Web build not found"** (harness order bug): the page witness runs against
   `apps/web/dist` served straight off disk, and the harness used to build after booting. The
   build block moved ahead of both legs.
2. **Run 2 — module-not-found in leg 2 + the P6 issue envelope**: the page leg ran `node
   e2e/…` from the repo root instead of `apps/web`, and the served witness read a flat issue
   record where the P6 issue endpoints return the `p6_issue` DTO envelope
   `{contract_version, kind, scope, issue: {...}}`. The leg now `cd`s into `apps/web`, and the
   probe reads `seed_record = (seed or {}).get("issue") or {}` — a probe-contract correction,
   recorded as such; no product code changed for it.
3. **Run 3 — scenario 04's stale-notice race** (`ASSERTION_FAILED: runs [1 row]`): the raw
   leg-2 database (read with `$LOCALAPPDATA/cubi-gates/thr002-db-inspect.py`) held run 2
   (`warning`, `120`, stored 6.7 s after run 1) while the DOM read raced the in-flight request —
   the wait matched scenario 03's still-visible "Monitoring recorded" notice. The witness now
   waits on the runs TABLE reaching the expected row count plus the absence of every
   "Reading …" loader (`runMonitor`'s `expectedRuns`, `waitSettled`), the shape the store
   guarantees; a notice is set before the reload starts and is not proof of anything. Harness
   fault fixed at the root, product untouched.
4. **Run 4 — scenario 11's double-click never opened the editor** (`WAIT_TIMEOUT`): both CDP
   clicks landed on the Status cell (coordinates fine — `10-persisted-after-reload.png` shows
   the column fully visible at 1440×900), yet an instrumented probe
   (`$LOCALAPPDATA/cubi-gates/thr002-dblclick-probe.mjs`, capture listeners around the same
   gesture) recorded **no `click` (detail 2) and no `dblclick` event at all** — only
   mousedown/mouseup/click (detail 1) and mousedown/mouseup (detail 2). The named mechanism: the
   row click handler called `selectThreshold` unconditionally, so the double-click's FIRST click
   replaced `host.innerHTML` (sync render plus the runs/history loading renders) before the
   second click; the two clicks then had no common target, so the browser synthesized no
   dblclick and the `dblclick` handler never ran. This is a product defect in the row-120
   gesture itself — Help's "Select the threshold, then double-click in the Status column" hits
   exactly the re-render path — so the fix went into product code (`selectThreshold` returns
   early when the row is already selected and the window is in browse mode), not into the probe.
   The same probe re-run on the fixed bundle records the full chain
   (`mousedown/mouseup/click` × 2 then `dblclick`, all `hitsCell: true`) with
   `EDITOR_OPEN = true`; both probe transcripts are summarized in
   `thr002-dblclick-probe-after-fix.txt` and §6 of this file.
5. **Run 5 — scenario 12's editor choice did nothing** (`WAIT_TIMEOUT: Disabled label after the
   editor choice`): the run that proved the gesture fix (scenario 11 passed) then found the
   gesture's second half dead. The same probe, extended to drive the focused select, recorded
   the trusted ArrowUp moving the selection `active → inactive` with `keydown`, `input` and
   `change` all firing — and the editor still open 600 ms later, so the app's own `change`
   handler had processed nothing. The named mechanism: the editor rendered
   `<select data-threshold-status-editor>` with **no `name` attribute** while the change handler
   dispatches on `target.name` under the case `"threshold-status-editor"` — the event fell
   through the switch, no PATCH was sent, and "select Disabled or Enabled" (corpus 16909-16910)
   was a dead choice for real users too. Another product defect in the row-120 gesture itself;
   fixed by naming the select (`bd9610374`), and the same probe on the fixed bundle records the
   case matching (the editor closes through `runStatusChange`, `blur`/`focusout` from the
   replaced node).
6. **Witness-expectation corrections on the way** (probe contract, not product): the page
   witness's first draft expected the wrong revision sequence and definition-history count for
   the disable/re-enable half. The run-3 database settled it — create lands revision 1, the
   scenario-08 edit 2, the disable 3 and the re-enable 4, and the disable appends a third
   definition event to the two the create and edit recorded — and the expectations were
   corrected to that stored sequence (`wireRevision` 3 then 4, `history.length` 3), with the
   database as the arbiter rather than the witness's guess.

The pattern across all five: read the raw artifact first (the served database, the recorded
events), fix the root cause in whichever side owned it, and never tune a wait around a race.

## 7. Reproduction

```bash
# both witnesses, in the order §7 of the suite mandates (build first, served leg, page leg)
bash "$LOCALAPPDATA/cubi-gates/thr-002-witnesses.sh"

# or by hand, one leg at a time
cd apps/web && npm run build
PYTHONPATH="$PWD/src" py -3 -m construction_pm.preview.server --database /tmp/thr002-served.sqlite3 --port 4192
PYTHONPATH="$PWD/src" py -3 docs/workspace/evidence/line3-thr002-threshold-toggle-2026-12-14/thr-002-served-witness.py 4192 docs/workspace/evidence/line3-thr002-threshold-toggle-2026-12-14/thr-002-served.json

cd apps/web && CUBI_PREVIEW_URL=http://127.0.0.1:4193 node e2e/thresholds-v26.mjs
```

`PYTHONPATH` must point at this clone's `src`: the `construction_pm` namespace package is
editable-installed from a sibling clone, and a witness that silently imports that copy measures a
different tree. The witness transcripts record the interpreter origin for exactly this reason.
The page leg needs its own fresh database — it asserts "the register starts empty", and the
served leg's seed issue would fail that for a reason that has nothing to do with the code. Ports
4192/4193 only: 4190/4191 sit on undici's and Chromium's restricted-port lists, where a fetch
dies with `cause: bad port` while curl still connects.

## 8. What this row still cannot claim

- **The deployed-app click-through is open** (§2.1's standing note), so the row is WIRED_WRITE
  and not VERIFIED.
- **A direct double-click on an unselected row does not open the editor** (decision D3). The
  documented gesture — select, then double-click — works and is what the witnesses exercise.
- **D2 stays open**: the engine refuses a disabled monitoring run instead of storing an empty
  run. Both readings satisfy corpus 16890; the owner picks.
- **Where the proofs run.** Both witnesses execute against dedicated preview databases on
  loopback (ports 4192/4193) over this clone's `src`, in Chromium, against the built bundle —
  not against a deployed Vercel artifact, not against Postgres, and not against the owner's live
  4188 preview. (The deployed Vercel preview *was* probed separately in §4 and serves this
  head's tree, but no witness scenario has been re-executed against it, and the deployed-app
  click-through remains the owner's step.) The page witness walks one seeded project
  (`preview-rps-01`) and one threshold at a time; it covers the editor gesture, the disable/enable
  cycle, the run/issue linkage, the filters, the Persian RTL render at 1280×720 and the delete
  cascade, and it does not cover Gantt, print, or export of threshold data.
