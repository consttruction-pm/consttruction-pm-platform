# ADM-005d - the notebook refusal names the Help v26 profile option its subject costs

Unit: ADM-005d, line 3 (Help audit and coverage matrix). Product movement: the administration notebook's write
gate attributes its refusal to a security-profile option, and the workspace's notebook copy prints that option in
both locales. Register entry: D-726. Matrix: the ADM-005 row's item (3) closes; the row keeps `WIRED_WRITE` for its
one remaining named reason.

## The gap, in the words the ledger used

D-724 discharged ADM-005's CI-witness residual and left exactly one more: *privilege granularity*. The gate checked
`Permission.PROJECT_WRITE` while its own docstring named the WBS and EPS record privileges, so the tab's refusal read
"Your profile cannot write notebook entries on this project's records." and stopped. One coarse grant was answering
four printed sentences - and CUBI already says which option its own surface costs elsewhere
(`workspace-administration.ts:3877`, "Your profile does not include Add/Edit/Delete Security Profiles (p. 63)."), so
the notebook was the odd one out.

## Authority, quoted from the archived corpus

`docs/reference/help/engineering-v26/pages.txt`, ch. 14 "Security Profile Definitions", printed pp. 165-166 of 187,
split on newlines only:

| line | option | the sentence that decides the attribution |
| --- | --- | --- |
| :26513-26516 | Add/Edit/Delete WBS Except Costs/Financials | "create, modify, and remove WBS hierarchy nodes and other WBS level data including notebook entries, earned value settings, milestones, and dates." |
| :26523-26525 | Add/Edit/Delete EPS Except Costs/Financials | "create, modify, and remove EPS hierarchy nodes, edit EPS notebook, and edit all EPS-related data except financial information." |
| :26549-26551 | Add/Edit Activities Except Relationships | "create and modify all activity information in projects, except activity relationships" |
| :26368-26370 | Edit Project Details Except Costs/Financials | "edit fields in General, Dates, Defaults, Resources, and Settings tabs in Project Details." - the notebook is not enumerated |

The catalogue already holds these as keys, with the notebook in their shipped summaries:
`src/construction_pm/security_privileges.py:818-824` ("…WBS data such as notebook entries…", p. 71), `:836-841`
("…and the EPS notebook…", p. 71), `:860-866` (activities, p. 72), `:595-600` (the project-details tab list, p. 68).

Rule 3 applies once, and is named where it lives: Help does not say which option owns a notebook entry attached to
the project itself. The project-details option's tab enumeration excludes the notebook, and the WBS sentence is the
only line in the list that attaches notebook entries to a non-EPS record level, so `project` follows `wbs`. The
table says so in a comment and a test pins the equality.

## What moved

- `src/construction_pm/administration_application.py` - `AdministrationAuthorizationError` takes an optional
  `privilege`; `NOTEBOOK_SUBJECT_PRIVILEGES` (:72-83) maps each of the four notebook subject kinds to a catalogue key;
  `_check` accepts the attribution without consulting it for the decision; `_require_notebook_writer` (:661-696)
  supplies it from the subject kind; `modify_notebook_note` and `delete_notebook_note` read the row for its kind
  before the gate, which is the booked precedence change; `error_dto` (:1734-1747) publishes the option under
  `detail` - the one payload key the route forwards, because `_admin_reply`
  (`src/construction_pm/http/project_lifecycle_routes.py:7722-7743`) rebuilds the envelope from `code`, `category`
  and `detail` alone.
- `apps/web/src/workspace-activity-details.ts` - `notebookRefusalPrivilege` (:961) reads the option off
  `error.details` (`apps/web/src/client.ts:17,257` carry it), and the exported `notebookFailureText` (:977) appends
  "The security-profile option that covers it is X." / «گزینهٔ نمایهٔ امنیتی که همین را پوشش می‌دهد X است.» for
  `ADMIN_PERMISSION_DENIED` only. Three call sites (:2620, :2641, :2857) pass the field.
- `tests/test_admin_notebook_subject_privilege_v26.py` (new, five legs) and two appended legs in
  `apps/web/src/workspace-activity-details.test.ts`.

## Gates, as run on this tree

Two merges of main sit in this branch's head: `2f8765b93` over `d40175af2` (HS-027 #2844) and `6c78f3d2e` over
`0d76b4858` (ADM-005 #2842). Every figure below was re-measured after the second merge; the pins came from main
unchanged, because this unit books no ledger row and cites no CI run.

- `py -3 -X utf8 -m pytest tests/test_admin_notebook_subject_privilege_v26.py tests/test_admin_notebook_notes_v26.py -q`
  -> `8 passed in 126.80s (0:02:06)`. Every leg drives the real route over `open_preview_runtime` through a WSGI
  environment built exactly as the browser sends one, so the gate, the DTO, the route envelope and the store are
  measured together rather than the service alone.
- `cd apps/web && npx tsc -p tsconfig.test.json --noEmit` -> exit 0; `npx tsx --test src/workspace-activity-details.test.ts`
  -> `tests 42`, `pass 42`, `fail 0` in 19,522 ms, including "the notebook write refusal names the security-profile
  option it costs" (both locales) and "the option reaches the copy only from the gate that carries one" (shape
  handling, revision-conflict copy unchanged, unknown code falls through verbatim).
- `node docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs` -> GREEN: `register=140 rows, line-5 verified=32
  partial=1 zero-scenario=0`, which are its merge parent's counts (#2844 and #2842 moved them, not this unit). With
  `LINE5_CENSUS_CONTROL=1` on the same tree -> `CONTROL PASS: all 8 planted falsifications were refused`.
- `py -3 -X utf8 -m pytest tests/test_admin_categories_v26_wire.py tests/test_admin_privilege_v26_wire.py
  tests/test_administration_api.py -q` -> `23 passed in 365.91s (0:06:05)`. This is the slice that pins the refusal
  envelope itself, so it is the one that would catch an attribution the route drops on the floor.
- `py -3 -X utf8 -m pytest tests/test_*booking*.py tests/test_register_evidence_citations.py
  tests/test_register_run_claim_gate.py -q` -> `49 passed in 126.52s (0:02:06)`; bare `register-run-claims.mjs` ->
  `14 claims, 0 rows refusing`,
  `register 140 rows, 133 citations, 129 distinct runs, 40 rows cite no run, 0 cited runs absent from the map`,
  `evidence 42 non-CI rows, 0 relocate, 20 resolve as written, 0 cite a directory, 22 phrase-only against a baseline
  of 22, 0 unresolvable, 0 ambiguous`. D-726 cites no CI run, so the pin map needed no fetch on this tree.

## Why there is no witness leg here

The carriage rule this line keeps is "the frames have to come from the product that lands", and it binds when a
documented walk's booked scenarios could change. Nothing this unit ships is asserted by a browser harness: the
notebook harnesses (`apps/web/e2e/*.mjs`) assert refusal codes, and the only notebook text pinned in the harness
layer is the tab's four subject columns (`apps/web/e2e/harness-selectors.test.mjs:2000-2002`), which this unit's
table matches key for key against `administration_persistence.NOTEBOOK_ENTITY_KINDS` - a match the Python suite
asserts directly. The census therefore reads the same counts on this tree as on its merge parent, and a dispatch
would re-measure a surface whose booked cells did not move.

## What this does not claim

- It does not make the grant finer. A profile holding `PROJECT_WRITE` can still write a notebook on any subject, and
  a profile that lacks it still cannot - the option name is advice attached to a refusal, not a second gate. D-724's
  measurement of the coarse grant stands, and ADM-005's row keeps its booking.
- It does not claim the operator-visible sentence was rendered in Chromium. The copy is pinned at the exported seam
  by the TS suite; the refusal path is pinned over HTTP by the Python suite; the seam between them is `client.ts`'s
  `details`, which is existing shipped plumbing rather than something this unit added.
- It does not claim Help enumerates a project-subject option. That reading is the named inference above, and if the
  owner prefers a different one the table, its comment and the pinning test are the three places to change.
- It does not claim the other administration surfaces are coarse. Several already name their own option; this unit
  left their envelopes byte-identical and tested that they stayed so.
