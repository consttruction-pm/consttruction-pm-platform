# TRK-003 — Resource Explorer window (Help Ch. 8), wired, witnessed, and mounted in production (2026-12-13)

Roadmap unit after TRK-002 (PR #2350) and PRO-004 (PR #2418). Branch
`enterprise/trk-003-resource-explorer`. Authority: Oracle Primavera P6 Professional Help v26
(G57535-02), `docs/reference/help/engineering-v26/pages.txt`, chapter *8 Tracking Projects*,
section *Project Gantt/Profile and Resource Analysis*:

| Help topic | corpus lines | printed footer | register `printed_page` |
| --- | --- | --- | --- |
| Resource Explorer window | 20896-20898 then 20909-20924 | Page 12 of 31 (footer at 20904) then Page 13 of 31 (footer at 20958) | 383 |
| Specify how resources are listed in the Resource Explorer window | 20927-20931 | Page 13 of 31 | 384 |
| Group and sort resources in the Resource Explorer window | 21124 heading; 21134-21145 steps and Tip | Page 16 of 31 (footer at 21129); steps and Tip under Page 17 of 31 (footer at 21183) | 387 |
| Filter resources in the Resource Explorer window | 21150-21165 | Page 17 of 31 | 388 |

The register column is the corpus index page, not the footer number; both are stated in every
verdict row so the two are never confused. The chapter's pages break inside topics: the *Resource
Explorer window* sentence "You can choose to … arrange the resource information in this window" is
split by the p.12/p.13 boundary, and the *Group and sort* heading sits on p.16 while its four options
and its Tip are printed on p.17. A first draft of these rows attributed the whole window topic to
p.12 and the listing topic to "pp.12-13 of 31"; the corpus's own footer lines say p.13 and p.16-17, so
the rows were corrected from `citation-audit.txt` rather than left matching the register.

## Delivered

1. **Pane contract** — `apps/web/src/resource-explorer.ts` parses and pins
   `resource-explorer.v1` (elements flat with `planned_units`, `actual_units`,
   `remaining_units`, `planned_cost`, `actual_cost`, `remaining_cost`, `currency`, `periods`,
   `in_master`, `group_key`, `tree_level`, `detached`), refuses a payload that contradicts its
   own totals, and drives the tracking layout from a clicked element.
2. **Display Options bar** — Select View (By Resource / By Role), Filter By (All / All Active /
   Current Project's Resources / Customize; All / Current Project's Roles / Customize for roles),
   Group and Sort By (Default (level) / List / Primary Role / Customize) with the Customize group
   field, Sort, Direction, Columns and Refresh — each Help-named control present, in the labels
   Help uses, bilingual (`resource-explorer.ts:545-566,718`).
3. **Condition editor** — Parameter/Is/Value rows over the 14 `FILTER_OPERATORS`
   (`resource-explorer.ts:91-106`), view-scoped field lists (`493-497`), unary operators projected
   as `"value":null` with a blank value refused (`517-519`), and Apply commit-then-collapse with
   the row restored on reopen (`apply-collapses-editor.txt`).
4. **Server read** — `src/construction_pm/resource_explorer.py`: filter universes (670-713),
   grouping with a rollup per bucket (984-997), numeric/text-aware sort (942-956), persisted
   assignment-period buckets (874-891 inside `_aggregate`), the refusal of `group=primary_role` in
   the role view (331-334), and the honest statements `basis`, `divergence`, `security`,
   `warnings` on every read.
5. **Production mount (this unit's real find)** — `src/construction_pm/deployment/production_runtime.py`
   now passes `tracking_resource_repository`, `tracking_resource_assignment_repository`,
   `tracking_resource_period_repository`, `tracking_role_repository`,
   `tracking_role_dictionary_repository` and `tracking_resource_security` to
   `build_project_lifecycle_wsgi_app`, and the resource-security grant is one named object shared
   with `P6ResourceAPI` instead of a second inline call. See *The deployed route was unmounted*.
6. **Evidence register** — four `PARTIAL` rows appended to
   `docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv` (146 → 150 rows) and
   `build-help-coverage-matrix.mjs` re-run: the four topics move `AREA_REVIEWED → AUDITED_ROW`
   (chapter 8: 3 audited → 7; totals AUDITED_ROW 207 → 211, AREA_REVIEWED 703 → 699). The same
   regeneration also corrects one pre-existing stale line, PRO-004's matrix row (its evidence
   head `2e2bd038d` → `b5c1203cf`); that correction was already uncommitted in this worktree
   before this unit's rows were added and is disclosed rather than hidden in the diff.
6. **Citation pass** — `tools-citation-audit.py` searches every clause the four rows quote in the
   committed corpus with line breaks normalised and attributes each hit to the footer that closes its
   page: 23 needles, 0 missing, 0 wrong-page (`citation-audit.txt`, `CITATION-AUDIT-OK`). It is what
   caught this unit's own page errors: the window topic's bullets are printed on p.13, not p.12, and
   the group/sort steps and Tip are on p.17, not p.16; the rows were rewritten from that output.

## The deployed route was unmounted

The full Python suite caught what the browser witness could not. `tests/architecture/test_production_runtime_route_wiring.py::test_every_guarded_router_surface_is_mounted_or_declared`
went red on `bfacab550`:

```
AssertionError: these router surfaces are guarded but never mounted by the production runtime,
so their routes answer ROUTE_NOT_FOUND in the deployed app: resource_explorer_api
(router guard _resource_explorer_api)
```

The router mounts `/tracking/resource-explorer` only when `resource_explorer_api` reaches it
(`project_lifecycle_routes.py:4400`); the composition builds that API itself, but only when a
tracking repository is present (`production_composition.py:970-989`); and `production_runtime.py`
passed none of them — `grep -c tracking src/construction_pm/deployment/production_runtime.py` was
**0**. So the deployed app answered `404 ROUTE_NOT_FOUND` for the whole window while the same
build served the tracking page and the preview-mounted pane read correctly. No Help-documented
404 line had been open since PR #2326/#2327 closed the previous ones; this unit had re-opened one
by shipping a pane whose route existed only in the preview.

Fixed by passing the five repositories the deployment already builds over the deployed
connection, plus the security grant, and classified `_resource_explorer_api` as derived-in-composition
in that test's exemption list — the classification the `_tracking_read_api` entry already uses,
made honest by a new test that pins the repositories themselves.

## Gates on the witnessed head

Client gates are measured on `48a72f773244cde92eb0a265b6cf9c59bb658c2f`, the last head that
touched `apps/web/src`; the commits after it touch `apps/web/e2e`, `docs` and
`src/construction_pm` only, and the served bundle digest proves that. The section *Re-measured on
the tree that merges current main* below carries the same gates on the merged head `d94404b63`, whose
bundle differs because RES-006 landed in `apps/web/src/main.ts`.

| gate | result | artefact |
| --- | --- | --- |
| typecheck | rc=0, 0 lines containing `error TS` | `typecheck-head-48a72f773.log` |
| `npm test` | 2168 / 2168 pass / 0 fail (src runner) + 16 / 16 / 0 (preview-server runner) | `npmtest-head-48a72f773.log` |
| `npm run build` | rc=0, bundle 5,302,548 bytes, sha256 `12ad3d3298f1b26d76ac0ea741a0f8d33bfbdfc9cc2fd175cd9e37b4e050076c` | `build-head-48a72f773.log` |
| explorer unit suites | `resource-explorer.test.ts` 23/23; with `workspace-tracking.test.ts` 38/38 | `client-gates-head-48a72f773.txt` |

The wrapper's first `TYPECHECK` line is **not** the measurement: `npm run typecheck` exited 126
(`/usr/bin/env: 'bash': Permission denied`), so `tsc` never ran and the grep printed a vacuous 0.
The gate was re-run with the shell spawn removed (`node node_modules/typescript/bin/tsc --noEmit`).

Python, on the combined head `36d8f3650013dec9490e34c0dfd1bdcdd24860d4`:

| gate | result |
| --- | --- |
| `tests/architecture/test_production_runtime_route_wiring.py` | 16 passed / 0 failed |
| `tests/test_resource_explorer_production_composition.py` (new) | 7 passed / 0 failed |
| full suite, 22 disjoint chunks over 845 files | 8258 / 394 / 0 (plus 17 subtests) — see *Closing numbers* |

The new composition file runs the *real* `build_project_lifecycle_wsgi_app` over the real SQLite
repositories and pins, among other things, the negative control that reproduces the pre-fix
deployment state:

```
test_without_the_tracking_stores_the_route_is_not_mounted
  -> 404 ROUTE_NOT_FOUND
test_the_explorer_route_is_mounted_by_the_tracking_stores
  -> 200, contract resource-explorer.v1, basis.scope=project,
     divergence [ENTERPRISE_FILTER_SCOPE_PROJECT], elements [R-CREW, R-IDLE]
```

## Browser witness

`apps/web/e2e/resource-explorer-v26.mjs`, nine scenarios S0-S8 against the local full-stack
preview on 127.0.0.1:4299 (own SQLite seed), bundle identity verified from inside the page.
Fifteen runs, the first thirteen of which stopped somewhere, each stop with its cause measured
rather than guessed; the full per-run record is `witness-run-history.txt`. Run 14 reached green on
`bfacab550` and run 15 re-confirmed it on the combined head:

```
run 15 - head 36d8f3650, capturedAt 2026-12-13T17:55:37Z, wrapper rc=0 at 17:57:13
  counts {scenarios: 9, passed: 9, explorerCalls: 29, exceptions: 0, consoleErrors: 0, apiFailures: 0}
  served bundle /dist/main.bundle.js, 200, 5,302,548 bytes, sha256 12ad3d32... (identical to the gate build)
  all 29 explorer calls GET; the only non-2xx answer is the recorded S6 refusal probe
  (400 RESOURCE_EXPLORER_GROUP_NOT_APPLICABLE on view=role&group=primary_role)
```

Two of the fourteen findings were product defects, not test bugs: the filter editor emitted 8
literal `<select` against 7 `</select>`, so every condition row was parsed inside the unclosed
combinator and was unreachable from the page (fixed on `48a72f773`, pinned by a structural client
test that the old source fails); and `renderExplorerPane` chose between the table and the status
block, so in the normal loaded state the pane dropped the route's divergence, security and
warning notices (fixed on `215c67ea9`). The rest were harness premise errors, each replaced by a
measurement (a read-only DOM probe, or a node reproduction of the exact failing URL) — and no
threshold, timeout, setting or product option was changed to make a run pass.

## Re-measured on the tree that merges current main (`d94404b63`)

`origin/main` moved again while this unit's own gates ran: `5a07bec0a` (already merged as
`36d8f3650`) was followed by RES-006 (#2406) and two register docs (#2423, #2424), landing main at
`5db4b2478`. RES-006 edits `apps/web/src/main.ts`, so the bundle the explorer ships is no longer the
one the client figures above measured - the gate numbers had to be re-taken on the combined tree
rather than carried over.

The merge is `d94404b63aec58c6ccb488c0ffb2f87611afdc66`. Four server files overlap
(`production_runtime.py`, `production_composition.py`, `project_lifecycle_routes.py`,
`preview/runtime.py`) and all four auto-merged; one content conflict appeared in
`v26-window-traceability-and-acceptance-matrix.md`, where both lines appended a 2026-12-13 history
row, and it was resolved by keeping **both** rows verbatim (neither line's evidence text rewritten).
Before any gate ran, the merged tree was proven structurally sound rather than assumed: every
`.py` under `src/` passes `compile()` (0 failures), and an AST scan of the four merged files finds
**0** calls carrying a duplicated keyword - the three `resource_repository=` sites the merge brings
together in `http/production_composition.py` (965, 981, 1099) sit in three different constructors.
The route mount `/tracking/resource-explorer` survives at `http/project_lifecycle_routes.py:4444`,
and `deployment/production_runtime.py` still passes the six tracking keywords (2008-2013: five
repositories plus `tracking_resource_security`) alongside RES-006's own
`resource_repository=resource_repository` (1399).

Client gates on `d94404b63` (`$LOCALAPPDATA/cubi-pro004/trk003b-merged-client/status.txt`), each
stage invoked through `node` directly because `npm run <stage>` exits 126 on this host:

| gate | result |
| --- | --- |
| `tsc --noEmit` | rc=0, 0 lines containing `error TS` (19:48:34) |
| `tsc -p tsconfig.test.json` | rc=0, 0 `error TS` (19:49:49) |
| `tsx --test src/*.test.ts` | **2168 tests / 2168 pass / 0 fail / 0 skipped** (19:52:57) |
| `node --test preview-server.test.mjs` | **16 / 16 / 0 / 0** (19:53:04) - reported separately, never summed with the row above |
| `tsc -p tsconfig.build.json` + esbuild 0.28.2 | rc=0 (19:54:33); `main.bundle.js` 5,306,145 bytes, sha256 `2d74a128f0bdbc7fdda9b8ae67e7c63aac2ad43bf841137f9edf2cce825ad4ae` |

The bundle differs from the `48a72f773` build by +3,597 bytes and a new digest, which is the
expected consequence of RES-006 landing in `main.ts`; the number the register quotes is now this
one, not the pre-merge digest.

Browser witness **run 16** (`witness-report-run16.json`, `witness-run16-log.txt`) ran on its own
preview - `apps/web/preview-full.mjs --port 4300 --database $LOCALAPPDATA/cubi-pro004/trk003b-preview.sqlite3` -
with a fresh seed, so it could not accidentally measure the older 4299 listener or the pre-merge
Python code:

```
capturedAt 2026-12-13T19:55:37.977Z, gitHead = testedCodeSha = d94404b63, wrapper rc=0 at 19:57:37
counts {scenarios: 9, passed: 9, explorerCalls: 29, exceptions: 0, consoleErrors: 0, apiFailures: 0}
all 9 scenarios S0-S8 status=pass; served bundle /dist/main.bundle.js 200, 5,306,145 bytes,
sha256 2d74a128f0bdbc7f... (identical to the gate build above, hashed from inside the page)
the only non-2xx answer is the recorded S6 refusal probe
(400 RESOURCE_EXPLORER_GROUP_NOT_APPLICABLE on view=role&group=primary_role)
```

No threshold, timeout or product option was changed to get there: the same nine scenarios that
passed on `36d8f3650` passed on the merged tree, against the merged bundle.

## Limits stated, not hidden by a pass

- **Security narrowing is unproven.** The preview read answers
  `{"mode":"unconfigured","reason":"unconfigured","unrestricted":true,"root_ids":[],"visible_count":null}`,
  so what the witness proves is that the read names its basis and the pane shows it — not that a
  limited grant narrows the rows. That needs a configured deployment.
- **Production parity is blocked on the owner's test account.** The read-only probe
  (`production-readonly-probe.txt`) got `/api/health/live` 200 and `SESSION_REQUIRED` 401 on every
  session-gated route; nothing was written and no production setting was touched.
- **Postgres route parity is pinned by name, not yet driven live.** The architecture test proves
  `production_runtime` builds each tracking keyword from its `Postgres*` class and builds the
  security grant exactly once over the Postgres connection; the explorer's own HTTP round-trip is
  measured over SQLite repositories. A `tests/integration/test_production_resource_explorer_postgres_live.py`
  in the shape of `test_production_baselines_postgres_live.py` is the follow-up.
- **The register row stays `WIRED_WRITE`.** `help-topic-verdicts.tsv` verdicts are `PARTIAL`: the
  enterprise scope, the cross-project accumulation and the code-dictionary grouping are documented
  as gaps, and production is unproven.

## Open owner decisions

- Filter option order: Help lists *All Active Resources* first, the product declares
  `all, all_active, current_project, customize`; no sentence on p.17 states the offered order
  (`filter-option-order-divergence.txt`). No option was reordered and no assertion weakened.
- Whether the resource-code grouping (Help's Tip) should be built as a code dictionary or stays
  represented by `resource_type`.
- Whether the cross-project resource accumulation is in scope for a project-scoped product.

## Closing numbers

Recorded when the measured run finishes; nothing here is a projection.

- Full Python suite on `d94404b63aec58c6ccb488c0ffb2f87611afdc66`, 22 disjoint chunks over 845 test files: **8269 passed / 394 skipped / 0 failed / 0 errors**, plus 17 subtests passed, 2:01:45 of pytest time (wall 20:00:33-22:16:14 UTC). `PYTEST-ALL-DONE 22:16:38`, every chunk `rc=0`. `head_after.txt` reads the docs-only commit `690b0444b` (it landed mid-run); `git diff --name-only d94404b63aec58c6ccb488c0ffb2f87611afdc66 690b0444b -- src tests apps/web/src` is **0 files**, so the measured inputs are the witnessed tree's and the numbers belong to it.
- The run started at `d94404b63`; the docs-only commit `690b0444b` landed mid-run and `git diff --name-only d94404b63 690b0444b -- src tests apps/web/src` is **0 files**, so the measured inputs are unchanged.

- Full Python suite on `36d8f3650013dec9490e34c0dfd1bdcdd24860d4`, 22 disjoint chunks over 845
  test files. The partition is what makes the sum legal: `files.txt` is
  `git ls-files tests | grep -E '\.py$' | grep -E '(^|/)test_' | sort` (845 lines, `sort -u` also
  845), split in order with `split -l 40`, so 21 chunks carry 40 files and the last 5 — and the
  per-chunk `files=` counts in `status.txt` add to 845. Totals are summed from each chunk log's own
  final pytest line by `$LOCALAPPDATA/cubi-pro004/sum-trk003.py`, never from the wrapper's exit
  code: **8258 passed / 394 skipped / 0 failed / 0 errors, plus 17 subtests passed**, 1:39:56 of
  pytest time in wall-clock 17:59:20-19:41:29 UTC. `PYTEST-ALL-DONE 19:41:30`, every chunk `rc=0`,
  and `head_after.txt` still reads `36d8f3650013dec9490e34c0dfd1bdcdd24860d4`, so the number belongs
  to the head the witness ran on. Per-chunk sums are 8258 because no test file was collected twice:
  21 chunks of 40 files plus one of 5 = 845, and the generator re-asserts that identity before it
  prints anything (`closing.json`).
- The citation register was re-checked after this document was drafted: five `file:line` references
  in the four new verdict rows and in the ledger's TRK-003 entry pointed one to three lines off the
  live source (`resource-explorer.ts:110` for `DEFAULT_VISIBLE_COLUMNS`, which is 111; the
  `primary_role` refusal at `resource_explorer.py:335-338`, which is 331-334; the period buckets at
  `866-891`, which are 874-891; the Default hierarchy at `957-1064`, which is 1016-1069; and the
  view refusal cited as `355-360`, which is `EXPLORER_VIEWS` at 69 refused in `validate` at 268).
  All five are corrected in `help-topic-verdicts.tsv` and the matrix regenerated from it, so the
  register now cites the code that is actually there. No claim changed, only its address.
## Fourth main merge (public-site proof parity, `cb03f0cad` -> `5bb574574`)

- `origin/main` moved again after the third merge: 9 files (a new test `tests/p6/test_public_page_proof_parity.py`, `scripts/generate_master_page_matrices.py`, `apps/web/e2e/public-site-responsive.mjs`, six docs/matrix files). `git merge-tree` reported 0 conflicts; the merge lands as `5bb5745742178220fff5efc8655b7b0c3812a9fa`. Compile gate: `py_compile` on both incoming `.py` files, rc=0.
- Full-suite figure composed with a non-overlapping proof: a two-call `git ls-tree` blob comparison proves **845 / 845** of the measured inputs byte-identical between `d94404b63` and `5bb574574`, and the single new test file was measured on the combined head (`PYTHONPATH=src`, `pytest -q`): **12 passed in 2.39s, rc=0**. Combined figure over 846 test files: **8281 passed / 394 skipped / 0 failed / 0 errors**, plus 17 subtests (= 8269 + 12, disjoint inputs, never overlapping).
- Client gates on `5bb574574`: `tsc --noEmit` rc=0 with 0 `error TS`, `tsc -p tsconfig.test.json` rc=0, src runner **2170 / 2170 / 0 fail**, preview-server runner **16 / 16 / 0 fail** (reported separately, never summed), build rc=0 -> `main.bundle.js` 5,334,606 bytes / sha256 `71e92781e0c0e9addf9f00d68816a8058ab40df6459df10458df85e45e04cd76`, **byte-identical to the third-merge build**, so the fourth merge shipped nothing into the bundle.
- Browser witness run 18 on `5bb574574` (own port 4302, fresh SQLite seed): 9 of 9 scenarios, 29 explorer calls, 0 exceptions / 0 console errors / 0 API failures, served bundle identical to the gate build; capturedAt `2026-12-13T23:20:35.472Z`, wrapper rc=0. Report: `witness-report-run18.json`.
- CI on `5bb5745742178220fff5efc8655b7b0c3812a9fa`: 11 / 11 checks success on the code head `5bb574574` (Vercel Preview Comments, Vercel – cubi-web-preview, postgres 1m13s, web 3m53s, test 3.11 18m52s / 3.12 12m48s / 3.13 14m42s, typecheck apps/client-sync 37s / apps/desktop 34s / apps/mobile 36s / apps/web 1m28s); the docs-only head `690b0444b` showed only the 2 Vercel checks because GitHub Actions created no workflow run for that push at all (repo-wide `actions/runs` search in its 20:13 UTC push window: 0 runs) — `ci.yml` and `client-typecheck.yml` carry no `paths`/`paths-ignore`, so this is not path filtering; later docs-only heads (`bea890b3b`, `d56eb2341`) ran all four workflows
## Fifth main merge (SC-22 citation pairing + register witness row, `cb03f0cad` -> `f6f71a908`, merge `c8b910c43`)

- `origin/main` moved again after the fourth merge: 14 files, all docs and evidence (2,313 insertions), the two parallel-line commits `#2426` (SC-22 citation pairing) and `#2430` (register witness row). `git merge-tree` reported 0 conflicts; the merge lands as `c8b910c43ea2301f50add15142fcc6de30950525`. Compile gate: `py_compile` rc=0 on all six incoming `.py` files (evidence probe scripts under `docs/workspace/evidence/sc22-citation-pairing-2026-12-13/`); **0 files changed under `src/`, `tests/` or `apps/`**.
- Full-suite figure carries with a non-overlapping proof: a two-call `git ls-tree` blob comparison proves **846 / 846** of the measured inputs (the 845 files of the 22-chunk run on `d94404b63` plus the one test file measured on the fourth-merge head) byte-identical between `5bb574574` and `c8b910c43`, so the combined figure stands unchanged: **8281 passed / 394 skipped / 0 failed / 0 errors**, plus 17 subtests over 846 test files.
- Client gates on `c8b910c43`: `tsc --noEmit` rc=0 with 0 `error TS`, `tsc -p tsconfig.test.json` rc=0, src runner **2170 / 2170 / 0 fail**, preview-server runner **16 / 16 / 0 fail** (reported separately, never summed), build rc=0 -> `main.bundle.js` 5334606 bytes / sha256 `71e92781e0c0e9addf9f00d68816a8058ab40df6459df10458df85e45e04cd76`.
- Browser witness run 19 on `c8b910c43` (own port 4303, fresh SQLite seed): 9 of 9 scenarios, 29 explorer calls, 0 exceptions / 0 console errors / 0 API failures, served bundle identical to the gate build; capturedAt `2026-12-14T00:13:46.542Z`, wrapper rc=0. Report: `witness-report-run19.json`.
- CI on `c8b910c43ea2301f50add15142fcc6de30950525`: 11 / 11 checks success on the code head `c8b910c43` (Vercel Preview Comments, Vercel – cubi-web-preview, postgres 1m46s, web 3m53s, test 3.11 7m43s / 3.12 12m19s / 3.13 8m45s, typecheck apps/client-sync 34s / apps/desktop 34s / apps/mobile 33s / apps/web 1m24s)
- Correction (evidence over the earlier claim): the sentence "the docs-only commits show only the 2 Vercel checks by workflow path filtering" is wrong and is fixed everywhere it appeared. Measured truth: only the `690b0444b` push (docs-only, 20:13:47 UTC) reported just the 2 Vercel checks, because GitHub Actions created **no workflow run at all** for that push (repo-wide `actions/runs` search in its push window: 0 runs); `ci.yml` and `client-typecheck.yml` carry no `paths`/`paths-ignore` (verified in `690b0444b`'s own tree and at head), so path filtering is not the mechanism. Later docs-only heads (`bea890b3b`, `d56eb2341`) each ran all four workflows. The Vercel app reports its checks per commit regardless.
## Sixth main merge (ISSUE-002 Issue Navigator + register variables table, `f6f71a908` -> `d691164c7`, merge `56bf0919e`)

- `origin/main` moved a fifth time before the GitHub merge and this time it brings real code: 123 files (+18,146 / -41) — ISSUE-002 Tools ▸ Issue Navigator (`#2425`) plus the required-variables register table (`#2431`). Incoming Python: 6 `src/construction_pm` files (`project_lifecycle_routes.py`, `wsgi.py`, `p6_code_reference.py`, `p6_issue_api.py`, `p6_issue_repository.py`, `privilege_gates.py`) and 3 test files (`test_p6_issue_navigator_routes.py`, `test_p6_issue_repository.py`, `test_privilege_gates_v26.py`). Compile gate: `py_compile` rc=0 on all 10 incoming `.py` files. One content conflict in `v26-window-traceability-and-acceptance-matrix.md`, resolved on the superset side: ISSUE-002's row taken from main's newer WIRED_WRITE evidence, our TRK-003 amendment clause and dated changelog row kept (the conflict was EOL-driven CRLF-vs-LF plus exactly those 3 content hunks).
- Because the incoming delta changes Python source, the previous suite figure does NOT carry and the full suite was re-run on the combined tree: **8299 passed / 394 skipped / 0 failed / 0 errors**, plus 17 subtests passed, 22 disjoint chunks over 847 test files (wall 00:44:35-02:26:17 UTC), every chunk `rc=0`
- Client gates on `56bf0919e`: `tsc --noEmit` rc=0 with 0 `error TS`, `tsc -p tsconfig.test.json` rc=0, src runner **2202 / 2202 / 0 fail**, preview-server runner **16 / 16 / 0 fail** (reported separately, never summed), build rc=0 -> `main.bundle.js` 5359591 bytes / sha256 `6308568bd79b552f227dccaa0ebef13f3bb6c9908ee89262860733fbf32be43c`
- Browser witness run 20 on `56bf0919e` (own port 4304, fresh SQLite seed): 9 of 9 scenarios, 29 explorer calls, 0 exceptions / 0 console errors / 0 API failures, served bundle identical to the gate build; capturedAt `2026-12-14T00:54:56.236Z`, wrapper rc=0. Report: `witness-report-run20.json`.
- CI on `56bf0919e2b14fa6d829b33be031206ec67586bc`: 11 / 11 checks success on the code head `56bf0919e` (Vercel Preview Comments, Vercel – cubi-web-preview, postgres 1m45s, web 3m53s, test 3.11 10m34s / 3.12 17m18s / 3.13 13m06s, typecheck apps/client-sync 36s / apps/desktop 42s / apps/mobile 34s / apps/web 1m08s); the docs-only head `9b025be67` again showed only the 2 Vercel reports (1 check-run + 1 deployment status) with 0 Actions run objects — GitHub Actions created no workflow run for that push at all, not path filtering (`ci.yml`/`client-typecheck.yml` carry no `paths`/`paths-ignore`)
## Seventh main merge (docs-only: `PRODUCTION_VERCEL` duty row, `d691164c7` -> `91eba2be0`, merge `069888897`)

- `origin/main` moved once more before the GitHub merge, but this time the delta is a single docs file (`docs/deploy/PRODUCTION_VERCEL.md`, +44 lines; PR `#2433`). Merge-gate on current main therefore took the cheap path with the full carry proof: two `git ls-tree -r` OID comparisons over **7,154 files** show exactly one changed blob (that docs file) and **854/854 `tests/` + 558/558 `src/` + 918/918 `apps/` blobs identical** to the pre-merge tip `8d6cef15a`, so the suite figure above (8,299/394/0/0 + 17 subtests over 847 files) **carries to the combined tree** without re-running the Python suite — the incoming delta touches no Python, no test, and no client input.
- Client gates were still re-measured on `069888897` (policy: re-run the gates on the combined tree): `tsc --noEmit` rc=0 with 0 `error TS`, `tsc -p tsconfig.test.json` rc=0, src runner **2202 / 2202 / 0 fail**, preview-server runner **16 / 16 / 0 fail** (reported separately, never summed), build rc=0 -> `main.bundle.js` 5359591 bytes / sha256 `6308568bd79b552f227dccaa0ebef13f3bb6c9908ee89262860733fbf32be43c`
- Browser witness run 21 on `069888897` (own port 4305, fresh SQLite seed): 9 of 9 scenarios, 29 explorer calls, 0 exceptions / 0 console errors / 0 API failures, served bundle identical to the gate build (`6308568bd79b552f`); capturedAt `2026-12-14T02:37:57.866Z`, wrapper rc=0. Report: `witness-report-run21.json`.
## Eighth main merge (SC-23 unclaimed-clauses evidence + scenario tests, `91eba2be0` -> `4c5860d333`, merge `64448ce3b`)

- `origin/main` moved again with real code this time: 11 files (+996) — the SC-23 unclaimed-clauses evidence pack plus scenario test changes, including `tests/test_scenario_service.py` (+33) and `apps/web/src/scenario-merge-dialog.test.ts`. Because the incoming delta changes Python source and a client test input, neither the suite figure nor the client figures carry and both were re-taken on the combined tree: **8300 passed / 394 skipped / 0 failed / 0 errors**, plus 17 subtests passed, 22 disjoint chunks over 847 test files (wall 02:44:49-04:18:29 UTC), every chunk `rc=0` `tsc --noEmit` rc=0 with 0 `error TS`, `tsc -p tsconfig.test.json` rc=0, src runner **2205 / 2205 / 0 fail**, preview-server runner **16 / 16 / 0 fail** (reported separately, never summed), build rc=0 -> `main.bundle.js` 5359591 bytes / sha256 `6308568bd79b552f227dccaa0ebef13f3bb6c9908ee89262860733fbf32be43c` Browser witness run 22 on `64448ce3b` (own port 4306, fresh SQLite seed): 9 of 9 scenarios, 29 explorer calls, 0 exceptions / 0 console errors / 0 API failures, served bundle identical to the gate build; capturedAt `2026-12-14T02:50:34.154Z`, wrapper rc=0. Report: `witness-report-run22.json`.
## Ninth main merge (PAGE-SETUP-v26 window + CB-30 band evidence — first chunk-level suite carry, `4c5860d333` -> `f453c98cf`, merge `a14a423d6`)

- `origin/main` moved again mid-run, this time with a full feature unit from another line: 58 files (+5,746 / -62) — the PAGE-SETUP-v26 page-setup window (`apps/web/src/workspace-page-setup.ts`, `workspace-dialogs.ts`, `main.ts`, `styles.css`), client tests (`ui-layout.test.ts`, `workspace-desktop-shell.test.ts`, `workspace-page-setup.test.ts`), regenerated parity TSVs, and the CB-30 band evidence pack. **No Python source, no `tests/` file, and no `conftest.py` changed.** Per the chunk-level carry rule this is the first merge where the 2-hour suite was NOT re-run: the carry decision tool (`trk003i-chunk-carry.py`) compared the git blob OID of every listed test file between `64448ce3b` and `a14a423d6` and returned **22/22 CARRY (847/847 test blobs identical, 0 conftest changes, 0 RERUN)**. A targeted dependency check confirmed no Python test reads any changed client artifact: the only `tests/` matches for the changed names are scratch fixtures the tests write themselves (`(root / "styles.css").write_text(...)` in `test_preview_runtime.py`, `test_comparisons_production_composition.py`, `test_ai_action_project_plan_tools.py`). The suite figure therefore carries to `a14a423d6` as a **composite**: **8300 passed / 394 skipped / 0 failed / 0 errors**, plus 17 subtests passed, 22 disjoint chunks over 847 test files (wall 02:44:49-04:18:29 UTC on `64448ce3b`), every chunk `rc=0`; head-to-chunk mapping onto `a14a423d6`: **22 CARRY / 0 RERUN** (847/847 test blobs identical, 0 conftest changes — composite of carried chunks only, no overlapping counts)
- Client gates were re-taken on `a14a423d6` (the delta changes bundled client source, so the bundle figure cannot carry): `tsc --noEmit` rc=0 with 0 `error TS`, `tsc -p tsconfig.test.json` rc=0, src runner **2213 / 2213 / 0 fail**, preview-server runner **16 / 16 / 0 fail** (reported separately, never summed), build rc=0 -> `main.bundle.js` 5386500 bytes / sha256 `b80bd2de32fbd1ce445d9de7e3aacf0a6c0b9887b9a5191da191e117cd188802`
- Browser witness run 23 on `a14a423d6` (own port 4307, fresh SQLite seed): 9 of 9 scenarios, 29 explorer calls, 0 exceptions / 0 console errors / 0 API failures, served bundle identical to the gate build (`b80bd2de32fbd1ce`); capturedAt `2026-12-14T04:31:44.171Z`, wrapper rc=0. Report: `witness-report-run23.json`.
## Tenth main merge (THR-002 threshold disable/re-enable + threshold persistence — chunk-level carry with re-runs, `f453c98cf` -> `13dd9d032d`, merge `9171e4bcd`)

- `origin/main` moved again: one commit `13dd9d032d` ("THR-002: disable and re-enable a threshold from the Status column; delete cascades to its generated issues (row 120)" = PR #2440), incoming delta measured from the merge-base `f453c98cf`: **53 files (+4,529 / -33)**. Unlike the ninth merge this delta DOES touch Python: 4 source modules (`src/construction_pm/deployment/production_runtime.py`, `src/construction_pm/preview/runtime.py`, `src/construction_pm/threshold_application.py`, `src/construction_pm/threshold_persistence.py`), 3 test files (`tests/test_threshold_api.py`, `tests/test_threshold_application.py`, `tests/test_threshold_http_routes.py`) and one evidence script. Merged into the branch as `9171e4bcd37546d3f71b2c8b61f95919bb4249d6` (parents `13940bafd` + `13dd9d032d`), no conflicts, superset taken on the shared docs files. `py_compile` swept all 7 incoming `.py` files with rc=0 (a merged tree needs a compile gate, not only a suite).
- Carry decision tool `trk003j-closure.py` (report: `chunk-carry-analysis-merge10.txt`) built the AST import graph over all 551 `src/construction_pm` modules, computed which source modules transitively reach one of the 4 changed modules (**10**), then per chunk checked (a) git blob identity of every listed test file between `64448ce3b` and `9171e4bcd`, (b) whether any of its tests imports a reaching module, and (c) that the single `tests/conftest.py` neither changed nor reaches a changed module. Result: **5 chunks CARRY (01, 06, 07, 08, 16 - 200 test files, 0 blob differences, 0 transitive hits) / 17 chunks RERUN on `9171e4bcd`**. A text-only match had flagged chunk 16 because `tests/test_p6_remote_exchange.py:52` contains a bare `import construction_pm`; the graph proves this is a path anchor, not an import edge - `src/construction_pm/__init__.py` does not exist (namespace package), so that statement executes no module code and cannot reach the threshold modules. The two independent methods (direct test-reference mapping and transitive import closure) agree exactly on the 17/5 split.
- **carry proof**: 5 chunks / 200 test files blob-identical between `64448ce3b` and `9171e4bcd` (0 changes, 0 conftest changes, 0 imports of any of the 10 src modules that reach a changed module) carrying 1900 passed / 55 skipped from the `64448ce3b` run (wall 02:45:26-03:36:58 UTC); 17 chunks / 647 test files re-measured on `9171e4bcd` (wall 05:24:47-07:09:27 UTC) The composite suite figure for `9171e4bcd` is the non-overlapping union of the 5 carried chunks (numbers measured on `64448ce3b`, identity-proven) and the 17 re-run chunks (numbers measured on `9171e4bcd`): **8301 passed / 394 skipped / 0 failed / 0 errors**, plus 17 subtests passed, over 22 disjoint chunks / 847 test files (5 carried chunks = 1900 passed / 55 skipped, 17 re-run chunks = 6401 passed / 339 skipped; head->chunk mapping in `chunk-carry-analysis-merge10.txt`, no overlapping counts, every chunk rc=0)
- Client gates were re-taken on `9171e4bcd` (the delta ships client source, so the bundle figure cannot carry - it changed): `tsc --noEmit` rc=0 with 0 `error TS`, `tsc -p tsconfig.test.json` rc=0, src runner **2215 / 2215 / 0 fail**, preview-server runner **16 / 16 / 0 fail** (reported separately, never summed), build rc=0 -> `main.bundle.js` 5390802 bytes / sha256 `170f2ac7c2605445670e9ed08d34841a02f0e01fc2d58c5cfb23f25e04082ae1`
- Browser witness for the chain: run 24 was taken on the combined eleventh head `95d066279` (this head `9171e4bcd` is its ancestor, proven with `git merge-base --is-ancestor`), 9 of 9 scenarios, 0 exceptions / 0 console errors / 0 API failures, served bundle identical to that head's gate build; full details in the eleventh-merge section (`witness-report-run24.json`).
## Eleventh main merge (RES-007 future-period buckets + SC-24 checker read normalization + migration body-change fix — chained chunk-level carry, `13dd9d032d` -> `f7aa8d4d4`, merge `95d066279`)

- `origin/main` moved again while the tenth-merge re-run was in flight: three commits — `25f96e7ee` ("RES-007: plan future-period assignment buckets by hand (Planned + Remaining, privilege-gated)" = PR #2432), `6c4754218` ("test(audit): SC-24 — the checker reads the blob: CRLF normalized on read, widening gate fed identical bytes" = PR #2438) and `f7aa8d4d4` ("fix(migrations): body-change detection + fail-isolated steps — a recorded step is never re-run" = PR #2441). Incoming delta measured from the merge-base `13dd9d032d`: **139 files (+20,692 / -100)**, including 7 changed Python source modules (`src/construction_pm/deployment/migrations.py`, `src/construction_pm/http/project_lifecycle_routes.py`, `p6_resource_assignment_repository.py`, `p6_resource_read_api.py`, `p6_resource_write_api.py`, `privilege_gates.py`, `resources/future_periods.py`), 4 changed test files (`tests/integration/test_postgres_issue_678_backend_runtime_regression_live.py`, `tests/test_migrations_body_change_detection.py`, `tests/test_migrations_tracking_registers.py`, `tests/test_p6_future_bucket_planning.py`) and 7 client files: `apps/web/src/future-buckets.ts` (+184/-0), `future-buckets.test.ts` (+300/-0), `workspace-assignments.ts` (+399/-32), `workspace-assignments.test.ts` (+24/-3), `resource-usage.test.ts` (+10/-2), `workspace-activity-usage.test.ts` (+13/-1), `apps/web/e2e/assignments-v26.mjs` (+229/-16).
- Overlap with this unit's files (merge-base -> each side), only two: `src/construction_pm/http/project_lifecycle_routes.py` is pure addition on both sides (main +166/-0 for the future-bucket routes, this branch +67/-0 for the `/tracking/resource-explorer` route) and git merged it automatically, keeping both route groups. `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` is the single conflict (`merge-tree` preview agreed): each side rewrites a *different* row - main the RES-007 row at line 123, this branch the TRK-003 row at line 125 - and both append one changelog line at the same position (139/140). Resolution is the **union**: both row rewrites kept, both changelog lines kept in date order. `py_compile` rc=0 on 25/25 incoming `.py` files (re-measured on the combined tree)
- Chained carry: the parameterised closure tool `trk003k-closure.py` was run twice against the combined head - baseline `64448ce3b` (lineage of the chunks carried at the tenth merge) and baseline `9171e4bcd` (lineage of the chunks measured there) - and a chunk keeps its existing number only when it is clean in its own lineage (blob-identical test files, no import of an src module reaching a changed module, no conftest problem). **2 chunks kept from the `64448ce3b` run** (1,6, clean in both lineages), **0 chunks kept from the `9171e4bcd` run** (none), **21 chunks re-run on the combined head** (0,2,3,4,5,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22) **8328 passed / 394 skipped / 0 failed / 0 errors**, plus 17 subtests passed over 23 disjoint chunks / 849 test files under a three-way head->chunk mapping (`64448ce3b`: chunks 1,6; `95d066279`: chunks 0,2,3,4,5,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22); every chunk rc=0, carried chunks only with proven blob identity plus a clean src import closure, no overlapping counts
- Client gates were re-taken on the combined head (main ships client source, so the bundle figure cannot carry): `tsc --noEmit` rc=0 with 0 `error TS`, `tsc -p tsconfig.test.json` rc=0, src runner **2227 / 2227 / 0 fail**, preview-server runner **16 / 16 / 0 fail** (reported separately, never summed), build rc=0 -> `main.bundle.js` 5407784 bytes / sha256 `52cf54f919ba052e910c62a5886a5d12ee2b83c54818b6953e442cc0bf251ad2`
- Browser witness run 24 on `95d066279` (own port 4308, fresh SQLite seed): 9 of 9 scenarios, 29 explorer calls, 0 exceptions / 0 console errors / 0 API failures, served bundle identical to the gate build (`52cf54f919ba052e`); capturedAt `2026-12-14T11:38:39.187Z`. Report: `witness-report-run24.json`.


## فرود روی `main` (squash merge) و اثباتِblob

**ادغام:** PR #2427 با چشم‌پوشی مالک از ردیف سهمیهٔ Vercel روی هد `95d066279` و پس از سبزی کامل روی
هد نهایی، در 2026-12-14T12:10:44Z به‌صورت **squash** روی `main` فرود آمد: کامیت فرود `4866aa297` با والد
`0f079b06e` (نوک `origin/main` در لحظهٔ ادغام). نکتهٔ زمان‌بندی: در فاصلهٔ بررسی تا ادغام، `origin/main`
۶ کامیت دیگر جلو رفته بود (۲۰۸ فایل، کار واحدهای دیگر)، پس ادعای «برابری درخت کاملِ نوک شاخه با کامیت
فرود» در این لحظه درست نیست؛ اثبات به‌صورت **برابری دلتای خودِ شاخه** ثبت می‌شود و ابزار آن
`trk003k-land-proof.py` است (خروجی ماشین‌خوان: `land-proof.json` در همین پوشه):

- **برابری مجموعهٔ فایل:** دلتای شاخه از merge-base `f7aa8d4d4` = 102 فایل؛ دلتای کامیت فرود از والدِ
  `main` خود = 102 فایل؛ اشتراک دو مجموعه دقیقاً یکی است (۰ فایل جاافتاده، ۰ فایل اضافه).
- **برابری بایت‌به‌بایت:** 99 فایل از 102 فایل با همان blob OID در درخت نوک شاخه و درخت کامیت
  فرود. سه فایل مشترک با دلتای main (`src/construction_pm/deployment/production_runtime.py`،
  `src/construction_pm/http/project_lifecycle_routes.py`، `src/construction_pm/preview/runtime.py`)
  ذاتاً نمی‌توانند با نوک شاخه یکسان باشند؛ برای این‌ها ادعای قوی‌تر گرفته شد: **OID درخت کامیت فرود
  (fa4f2269d) با درختِ خودِ `git merge-tree --write-tree 0f079b06e 3e9b840c5` برابر است** — یعنی هر دو
  طرفِ سه‌راهه (افزودهٔ این واحد و افزودهٔ main) در فایل فرودآمده حاضرند و چیزی اختراع یا گم نشده؛
  تطبیق blob برای هر ۳ فایل جدا هم بررسی شد (۳/۳).
- **کنترل منفی:** همان مقایسه‌گر روی جفتِ دانسته-متفاوت `f7aa8d4d4..0f079b06e` تعداد 208 فایل را
  گزارش می‌کند (صفر نیست)، پس «برابریِ» بالا خروجیِ یک مقایسهٔ تهی نیست.
- **انتساب باقی‌ماندهٔ تفاوت:** هر 208 فایلی که درخت فرود با نوک شاخه تفاوت دارد درون دلتای خودِ main
  (`f7aa8d4d4..0f079b06e` = 208 فایل) جا می‌گیرد؛ یعنی هیچ‌کدام کارِ این واحدِ از‌دست‌رفته نیست.
- **پوشش و حجم:** `apps`: 8, `docs`: 84, `src`: 6, `tests`: 4 — در مجموع +30,765 / -2,407 خط.
- **CI روی هد نهایی PR (`3e9b840c5`):** CI on the final PR head `3e9b840c5` (measured with `gh api .../check-runs` and `.../status` at 12:09:25 UTC): 9 of 9 GitHub Actions jobs success. Total green rows on the final head: 9 GitHub Actions + 1 check-run(s) + 1 Vercel deployment status = 11, 0 red. No waiver is needed for this head (the quota waiver the owner granted covered the earlier head `95d066279`, whose Vercel row is recorded in `trk003k-vercel-95d066279.txt`). متن کامل در `ci-final-head.txt` در همین پوشه.
- **CI پس از فرود روی `main` (`4866aa297`):** 9 از 9 کار GitHub Actions موفق (postgres 1m28s, web 4m08s, test (3.11) 11m51s, test (3.12) 14m07s, test (3.13) 13m34s, typecheck (apps/client-sync) 1m01s, typecheck (apps/desktop) 43s, typecheck (apps/mobile) 40s, typecheck (apps/web) 1m24s)؛
  check-runهای غیر-Actions: `build`, `deploy`, `postgres-sync`؛ وضعیت شخص ثالث: `Vercel – cubi-web-preview` = success؛ combined = `success`.

ردیف ماتریس **WIRED_WRITE** می‌ماند (نه VERIFIED): شکاف‌های enterprise/cross-project/code-dictionary
پس از فرود هم برجا هستند و برابری production منتظر اکانت تست مالک است.
