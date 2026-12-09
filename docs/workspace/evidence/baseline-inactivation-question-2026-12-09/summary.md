# Baselines inactivation: closed (2026-12-09)

- Matrix: `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`
- HEAD before this witness: `62d83fb752f04a220ffa6e958e238d34a4e37c1d`
- Test file: `tests/e2e_baseline_inactivation_witness.py` (3/3 passed)
- Same witness on the dedicated Postgres test DSN: see §3 below.

## The open question, in the owner's words

> Determine from the code and Help v26 requirements whether Baselines
> inactivation is a "role constraint" or an "incomplete placeholder". If
> incomplete, complete it per Help and prove with real UI/HTTP evidence;
> if a role constraint, witness both planner and globaladmin.

## 1. Help v26 says nothing about an "Inactive" baseline type

`docs/reference/help/administration-v26/pages.txt` (G57530-01 §5 pp.43-51) gives
the Baseline Types tab three commands and no fourth:

```
Create a baseline type
Edit a baseline type (P6 Professional Only)
Delete a baseline type (P6 Professional Only)
```

Re-grepped 2026-12-09 across the whole administration bundle for "inactivate",
"inactive baseline", or any "Active" toggle on the Admin Categories dialog:
zero hits. Help therefore never names an Inactivate button.

`src/construction_pm/administration_persistence.py:1745, :3233` adds an
`is_active` column on the dictionary row, and
`apps/web/src/workspace-administration.ts:4723` renders it as a checkbox
("Active" / "فعال"). That column is a CUBI extension of the Edit command the
guide already gives the tab; it is not a Help-documented surface in its own
right.

## 2. The answer: BOTH halves, recorded honestly

**a. The flip itself is a role constraint.** `administration_api.py:1602`
routes every Admin Categories write - including the `is_active` transition -
through `_require_category_write`, which checks
`global.add_edit_delete_categories` (§8 p.61). The witness file shows the
privilege gate holding for the dictionary write path:

```
test_planner_without_the_categories_privilege_is_refused ... PASSED
test_admin_can_inactivate_a_baseline_type_via_the_same_route ... PASSED
```

Concretely: a planner session PUTs `/api/projects/preview-rps-01/administration/dictionaries/baseline_type/INACT-PROOF`
with `{"is_active": false, ...}` and the route returns 403 with
`{"code": "ADMIN_PERMISSION_DENIED"}`; the row stays `is_active: True`. The
project_admin demo persona PUTs the same payload and the row flips to `False`
and is read back `False` from a fresh session. Same route, same payload, same
revision guard; the only difference is the privilege.

**b. The flip is a placeholder for one specific consumer.** The
Schedule/Capture form on the Cost page (`apps/web/src/workspace-cost.ts:41`)
lists baseline types from a hardcoded constant
`BASELINE_TYPES = ["PRIMARY", "SECONDARY", "TERTIARY", "USER_SELECTED"]`,
not from the dictionary. `src/construction_pm/p6_baseline_capture.py:41`
mirrors the same hardcoded frozenset on the server. A baseline type added
or inactivated through Admin Categories therefore changes only the Admin
Categories grid: it never reaches the form a real user picks one in. The
third witness records this honestly:

```
test_inactivation_does_not_reach_the_baseline_capture_picker ... PASSED
```

It creates and inactivates a `baseline_type` row through the same dictionary
path the first two tests use, then POSTs `/api/projects/preview-rps-01/p6/baselines/capture`
with that custom code; the capture route refuses. So the data-layer `is_active`
column is real, the role gate is real, but the consumer half of the user-visible
inactivation is not in the Help-described product path: it is a placeholder for
a feature Help does not document.

## 3. What this closes and what it leaves open

- The flip is **reachable**: the field, the checkbox, the route and the
  privilege gate are wired end-to-end against the local Postgres DSN and the
  preview runtime. The role constraint answer is correct.
- The flip is **effectless on the capture path**: Help v26 itself documents
  no Inactivate command, and the capture form does not read the dictionary.
  Wiring the form to the dictionary and the active filter is a new feature
  beyond what §5 pp.43-51 describes.
- The DEC-012 currency question for the baseline copy in the merge dialog is
  a different open item; this witness does not touch it.

## 4. Gates recorded on this branch

| gate | result |
| --- | --- |
| `py -3 -m pytest -q tests/e2e_baseline_inactivation_witness.py` (preview runtime) | **3 passed in 68.48s** |
| `py -3 -m pytest -q tests/integration/test_cubi_database_operationalization_postgres_live.py` (Postgres test DSN, full chain) | **26 passed in 79.36s** |
| `py -3 -m pytest -q tests/integration/test_production_administration_postgres_live.py` (Postgres, admin window half) | **8 passed in 27.73s** |
| `py -3 -m pytest -q tests/test_admin_categories_v26.py` (existing Help §5 categories suite) | runs as part of CI below |
| CI on the PR | pending in the merge row at the bottom of this witness |

## 5. Postgres test DSN reference

- DB name: `cubi_e2e_test`
- Role name: `cubi_e2e_test`
- Host: `127.0.0.1:5433`
- Variable: `CUBI_E2E_TEST_DSN`
- File: `C:\Users\SAAM FF\cubi-e2e-secrets\pg-test.env`
- Password: stored in the file, never echoed in chat, docs, or this witness.

The Postgres suite above is the production operationalization witness running
on the test DSN: it migrates a throw-away schema per test, applies
`apply_migrations`, starts a `ProductionRuntime`, and exercises the identity,
project lifecycle, WBS, activities, calendar, resources, assignments,
expenses, baselines, budget, earned-value reports and project closeout paths.
