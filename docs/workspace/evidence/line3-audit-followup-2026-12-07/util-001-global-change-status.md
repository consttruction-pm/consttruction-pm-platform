# UTIL-001 Global Change -- independent status note

This row is **not** part of the eight NOT_AUDITED rows and must not be merged with them.
NOT_AUDITED means "nobody has looked"; UTIL-001 was looked at and recorded as **MISSING**, and
it is the only MISSING row in the matrix. It is tracked here on its own so that the earlier
finding is not quietly overwritten by the newer code.

- Branch: `feat/line3-help-parity-2026-12-07`
- Matrix cell (unchanged, read only): `MISSING (no window, typed evaluator, preview/apply route or run history; the contract is requested in docs/workspace/architecture/p6-global-change-contract-request.md; see §2.1)`
- Evidence SHA: `ef508b649d890be2090b762d22fb633875c68d91`

## What the matrix cell now overstates

Two of the four clauses in that sentence no longer hold on this branch:

| Clause in the matrix | State at `ef508b649` | How it was checked |
|---|---|---|
| "no typed evaluator" | Already false at the parent `6bd1a5809`: `src/construction_pm/global_change_api.py` and `src/construction_pm/global_change_persistence.py` implement the frozen `p6-global-change-api.v1` contract (whitelisted plan validation, opaque single-use preview token bound to plan hash + project revision + actor + 15-min TTL, atomic apply, immutable runs, 19 error codes) | `git ls-tree -r --name-only 6bd1a5809 \| grep global_change` returns those two sources plus `tests/test_global_change_api.py` |
| "no preview/apply route or run history" | False at `ef508b649`: `src/construction_pm/http/global_change_routes.py` serves `POST .../p6/global-changes/preview`, `POST .../p6/global-changes`, `GET` (register) and `GET .../<run_id>` (run detail with its immutable plan), mounted additively through `ProjectLifecycleWsgiApp(extra_routes=...)` and wired in `http/production_composition.py` | `py -m pytest tests/test_global_change_routes.py -q` -> 35 passed; `tests/test_global_change_api.py` -> 34 passed; `tests/test_privilege_gates_v26.py` -> 79 passed; `tests/test_privilege_gates_http.py` -> 8 passed; `tests/test_project_lifecycle_wsgi.py` -> 5 passed; `tests/test_project_lifecycle_http_routes.py` -> 118 passed |
| "no window" | Still true | `git grep -iln "global.?change" -- apps/web/src` matches only `scheduling-reference-catalog.generated.ts`, and only inside its gap register (line 804 "Tools / Global change", line 816 "No verified safe Global Change evaluator/transaction path was found in this source scan") |
| Permissions | Half true. The **run** box is now wired: `GATE_RULES` gained `project.run_global_change` with the Help page read out of the committed text (`_V26_PAGES` -> 491) and the write methods of the namespace resolve to it. The **definitions** box, `global.edit_global_change_definitions`, is declared in `GLOBAL_PRIVILEGES` with `security_privileges.py` recording G57530-01 Ch.8 PDF p. 61, but it has no gate rule | `tests/test_privilege_gates_v26.py` re-derives every `_V26_PAGES` entry from the committed Help text and passes |

## What is genuinely left before this row can move

1. A Global Change **definitions** store (create/edit/delete of saved specifications) and its
   gate rule for `global.edit_global_change_definitions`. Deliberately not wired yet: adding a
   permission name without a store behind it would put a checkbox on a dialog that does nothing.
2. The Tools / Global Change window in `apps/web` on top of the four v1 routes.
3. Preview evidence: an apply run observed in the official Preview at this SHA, with the before/after
   rows and the audit event seen in the UI. Nothing in this note is a VERIFIED claim -- the tests
   above run against the in-process WSGI app, not a browser.
4. The PostgreSQL store for the same contract is a separate package and is not claimed anywhere.

The matrix is single-author, so none of the above was written into it; this file is the evidence
record instead.

## Live HTTP observation at `ef508b649`

`live_preview_global_change_check.py` drove the four routes through a socket against a running
`python -m construction_pm.preview.server` process (127.0.0.1:4179, a fresh demo SQLite under the
git-ignored `.preview/`, removed afterwards -- the shared `.preview` database of the main clone was
never opened for writing). Verbatim results:

```
unauthenticated GET register                   401 SESSION_REQUIRED
POST /login role=admin                         303 cookie=True
register read over HTTP                        14 activities, revision 7, 10 Not Started
POST .../preview                               200 matched=10 affected=10
preview writes nothing                         durations identical = True
POST .../global-changes (apply)                200 run_id=GCH-1 status=applied
rows actually moved                            10 moved, exactly the filter target = True
new values are before+2                        True
spent token re-applied                         409 GLOBAL_CHANGE_PREVIEW_ALREADY_APPLIED
GET register                                   200 runs=['GCH-1']
GET run detail                                 200 plan.subject=activities entries=10
```

The Chapter 8 box was observed on the same live process:

| Session | `POST .../p6/global-changes/preview` |
|---|---|
| `role=admin` (preview-admin, project write) | 200, `kind=global_change_preview`, matched 10 |
| `role=planner` | 200 with a token -- the legacy role bridge carries `PROJECT_WRITE`, which is what `project.run_global_change` resolves to for a profile-less demo user |
| `role=viewer` | 403 `GLOBAL_CHANGE_WRITE_NOT_AUTHORIZED` (`message_key=error.global_change.write`, `retryable=false`) |

## A machine-level hazard found while doing it

The first run of the same script returned `404 ROUTE_NOT_FOUND` for all four routes. That was not
this package: a machine-wide editable install puts `cubi-v26-queue-2` on the path, and a bare
`py -m construction_pm.preview.server` on this host imports **that** checkout's `construction_pm`

```
pkg: ['...\\cubi-v26-queue-2\\src\\construction_pm']
wsgi module: ...\\cubi-v26-queue-2\\src\\construction_pm\\http\\wsgi.py   has _dispatch: False
```

The Preview server has to be started with this worktree's `src` first or the observation is a
measurement of someone else's line:

```
PYTHONPATH="C:/Users/SAAM FF/Documents/GitHub/cubi-line3-impl/src" \
  py -m construction_pm.preview.server --database .preview/<fresh>.sqlite3 \
     --web-root <built apps/web> --host 127.0.0.1 --port 4179
```

**Path note (2026-12-20, line 3):** that `PYTHONPATH` names the old `C:` checkout, which is gone. Re-running
the same observation on this host means `D:\CUBI\Documents\GitHub\consttruction-pm-platform\src` (or the
active unit worktree under `D:\CUBI\AppData\Local\`); the rule the command demonstrates — the Preview server
must see this worktree's `src` first — is unchanged.

The pytest suites are not exposed to this: `tests/test_global_change_routes.py` asserts that
`construction_pm.http.global_change_routes.__file__` resolves inside this repository, so a wrong
resolution fails the suite instead of producing a fake PASS.

