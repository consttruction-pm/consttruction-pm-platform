# ADM-005 witness-refresh — row 86 books from run 51871587624, on the head that lands

Unit branch `line3/adm005-witness-refresh`, built on main `5e3ff6a6d256d7cbba8e9880f8b40752de0a550b`
(the HS-025 squash) and merged to `e1c1cac1e499051ba122e458972b64fb0d4558a2` after #2841 and
CB-69/#2843 landed. This is a witness-freshness booking, not a product change: it discharges the
ADM-005 ledger row's CI-witness residual and registers D-724. It took two legs to do that, and the
reason for the second one is the interesting part of this record.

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

## Pins and gates

- `register-run-claims.json --fetch`: `51871587624 completed|success head_sha=e1c1cac1e` entered; the
  map keeps every run the register still cites. Bare run: `14 claims, 0 rows refusing`, plus the
  citation census (`0 cited runs absent from the map`).
- `register-evidence-kinds.json`: rows 140, `{resolvable: 20, phrase-only: 22, ci: 98}`,
  `0 rows would change`, `GREEN: every named citation resolves`. The `register` field is rewritten
  relative (`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`): the landed pin carried
  `D:\\Temp\\line3-hs025-wt\\...`, an absolute capture-machine path HS-025 shipped by invoking the
  resolver without `--register`; this unit regenerates it with both paths relative and the two
  pin-reading test files re-pass (13 passed).
- `line5-closure-census.mjs`: GREEN (register=140 rows, line-5 verified=31, partial=1, zero-scenario=0).
- Decision register: CRLF preserved (0 lone LF), `### D-724` ×1, rules block ×1, the old
  «ماند: شاهد CI، دانه‌درشتی سطح دسترسی» phrase gone; ledger row now names run 51757465925.
- pytest (booking suite, 9 files) green on all three interpreters: 78 passed — 3.13 in 386.44s,
  3.11 in 237.69s, 3.12 in 265.76s.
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
