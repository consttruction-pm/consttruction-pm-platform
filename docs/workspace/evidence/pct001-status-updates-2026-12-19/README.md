# PCT-001 — Tools ▸ Approvals ▸ Status Updates (Help v26 Ch. 11 + Ch. 14)

Branch `pct/pct-001-status-updates`, PR [#2574](https://github.com/consttruction-pm/consttruction-pm-platform/pull/2574).
Witnessed head: `bed8352026a2344ef54009eae927bbcda5d38a77` (the committed report's `gitHead`,
`testedCodeSha` and the CI judge's `--expect` are all that commit). The product code was
witnessed on `ba4eb3e7f` in runs 2 and 3; `bed835202` is that same tree plus the report-schema
line the shared CI gate needs (see "CI witness gate" below), and run 4 on it is the artifact
recorded here. Register rows were added in `cd434b763` and cite the certified head.

## What the unit ships

| Layer | File | Notes |
| --- | --- | --- |
| Contract + service | `src/construction_pm/status_update.py` | `p6-status-update.v1` at line 104, `SUPERUSER_PROFILES` at 146, `hold_reason` answered on the card at 418, `project_counts` at 503, `group_updates` at 554, `override` at 1189, `send_email` at 1242 (answers `delivered: false` at 1269) |
| Durability | `src/construction_pm/status_update_persistence.py` | record / review / discussion registers, SQLite and Postgres; every value travels as a bound parameter and every identifier comes from a module constant |
| HTTP | `src/construction_pm/http/status_update_routes.py` | fifteen routes under `/api/projects/<id>/p6/status-update` — 7 reads (window, catalogue, cards, projects, `<id>`, `<id>/reviewers`, `<id>/discussion`) and 8 writes (submit, approve, reject, hold, remove-hold, override, `<id>/discussion`, `<id>/email`) |
| Gate | `src/construction_pm/privilege_gates.py`, `status_update.py:161` | every write needs `project.add_edit_activities_except_relationships`; Ch. 11's Note (checked out, opened exclusively, offline) refuses the whole family with its own code |
| Migration | `src/construction_pm/deployment/migrations.py:2130` | step 66 `status-update-register`; steps stay one-per-number 1…66 after the merge. The only existing test the unit touches is `tests/test_top_down_estimation_persistence.py::test_step_65_holds_its_slot_behind_the_status_update_head`, whose tail claim moved from 65 to 66 and gained `PRODUCTION_STEPS[64]` — nothing was removed from it |
| Client | `apps/web/src/workspace-status-update.ts`, `status-update-api.ts` | mounted at `apps/web/src/main.ts:4152`, entrance at `apps/web/src/workspace-desktop-shell.ts:1785`; answers in the language the shell is in; `data-su-loading` marks the first read |

## Gates

| gate | result |
| --- | --- |
| `tsc --noEmit` (apps/web) | clean |
| status-update client tests | 59/59 — 33 `workspace-status-update.test.ts` + 26 `status-update-api.test.ts` |
| status-update server tests | 123/123 — 25 `test_status_update.py`, 49 `test_status_update_routes.py`, 25 `test_status_update_persistence.py`, 24 `test_status_update_production_composition.py` |
| production wiring | 17/17 `tests/architecture/test_production_runtime_route_wiring.py` |
| targeted suites re-run on the records head | `py -3 -m pytest -q` over the four status-update server files + the wiring file: 140 passed in 20.53s on `c95f84cc8`; `tsx --test` over the two client files: 59/59 on the same head |
| migration / schema-catalog tests | 28 passed (`test_migrations_schema_catalog.py`, `test_schema_catalog_routes.py`) over the merged step list |
| `npm run build` | clean; `dist/web/src/main.bundle.js` carries `data-su-loading` |
| Vercel preview | deployed at `b44abfb2e` ("Deployment has completed"); at `c95f84cc8` the check reads `Deployment rate limited — retry in 24 hours` — the account's build quota, not a build failure, and `main` carries no branch protection |
| browser witness | 17/17 legs on `bed835202`, `exceptions=0 consoleErrors=0 apiFailures=0`, `witness_exit=0`; the shared gate reads the artifact GREEN (`witness/ci-judge-local.log`) |
| CI browser witness (Actions) | run 50463230529, job conclusion `success`, `harness_exit=0 witness_exit=0`, judge `WITNESS_ACCEPTABLE` on `bed835202` (`witness/ci-run-50463230529.log`) |
| `build-help-coverage-matrix.mjs --check` | green — 974 Help topics, AUDITED_ROW 219, AREA_REVIEWED 691, OUT_OF_SCOPE 64 |
| `build-toolbar-parity.mjs --check` | green — 139 Help rows, 139 verdicts |
| `scan-shortcut-catalogue.mjs --check` | green — 27 shortcut rows match `DESKTOP_SHORTCUTS` |
| full `py -3 -m pytest -q` | CI on the final head `42bae8a9c`: **10582 passed, 25 skipped, 17 subtests** on each of `test (3.11)` (785.51s), `test (3.12)` (865.94s) and `test (3.13)` (515.01s) — the same counts CI produced on `c95f84cc8` (761.68s / 676.67s / 520.52s). The local merged-tree run closed at **10125 passed, 422 skipped** in 6005.43s, `pytest_exit=0`: 397 more rows skip there than in CI, which is where nearly all of the 457-test pass delta comes from (this box does not run the services the live legs need), and its checkout moved across records-only commits while it ran — started on `ba4eb3e7f`, closed on `75092c80a`. It is recorded as corroboration; the certified number is CI's, on two heads |
| PR CI roll-up on `42bae8a9c` | `web` pass (4m14s), `postgres` pass (1m12s), four typechecks pass, `test (3.11/3.12/3.13)` pass; Vercel still rate-limited. On `c95f84cc8` the same roll-up was green, plus the dispatched `line5-browser-witness` |
| full `npm test` (apps/web) | 2718 tests, 0 failures, `npm_test_exit=0` — the script's six blocks report 2654 (`tsx --test src/*.test.ts`), 16 (`preview-server.test.mjs`), 13 (`e2e/harness-selectors.test.mjs`), 18 (`e2e/witness-control.test.mjs`), 3 (`e2e/ram-instrument.test.mjs`), 14 (`e2e/nav-flyout.test.mjs`); the run started on `ba4eb3e7f` and closed on `cd434b763`, so the commits it spans are register rows and evidence only |

Logs for the runs that are recorded here live in `gates/`; the witness transcript, the report and
the digest list live in `witness/`, together with `witness/ci-judge-local.log` — the shared
verdict gate run locally against the committed artifact.

## Witness

`apps/web/e2e/status-updates-v26.mjs` drives real Chrome against a disposable full-stack
preview it starts itself (report `baseUrl`, SQLite file outside the repository), over the real
routes — nothing is mocked and no fixture is injected.

| leg | what it measures |
| --- | --- |
| S0 | Ch. 11 step 1 — the entrance opens the window Ch. 14 prints, and the window carries the route's own vocabulary |
| S1 | the submission surface records a card and applies nothing to the activity |
| S2 | Ch. 14's Project List prints the route's pending/held/rejected counts |
| S3 | Group By (Project, Resource, Review) re-reads and groups by the server's own keys |
| S4 | Search narrows the cards to what the route answers for the same term |
| S5 | the three views show their own state only, and an empty view says so |
| S6 | Ch. 14's button rules (Hold is Pending-only, Remove Hold is Held-only) read off the painted buttons, and the card moves Pending → Held → Pending |
| S7 | the Out-of-Date mark when the activity moved after the card was written |
| S8 | the override procedure — retype the New column, Override, approve later |
| S9 | Approve writes the (overridden) value onto the activity and the card leaves all three filters |
| S10 | the reviewer rule stays behind the route: an unassigned card refuses with the engine's code and writes nothing |
| S11 | Reject stamps a reason against the field it belongs to and writes nothing to the activity |
| S12 | Discussions: all/sent/received, newest/oldest, Post, and the router's empty-note refusal |
| S13 | Reviewers and More… cards, and Send Email which claims no delivery |
| S14 | the same window in Persian, right-to-left |
| S15 | a read-only session reads the window and the route refuses its writes |
| S16 | the two error envelopes the window parses are the router's own answers |

`witness/witness-report.json` carries the per-leg observations; `witness/png-md5.txt` is the
digest list for the 28 captures. Both come from run 4 on `bed835202`, the head the four register
rows cite; run 3 on `ba4eb3e7f` measured the same product tree with the same counters.

## Instrument drift found while merging main

The first witness run on the merged head (`59f1450a8`) went red at S12 with
`exceptions=0 consoleErrors=0 apiFailures=0`:
`ASSERTION_FAILED: Ch. 14's Post button is not live for a reviewer: {"disabled":true,"label":"Post"}`
(`witness/S12-merged-run1-red.log`). That was the harness, not the product — the leg asserted
the reviewer rule from the snapshot taken while the discussion read was still in flight, and
while a request is in flight the window's single-write guard disables every button in the
panel, so the assertion measured the busy flag. `ba4eb3e7f` reads the settled window instead;
the rule itself was already pinned client-side (`apps/web/src/workspace-status-update.test.ts:2277`
for the enabled paint, `:2435` for the in-flight disabled paint). Run 2 (same code, uncommitted
driver) and run 3 (`ba4eb3e7f`, committed) both finished 17/17.

## The CI witness gate refused a green run

CI attempt 50461446516 was green in the browser — 17 scenarios, `exceptions=0
consoleErrors=0 apiFailures=0`, `gitHead == testedCodeSha == cd434b763` — and the shared verdict
gate still failed the job:

```
FILE status-updates-v26/witness-report.json verdict=RED status=undefined scenarios=17 pass=17
  fail=0 gitHead=cd434b763 testedCodeSha=cd434b763 problems=[status_absent]
VERDICT refused red=1 of 1 reports (fixtures_skipped=0)
```

`docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs:82` decides a witness from the
report's top-level `status` and from recounting the scenario rows; this harness spelled the
verdict `result` (`tools005-summary-periods-v26.mjs` does the same, and no artifact in
`docs/workspace/evidence` carries a top-level `status` — the field the gate reads is not a
convention the older harnesses ever followed). The gate is the arbiter for CI, so the harness
moved to it rather than the gate moving to the harnesses: `bed835202` writes `status` alongside
`result` and the `passed`/`failed` counters the gate recomputes. Run 4 on that head finished
17/17, and the same judge against the committed artifact reads
`verdict=GREEN … VERDICT ok artifacts=1 red=0` (`witness/ci-judge-local.log`).

The same harness then ran on Actions, where nothing about the browser or the preview is mocked:
CI run [50463230529](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/50463230529),
job `witness (status-updates-v26.mjs)`, `CUBI_TESTED_CODE_SHA=bed835202…`, Chromium at
`/usr/bin/chromium`, a disposable SQLite preview under `/tmp` —

```
result=pass status=pass passed=17 failed=0 database=/tmp/cubi-preview-e2e-Mwq2gm/preview-e2e.sqlite3 production=false
scenarios=17 pass=17 exceptions=0 consoleErrors=0 apiFailures=0
FILE status-updates-v26/witness-report.json verdict=GREEN … gitHead=bed835202 testedCodeSha=bed835202
VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=bed835202
WITNESS_ACCEPTABLE
```

`witness/ci-run-50463230529.log` carries the legs and those lines; the full 2727-line job log
stays off the repository.

## Coverage register rows

Added to `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv` (lines 63-66) and
regenerated into `help-coverage-matrix.tsv` and `CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md`:

| Help topic | printed page | verdict |
| --- | --- | --- |
| Status Updates overview | 429 | PARTIAL |
| Approving or rejecting status updates | 430 | PARTIAL |
| Overriding status updates | 430 | PARTIAL |
| Putting status updates on hold | 431 | MATCH |

Every `path:line`, `file::test_name`, route count, and test count in those four rows was
re-checked against this tree after the merge; two citations had drifted with the merge
(`workspace-desktop-shell.ts` 1789 → 1785, `main.ts` 4194 → 4152) and were corrected. The head
each row cites moved from `ba4eb3e7f` to `bed835202` with the certified artifact, so the rows
name the commit whose witness report is committed here. The audit was re-run on `bed835202`
after that move: the 14 distinct `path:line` claims in these two documents and all 13
`file::test_name` references in the rows resolve to the code they describe.

## Landing

Pre-merge proof, taken before the merge was authorised: with `origin/main` at `92fac6b73` and the
branch at `c95f84cc8`, `git merge-tree --write-tree --name-only origin/main HEAD` exited 0 and
printed `89fc96eeea4c4f622b9ec622b5ea35072a030b39`, which is `HEAD^{tree}` — the branch already
contains main, so the merged tree is the branch's own tree. The proof is re-taken on the final
head (this records commit, which moves the tree) and the OID the squash is checked against, with
the merge SHA, are appended below once the branch has landed.

## Landing proof

The branch closed on `42bae8a9c` (a records-only commit over the certified product tree
`bed835202`), and CI is green on it — see the two rows above. Before the merge, `git fetch` moved
`origin/main` from `92fac6b73` to `febf5d6b1`: two documentation PRs landed on main underneath this
branch (`fa19c2b84`, `docs/deploy` row 73, and `febf5d6b1`, matrix line 117 for TOOLS-006). Neither
touches a file this unit touches, so `89fc96eeea…` and `83407a62e6…` are both predictions against a
main that no longer exists; the prediction that was tested is the current one.

- `git merge-tree --write-tree --name-only origin/main HEAD` on `42bae8a9c` over `febf5d6b1`:
  exit `0`, no conflicted paths, tree `3b52ad59aa77ac314c1f417af18d1e3e1d6620b0`.
- `git diff --stat 42bae8a9c 3b52ad59aa…` is main's own two docs commits and nothing else (11 files,
  1898 insertions) — no product file in the merged tree differs from the tree CI tested.
- `gh pr merge 2574 --squash` landed as `75092c80a88bfe65ca30cd003c52cdae1de0aca6`.
- `git rev-parse origin/main^{tree}` after the merge: `3b52ad59aa77ac314c1f417af18d1e3e1d6620b0` —
  equal to the predicted tree, byte for byte.
- Also run on the records head before merging, because two tests walk `docs/workspace/evidence/`:
  `tests/knowledge/test_corpus_retrieval.py` and `tests/test_help_quote_pairing.py` — 20 passed.

The witness artifact in this bundle still names `bed835202` as `gitHead` and `testedCodeSha`, which
is correct: the browser ran on that product tree, and `42bae8a9c` and `75092c80a` differ from it only
in this file and the register rows.

## What is not claimed

The three PARTIALs are PARTIAL for one printed half each: "send an email to the submitting
user" and "Notify Team Member by Email" are recorded against the card and answer
`delivered: false`; CUBI ships no mail transport, so no leg claims a message arrived.

## Evidence handling

The 28 witness PNGs stay outside the repository (the owner's rule against committing bulky
test output); only their MD5 digests and the report JSON are committed here. The scratch tree
`CUBI_PCT001_OUT` (default `%LOCALAPPDATA%\pct001\witness`) and the gitignored
`apps/web/e2e/artifacts/` hold the images themselves.

## Security hand-off note

The `security-scan` skill was not available in this session, so the pre-push review was done
by hand over `origin/main...HEAD`: no `.env`/secret/credential paths in the diff, all fifteen
routes require a session before any read or write, every write passes the privilege gate and
the Ch. 11 module gate, and the persistence layer binds all values as parameters.
