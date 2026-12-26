# ADM-005 witness-refresh — row 86 books from run 51871587624, on the head that lands

Unit branch `line3/adm005-witness-refresh`, built on main `5e3ff6a6d256d7cbba8e9880f8b40752de0a550b`
(the HS-025 squash) and merged to `e1c1cac1e499051ba122e458972b64fb0d4558a2` after #2841 and
CB-69/#2843 landed. This is a witness-freshness booking, not a product change: it discharges the
ADM-005 ledger row's CI-witness residual and registers D-724. It took two legs to do that, and main
moved a third time before the branch landed; the reason the second leg was dispatched, and the
measurement that let the third be carried, are the two interesting parts of this record.

## The leg that is booked

- Harness `apps/web/e2e/project-website-v26.mjs`, dispatched on
  `e1c1cac1e499051ba122e458972b64fb0d4558a2` - this branch with `origin/main` (CB-69/#2843) merged in
  (line 5's workflow, dispatch only; the workflow file is untouched by this branch) - Actions run
  **51871587624**, `completed|success`, 2m02s.
- Report: `status=passed`, `passed=6`, `failed=0`, ids 01–06, `gitHead == testedCodeSha == e1c1cac1e`,
  captured `2026-12-26T00:36:09.963Z`, finished `2026-12-26T00:36:25.036Z`; `exceptions`,
  `consoleErrors` and `apiFailures` all empty.
- Judged from the committed copy: `ci-witness-verdict.mjs <the row's ci dir>
  --expect=e1c1cac1e499051ba122e458972b64fb0d4558a2` →
  `verdict=GREEN status=passed scenarios=6 pass=6 fail=0 gitHead=e1c1cac1e testedCodeSha=e1c1cac1e`,
  `VERDICT ok artifacts=1 red=0`, exit 0.
- Artifact tracked as `docs/workspace/evidence/project-website-v26-ci-51871587624/`
  (five frames + `witness.json`).

## The leg that came first

Run **51757465925** on `26cb0e4b449cca89cde1defd3ff8f9a2c8587ad2` (`completed|success`, `status=passed`,
6 scenarios, 6 pass / 0 fail, captured `2026-12-25T08:46:33.102Z`, judged `VERDICT ok artifacts=1 red=0`)
booked this row when `26cb0e4b4` was main's tip. Its pack left the branch when the booking moved, so the
tree carries one pack - the one the row cites - and the superseded witness stays named in the row's note.

## What the booking changed

`scenario-register-row-sync.mjs --artifacts=<the row's ci dir> --head=e1c1cac1e… --run=51871587624
--only=project-website-v26 --apply` → `APPLIED 1 rows`; the re-run prints `(no byte change)`. Row 86
keeps its verified shape (`VERIFIED`, `6+0-6`, batch/isolated `6/6`, `root_cause verified-ci-witness`,
`first_failure` empty); only the citation moved, twice: run 51040820389 on `cc22f619d` → run
51757465925 on `26cb0e4b4` → run 51871587624 on `e1c1cac1e`. The note carries one `Previously:` level
(the `26cb0e4b4` leg) and collapses the rest into `(older notes: the history of this file)`. Register
diff: exactly one line.

## Why the second leg: the read set moved, and the zone list was right

The certificate must survive from `26cb0e4b4` to the landing tree. Measured over
`26cb0e4b4..ffc64cf26` - main's tip at this booking. HS-026/#2840 landed after the witness and
touches only `.github/workflows/line5-browser-witness.yml` and two files under `tests/`; then #2841
(the assistant's project-selection MCP tool) landed `src/construction_pm/mcp_server.py`, which the
blank zone list would count against the carry. It was measured out of it instead of argued:

- `apps/web/src/`: **zero** paths moved.
- `apps/web/e2e/`: only `harness-selectors.test.mjs` and `workspace-visual-acceptance-v26.mjs`
  moved — another row's harness and its selector test, landed by #2835. Neither is imported by this
  harness (its imports are `./preview-e2e.mjs` and `./witness-boot.mjs`).
- `src/construction_pm/`: one path moved, `mcp_server.py` (+188/-26). The harness boots the preview
  with `python -m construction_pm.preview` (`preview-e2e.mjs:4977-4990`); that runtime calls
  `build_project_lifecycle_wsgi_app` (`preview/runtime.py:3151`), and the composition imports the MCP
  transport only inside `if mcp_gateway is not None and identity_service is not None and oauth_service
  is not None:` (`http/production_composition.py:2276-2278`). The three parameters default to `None`
  (`:1763-1768`) and `preview/runtime.py` contains no occurrence of `mcp`, `oauth` or
  `identity_service`, so that import site never runs for a witnessed preview. A boot of the harness's
  own command under `-X importtime` logged **715** module imports — `construction_pm.http.production_composition`
  and `construction_pm.http.project_website_routes` among them — and **zero** mcp-named modules.
- Blob identity across the range: `project-website-v26.mjs` `00724dec3caa146b2fad5d2f55af46cc6cc89fcd`,
  `preview-e2e.mjs` `b4e17e2ee4dfff0037d60e2b2686bc355733c0ed`,
  `witness-boot.mjs` `5de3d3f574ea21ad5d3fe4ebfd0f891c97219273` — identical at both ends.
`git diff --name-only 26cb0e4b4..ffc64cf26 -- apps/web/src src/construction_pm apps/web/e2e`
prints exactly the three files named above and nothing else: two test-side files no leg of this walk
loads, and the one module the probe shows the served preview never imports.

That measurement is why the first repoint (to `ffc64cf26`) was honest: on the Python side the served
preview really does not load the one changed module. It does not survive CB-69/#2843, and the reason is
on the browser side of the same certificate. `line5-browser-witness.yml` builds the bundle before the
walk runs - the witness job's own step is named "Build the bundle the preview serves", and
`witness-boot.mjs:4` says so in the file the harness imports - and `project-website-v26.mjs:242`
navigates to `/preview/login?next=%2Fapp%3Fview%3Dlive`, i.e. into the app whose sources #2843 changed
(11 paths under `apps/web/src/`, two stylesheets). A zone list that counts `apps/web/src/` was not being
paranoid here; it was correct, so this unit stopped arguing about the read set and re-earned the
certificate on the merged head instead.

Measured against the fresh pack, the decision looks cheap in hindsight: four of the five frames repeat
byte-for-byte from the `26cb0e4b4` leg (`01-publisher-dialog.png` `d18a35cc6`,
`02-site-published.png` `82594e4e9`, `03-site-edited.png` `d04ef3140`, `05-site-deleted.png`
`d700131b3`), and one does not - `04-scheme-lifecycle.png` moved from `b3d35782f` to `cfe63729b`,
279,220 → 279,233 bytes, first differing byte at offset 212,569. Scenario 04 passes on both legs because
it asserts the scheme register (`created: "witness-scheme"`, `remaining: ["default"]`), not pixels, so a
carried certificate would have booked a row whose tracked evidence frame silently no longer matches the
tree that produces it. Across `26cb0e4b4..e1c1cac1e` the walk itself is untouched
(`project-website-v26.mjs` `00724dec3`, `preview-e2e.mjs` `b4e17e2ee`, `witness-boot.mjs` `5de3d3f57` all
blob-identical), so the frame moved because the product did.

## The third movement, carried because it was measured

HS-027 squashed to `d40175af2339243c68d0bbfb4baf246ff0bbc40d` at 2026-12-26T01:00:32Z with all nine
checks green on its head `ecc22b37efd0150d8da6c602ccffaecab072d010`, after `git merge-tree --write-tree
origin/main ecc22b37e` returned `6c2f91a3b8928b4e37be95ac8302bd2beb88fbeb` - the branch head's own tree,
which is what made the squash a content-free re-stamp rather than a new integration. This branch then
merged that landing as `09a45a352`, and the question the second leg made unavoidable is what that merge
moved inside this certificate:

- `git diff --name-only 82dd1d3c0..d40175af2 -- apps/web/src` is empty, and `-- src/construction_pm` is
  empty. The two `apps/web/` paths #2844 touched are `apps/web/e2e/dialog-open-state-v26.mjs` (row 36's
  harness) and `apps/web/e2e/harness-selectors.test.mjs` (its selector test).
- The three modules this walk runs on are blob-identical between the tested head `e1c1cac1e` and the
  merged head `09a45a352`: `project-website-v26.mjs` `00724dec3`, `preview-e2e.mjs` `b4e17e2ee`,
  `witness-boot.mjs` `5de3d3f57`.

So the walk, the bundle it navigates, and the runtime that serves it are byte-for-byte the ones run
51871587624 exercised, and the certificate carries to the landing parent. That is the same test that
refused the carry across CB-69, applied in the other direction because this time the answer is
different: the rule was never "dispatch again whenever main moves", it is "the frames have to come from
the product that lands". Row 86's citation stays `github-actions run 51871587624 (line5-browser-witness)`
with `gitHead == testedCodeSha == e1c1cac1e`, and the register diff for this whole round is the two
generated pins plus these two documents.

## Pins and gates

- `register-run-claims.json --fetch`, run again on the merged tree: `51871587624 completed|success
  head_sha=e1c1cac1e` entered, and HS-027's `51866903388 completed|success` with it, because the merge
  brought in a row that cites that leg. Bare run: `14 claims, 0 rows refusing`, and the citation census
  reads `register 140 rows, 133 citations, 129 distinct runs, 40 rows cite no run, 0 cited runs absent
  from the map`.
- `register-evidence-kinds.json`: rows 140, `{resolvable: 20, phrase-only: 22, ci: 98}`,
  `0 rows would change`, `GREEN: every named citation resolves`. The `register` field is rewritten
  relative (`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`): the landed pin carried
  `D:\\Temp\\line3-hs025-wt\\...`, an absolute capture-machine path HS-025 shipped by invoking the
  resolver without `--register`; this unit regenerates it with both paths relative and the two
  pin-reading test files re-pass (13 passed).
- `line5-closure-census.mjs`: GREEN (register=140 rows, line-5 verified=32, partial=1, zero-scenario=0).
  The verified count moved from 31 with #2844, which is this branch's merge parent rather than a change
  made here. `LINE5_CENSUS_CONTROL=1` on the merged tree: `CONTROL PASS: all 8 planted falsifications
  were refused`.
- Decision register: CRLF preserved (0 lone LF), `### D-724` ×1, rules block ×1, the old
  «ماند: شاهد CI، دانه‌درشتی سطح دسترسی» phrase gone; the ledger row names run 51871587624 and keeps the
  51757465925 leg in the row's single `Previously:` level.
- pytest on the merged tree: the booking suite (the six `tests/test_*booking*.py` files) is `36 passed`,
  and the two files that read the pins (`tests/test_register_evidence_citations.py`,
  `tests/test_register_run_claim_gate.py`) are `13 passed`. The three-interpreter matrix (3.11/3.12/3.13)
  is CI's own leg, so its verdict is booked on the pull request rather than restated from a local run.
- Falsification control: 14/14 refused, including `verified_scope_not_held` (via
  `tests/test_activity_dialog_booking.py`).

## What this does not claim

The re-walk proves the head still paints the surfaces the row was verified from; it does not reach
the edit-mode right click that ADM-005c's `data-website-field` attribute enables — that stays with
its convention tests (`workspace-website-launch.test.ts:612`, `workspace-activity-details.test.ts`).
It also does not decide *why* the scheme frame differs: the row's assertions are state assertions, so
the unit records the pixel drift as evidence that the fresh leg was needed, not as a finding about
CB-69.
ADM-005's remaining residual is the privilege-granularity item booked as the matrix row's own
item (3) (`src/construction_pm/administration_application.py:611-625`), which stands as the next
ADM-005 unit decided from Help, not an owner question; the acceptance-matrix row
stays `WIRED_WRITE` untouched.
