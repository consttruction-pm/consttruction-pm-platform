# ADM-005 witness-refresh — row 86 books from run 51757465925

Unit branch `line3/adm005-witness-refresh`, built on main `5e3ff6a6d256d7cbba8e9880f8b40752de0a550b`
(the HS-025 squash). This is a witness-freshness booking, not a product change: it discharges the
ADM-005 ledger row's CI-witness residual and registers D-724.

## The witness being booked

- Harness `apps/web/e2e/project-website-v26.mjs`, dispatched on `26cb0e4b449cca89cde1defd3ff8f9a2c8587ad2`
  (line 5's workflow, dispatch only), Actions run **51757465925**, `completed|success`.
- Report: `status=passed`, `passed=6`, `failed=0`, ids 01–06, `gitHead == testedCodeSha == 26cb0e4b4`,
  captured `2026-12-25T08:46:33.102Z`, finished `2026-12-25T08:46:47.968Z`; `exceptions`,
  `consoleErrors` and `apiFailures` all empty.
- Judged locally from the committed copy: `ci-witness-verdict.mjs docs/workspace/evidence/project-website-v26-ci-51757465925
  --expect=26cb0e4b449cca89cde1defd3ff8f9a2c8587ad2` → `VERDICT ok artifacts=1 red=0`, exit 0.
- Artifact tracked as `docs/workspace/evidence/project-website-v26-ci-51757465925/`
  (five frames + `witness.json`).

## What the booking changed

`scenario-register-row-sync.mjs --artifacts=<the row's ci dir> --head=26cb0e4b4… --run=51757465925
--only=project-website-v26 --apply` → `APPLIED 1 rows`; the re-run prints `(no byte change)`. Row 86
keeps its verified shape (`VERIFIED`, `6+0-6`, batch/isolated `6/6`); only the citation moved from
run 51040820389 on `cc22f619d` to run 51757465925 on `26cb0e4b4`, the superseded witness carried into
the note's single `Previously:` level. Register diff: exactly one line.

## Carry proof — inside_witness_read_set = 0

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

So no path inside this harness's witness read set — what the booted preview actually loads, which is
what the zone lists stand in for — moved between the witnessed head and the landing, and the carry is
licensed by measurement, per the read-set rule this line has applied since #2727/#2746.

## Pins and gates

- `register-run-claims.json --fetch`: 129 runs; `51757465925 completed|success` entered;
  `51040820389` retired because no row cites it any more. Bare run: `14 claims, 0 rows refusing`.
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
ADM-005's remaining residual is the privilege-granularity item booked as the matrix row's own
item (3) (`src/construction_pm/administration_application.py:611-625`), which stands as the next
ADM-005 unit decided from Help, not an owner question; the acceptance-matrix row
stays `WIRED_WRITE` untouched.
