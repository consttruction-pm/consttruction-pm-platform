# SCH-005 — leveling log register: what is now real, and what is still a claim

Date: 2026-12-08. Line 3, branch `feat/line3-help-parity-2026-12-07`, HEAD before this package:
`5d63d77b8` (TRK-002). Code commit: `d290b0ff6b8e99e7c21220a4cbe46ced266b872d` — the suites and the
witness below were run against that tree, and the witness file stamps it. Python 3.11.4, Windows
host, imports pinned to this worktree's `src`.

## The audit gap this closes

`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` records SCH-005
("Level Resources log / leveling results") as **NOT_AUDITED**. The pass-2 note in
`not-audited-rows-audit.md` is that leveling itself exists — `schedule_with_resource_leveling` runs
inside schedule evaluation through the persisted resolver — but nothing of the *result* survived the
request: no leveling-log object, no register, no route, no gate. v26 writes the leveling result out
to a log file (G57535-02 Ch.6 index 301, printed "Page 39 of 61": "Mark the **Log to File** checkbox
to record your leveling results in a log file") and notes assignments that failed leveling even when
others succeeded (index 302, printed "Page 40 of 61"). Both are report artifacts; CUBI had neither.

## What was added

| File | Lines | Role |
| --- | --- | --- |
| `src/construction_pm/leveling_log.py` | 1129 | The log document: `RunIdentity`, `LevelingOptions`, `ConflictRecord`, `MoveRecord`, `DeferredRecord`, `FeasibilityRecord`, `LevelingLog` (canonical JSON + sha256), `LevelingRunFacts`; `leveling_log_from_run()` derives the whole document from the engine's own objects |
| `src/construction_pm/leveling_log_persistence.py` | 279 | SQLite register `leveling_logs`: insert-or-replay per run, scope columns outside the document, verdict-filtered list, `find_by_run`, no update and no delete |
| `src/construction_pm/leveling_log_api.py` | 362 | Service: `record_run` (the only writer), `sink` (the adapter the evaluation seam calls), `list_logs`/`open_log`/`open_run_log`/`export_log`/`catalogue`, `refuse_mutation`, and `to_exchange_document` for the log-file form |
| `src/construction_pm/http/leveling_log_routes.py` | 478 | `/api/projects/<id>/p6/leveling-log[…]`: `owns()`, verb table, gate order, error envelope; four GETs and a blanket write refusal |
| `src/construction_pm/schedule_evaluator.py` | +193/−23 | The recording seam: captures conflicts *before* leveling, the accepted shifts, the residuals, and the conflict a refused run died on; `_observe`/`_record_leveling` keep the observer from failing a calculation |
| `src/construction_pm/backend_p0/authoritative_schedule_query.py` | +37 | `leveling_recorder` field and `bind_leveling_recorder(auth_context)`: scope comes from the request, never from inside the engine |
| `src/construction_pm/http/production_composition.py` | +65/−3 | Builds the store on the deployment's SQLite connection, mounts the family additively, wires the sink into the provider |
| `src/construction_pm/http/wsgi.py` | +2 | Query-string passthrough for `/p6/leveling-log` (`?verdict=`, `?limit=`), same rule as the other families |
| `src/construction_pm/privilege_gates.py` | +15 | One gate rule: `project.level_resources` → v26 page 489; no change to the owner bypass or an existing rule |

Contract: `p6-leveling-log.v1`. `tracking_read_model.py`, `tests/test_tracking_read_model.py` and
`http/project_lifecycle_routes.py` were not touched; the Global Change / UTIL-001 files were not
touched. No line-2 file was read or written by this package.

## The one design decision worth arguing with

The register has **no client-facing write**. A row appears only because a leveling run produced it,
through `LevelingLogService.sink` called from the evaluation seam. That is deliberate: a form that
could type a verdict into the register would turn the log into a claim *about* a schedule rather
than evidence *of* one, and v26's log file is the latter. Consequences that are now tested rather
than asserted:

- `log_id` is derived from `(tenant, project, calculation_run_identity)`, so a replay of the same
  calculation cannot fork a row; the store returns `created=False` and no second audit event.
- Every `POST/PUT/PATCH/DELETE` in the namespace is answered first by the privilege box
  (`PRIVILEGE_DENIED` when the profile denies "Level Resources", `LEVELING_LOG_WRITE_NOT_AUTHORIZED`
  when the role bridge denies) and then by the register itself with `LEVELING_LOG_IMMUTABLE` (409).
- A run that leveling **refused** is still recorded, because the unresolved conflict it died on is
  exactly what index 302 says the report notes. A refused run that found no conflict writes nothing,
  since an empty row would claim a leveling pass that never happened.
- The observer is allowed to fail and the calculation is not: `_observe()` returns `None` on any
  error and `_record_leveling()` swallows write failures, so a register that cannot be written costs
  a row and not a schedule request. The read side keeps reporting the breakage instead of answering
  with an empty history, which would read as "this project never leveled".

## Three defects this package's own tests found (fixed here, not papered over)

1. `leveling_log_persistence` read rows with `existing[:2]`; a deployment connection using
   `sqlite3.Row` raises `TypeError` there. Reads are now positional (`_decode(document, logged_at)`).
   Found by the persistence suite, which sets `row_factory = sqlite3.Row` on purpose.
2. The log builder called the engine's `select_leveling_resources`, so a selection naming a resource
   absent from the ledger made the *observer* raise `UNKNOWN_RESOURCE` where the scheduler owns that
   refusal. `_selected_resources()` now tolerates it, and the engine's own refusal is unchanged.
3. Residual over-allocations were excluded from `deferred`, so an over-allocated run named nobody —
   index 302 promises the failing assignment "is noted in the leveling report". `DeferredRecord`
   gained `still_over_allocated`, and the conflicts left unresolved are now recorded.

## Help basis, kept honest

`pages.txt` is split on `\f`; PDF page *n* is `pages[n-1]`. Vocabularies are pinned to the committed
corpus `docs/reference/help/engineering-v26/pages.txt`, and the tests re-read the corpus rather than
trusting this document: index 301 and 302 pin the two quoted sentences, and page **489** must contain
"Level Resources option" / "Determines whether the profile will enable users to level resources."
(`tests/test_leveling_log_routes.py`). The privilege basis is G57530-01 p.69, which is that committed
page.

## Tests and the live witness

| Suite | Result | What it proves |
| --- | --- | --- |
| `tests/test_leveling_log_model.py` | 22 passed | Derivation from real engine objects (`BackwardLevelingShift` sign rules, `CapacityRecord` decimal text), verdict/count consistency, direction-aware moves, deferral vocabulary, determinism, payload round-trip, engine-mirroring scoping |
| `tests/test_leveling_log_persistence.py` | 23 passed | Insert-or-replay per run, replay never re-audits, scope isolation across tenant/project, verdict filter with residuals named, list ordering and limits, and the `sqlite3.Row` read path |
| `tests/test_leveling_log_routes.py` | 41 passed | Verb table and gate precedence against the real `route_privilege`/`GATE_RULES`, the corpus pages, error envelopes, immutability, plus the WSGI mount |
| `tests/test_leveling_log_production_composition.py` | 6 passed | **End-to-end witness**: the composed production app, the persisted resolver over SQLite, `POST /api/v1/schedule/query`, then the log family reading that same register |

`sch-005-live-witness.py` (this directory) runs that chain and prints what the app actually
answered; `sch-005-live-witness.txt` is its saved output. The real leveled run: resource `R-1`
demands 16 units against 8 on 2026-10-19, `B` is advanced backward (−1 working day,
`advanced_days 1`) and `A` pushed forward to 2026-10-20, project finish 2026-10-20, verdict
`feasible`, `conflict_count 1`, `moved_activity_count 2`, `deferred []`, `log_id
ll-0fe74a76d28a5589`, run identity `2f15ab6e…e28b`, audit action `leveling_log.recorded`. Four write
attempts by a `project_admin` return 409 `LEVELING_LOG_IMMUTABLE`, the list still holds one row, and
the export carries a `content_sha256` and no `tenant_id`/`logged_by`.

Import provenance is printed by that script: `construction_pm.schedule_evaluator` resolves to
`cubi-line3-impl/src/…`. This matters on this host: site-packages contains
`__editable__.construction_pm_platform-0.1.0.pth` → `Documents/GitHub/cubi-v26-queue-2/src`, so an
unpinned interpreter in this worktree imports **line 2's** package. Every command below pins this
worktree's `src` first (`PYTHONPATH=src`, or pytest's `pythonpath = ["src"]` from `pyproject.toml`).

## Local CI gates (owner directive of 2026-12-08)

The repository's Python gate is `.github/workflows/ci.yml`: `pip install -e ".[test]"` then
`python -m pytest -q` on ubuntu, Python 3.11/3.12/3.13. **There is no lint or type-check job for
Python in this repository** — `pyproject.toml` declares no `[tool.ruff]`/`[tool.mypy]` section and
neither tool is installed on this host — and the typecheck workflows (`client-typecheck.yml`,
`web.yml`) run `npm run typecheck` in `apps/*`. This package changes no file under `apps/`, so those
gates are unaffected by it. What was run locally, verbatim:

| Gate | Command | Result |
| --- | --- | --- |
| CI-equivalent full suite | `py -3 -m pytest -q` + 11 `--ignore` flags (below) | **5702 passed, 309 skipped, 6 failed** in 42m01s, Python 3.11.4 |
| The four SCH-005 suites | `PYTHONPATH=src py -3 -m pytest -q tests/test_leveling_log_*.py` | **92 passed** in 5.72s |
| Evaluator / leveling seam | `… tests/test_schedule_evaluator.py tests/test_persisted_resource_leveling_resolver.py tests/test_schedule_query_production_composition.py tests/test_authoritative_schedule_query.py` | 16 + 9 + 8 + 19 passed |
| Gates | `… tests/test_privilege_gates_v26.py tests/test_privilege_gates_http.py` | 79 + 8 passed |
| HTTP surface | `… tests/test_project_lifecycle_http_routes.py tests/test_project_lifecycle_wsgi.py` | 118 + 5 passed |
| UTIL-001 (must not regress) | `… tests/test_global_change_routes.py tests/test_global_change_api.py` | 35 + 34 passed |
| TRK-002 (must not regress) | `… tests/test_tracking_layout_routes.py tests/test_tracking_layout_http_routes.py` | 47 + 8 passed |

### The six failures are this Windows host, not this package

`python -m pytest -q` cannot be green on Windows for reasons that predate SCH-005 and that CI (Linux)
does not have. Each was re-run alone, and the cause is the platform, not the diff:

| Failing test | Cause |
| --- | --- |
| `tests/scheduling/test_leveling_cpm_reuse.py` (2), `test_scheduling_job_lifecycle.py::test_job_persists_the_authoritative_engine_hash` (1) | `src/construction_pm/scheduling/benchmark_fixtures.py:29` does `import resource`, a POSIX-only stdlib module. 11 more files under `tests/scheduling/` fail at *collection* for the same reason, which is why they are `--ignore`d in the gate above (81 files in that directory, 70 of them collected: 1431 tests). |
| `tests/test_vercel_preview_runtime.py::test_deployment_database_is_scoped_to_the_deployment` | asserts `str(path).startswith("/tmp/cubi-preview-")`; `WindowsPath` renders `\tmp\cubi-preview-…` |
| `tests/test_v26_reference_reproduction.py::CommittedHashTests::test_recorded_hashes_match_the_committed_pages_txt` and `::ReproductionTests::test_pages_txt_is_reproducible_from_the_committed_pdf` | this clone has `core.autocrlf=true`, so the checked-out `pages.txt` carries CRLF and its sha256 differs from the LF-committed digest; the re-extraction with the *same* xpdf 4.06 fails the same way for the same reason |

None of the four files references a module this package changed — `grep` for
`schedule_evaluator|authoritative_schedule_query|privilege_gates|production_composition|http.wsgi|leveling_log`
in them returns nothing — and none of the six failures touches a file in this diff. The gate therefore
has no SCH-005-related failure; the residual Linux-only coverage is the 11 `resource`-blocked
scheduling files, which CI runs and this host cannot.

## Re-gate on the merged tree (`6b8fd5db6`)

`origin/main` was merged into this branch (merge commit `6b8fd5db6eb575150ea32667693eae5273e26fc9`,
which carries Line 2's scenario engine `#2287`), so the whole gate was repeated on that tree rather
than reusing the pre-merge numbers:

| Gate on `6b8fd5db6` | Command | Result |
| --- | --- | --- |
| CI-equivalent full suite | `py -3 -m pytest -q` + the same 11 `--ignore` flags | **6260 passed, 315 skipped, 3 failed, 17 subtests passed** in 59m52s, Python 3.11.4 |
| Every suite this branch owns (SCH-005 + TRK-002 + UTIL-001) | `PYTHONPATH=src py -3 -m pytest -q tests/test_leveling_log_*.py tests/test_tracking_layout_*.py tests/test_global_change_*.py` | **267 passed** in 41.60s |
| SCH-005 live witness | `PYTHONPATH=src py -3 docs/…/sch-005-live-witness.py` | exit 0; body byte-identical to the `d290b0ff6` run — same run identity `2f15ab6e…e28b`, same `log_id ll-0fe74a76d28a5589`, same dates, same four 409s. Only the SHA header and the duplicated `__path__` entry differ. |

The three failures are the same three node IDs as before the merge; the `import resource` ones stayed
out of the run because their 11 files are `--ignore`d. Two were re-run alone at this head to keep the
cause in fresh output rather than in a claim:

- `test_deployment_database_is_scoped_to_the_deployment`: `assert False` against
  `'\tmp\cubi-preview-cubi-a.example.vercel.app.sqlite3' = str(WindowsPath('/tmp/cubi-preview-…'))` —
  the value is right, only `WindowsPath.__str__` renders the separators.
- `test_recorded_hashes_match_the_committed_pages_txt` (`engineering-v26`): the on-disk file hashes to
  `5cd68317…`, and the *same bytes* with CRLF folded to LF hash to `6977137f…`, which is both the
  recorded expectation and `sha256(git show HEAD:docs/reference/help/engineering-v26/pages.txt)`.
  `core.autocrlf=true` on this clone rewrites the checkout; the committed corpus is unchanged.

`git diff --name-only origin/main...HEAD` contains none of `tests/test_v26_reference_reproduction.py`,
`tests/test_vercel_preview_runtime.py`, `src/construction_pm/preview/` or `docs/reference/`, so the
three residuals cannot be caused by this branch. Merge therefore rests on local green: every gate this
branch can run on this host passed on the merged tree, and the two unreproducible gates are named above
(POSIX-only `resource` coverage is Linux/CI-only).

## Matrix consequence

SCH-005 moves from **NOT_AUDITED** to *implemented with a real, re-runnable witness*: the log object,
the register, the seam, the gate and the read surface exist and were executed against the composed
production app on this head. It is **not** marked `مطابق و تأییدشده`: the official Preview run of the
Leveling Log window (image + interaction evidence) is the owner's acceptance step and has not been
performed.

Two limits that are real, not ceremony:

- **The window does not exist yet.** This package is the server side. `Tools > Level Resources` in
  `apps/web` still has no leveling-log surface to open the register with, so the row cannot be
  accepted as a parity window until the UI is wired and observed in Preview.
- **The register is SQLite-only**, exactly like the Global Change and tracking-layout registers
  before it: `_build_leveling_log_service` returns `None` unless the activity master carries a real
  `sqlite3.Connection`, in which case the family is absent and answers 404 rather than pretending a
  run was logged. There is no PostgreSQL store for any of the three, so CI's Postgres service does
  not exercise this one either.
