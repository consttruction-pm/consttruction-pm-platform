# Scenario Service Decision Register (Line 2)

Owner: Line 2 (`feat/line2-scenario-2026-12-07`). Purpose: record the decisions the
Scenario Service had to make where **official Help G57535-02 (v26) is silent**, so
that no behaviour in `scenario_api.py`, `scenario_diff.py`, `scenario_merge.py` or the
transaction fix in `relationship_master_repository.py` is mistaken for a documented
product rule.

Authority: `docs/reference/help/engineering-v26/` (printed page numbers decided by
the `Page N of M` footer, per the corpus rule). The single-author audit matrix is not
edited here and is not affected by this file.

Status vocabulary: **CLOSED** = decided and implemented; **OPEN** = decided
provisionally, the product behaviour is not claimed to match a Help rule;
**BLOCKED** = cannot be implemented in this repository as it stands.

Nothing in this register is VERIFIED unless the linked test file was actually run.
Test evidence at the time of writing (serial local runs, 2026-12-08):
`tests/test_scenario_http_routes.py` (11 passed) and the family
`tests/test_scenario_merge.py` + `tests/test_scenario_service.py` +
`tests/test_scenario_postgres_runs.py` together with it (84 passed total). The
earlier serial runs of 2026-12-07 that pinned DEC-001..009 remain on record:
`tests/test_scenario_service.py` (34), `tests/test_scenario_diff.py` (34),
`tests/test_scenario_postgres_runs.py` (4), `tests/test_preview_platform_owner_writes.py`
(5), the P3 merge set (33) and the transaction-fix regression set (96 + 74).
The PostgreSQL parity set that needs a live server is proven in CI, not locally: the
P4 handoff for this line ran the full matrix green on real PostgreSQL
(PR #2287, squash commit `9c947991a`, CI run 47933563030, Python 3.11/3.12/3.13).
The client half (`apps/web/src/scenario-api.ts`,
`apps/web/src/scenario-merge-dialog.ts` and their tests: 17 tests) passes inside the
web suite run of 2026-12-08 (1601 + 16 tests, `tsc` clean). The full backend suite
was deliberately not run while Line 3 works on WS-010; the scoped families above are
the evidence cited here.
Refreshed for DEC-013 on 2026-12-09, on a tree that carries current `main`:
`tests/test_scenario_http_routes.py` 12 passed, `tests/test_scenario_service.py`
39 passed, and the four-file scenario family 120 passed / 0 failed. The browser
half of DEC-013 is scenario **S7** of `apps/web/e2e/projects-scenario-e2e.mjs`; its
numbers and screenshots are recorded in `docs/audit/fix-log-scenario.md`.
Also refreshed on 2026-12-09 for DEC-011: the two colocated client test files are
**18 tests, 18 passed / 0 failed** (the "17 tests" above is the pre-SC-03 count), and
the probe contract is `cubi-scenario-register-mount.v4`, whose scenarios **S4b** and
**S8** drive the dialog's controls and its Prior-to-merging baseline copy in the page
rather than only through the pure functions; the contract is **v5** from SC-09 onward, and
its **S9** is listed below.
Refreshed again the same day for DEC-008: the contract is
`cubi-scenario-register-mount.v5`, whose **S9** is the first witness that the
no-second-merge refusal is *readable* in the page and not only correct over HTTP.

Refreshed on 2026-12-10 for DEC-017: the contract is
`cubi-scenario-register-mount.v7` from SC-11 onward, and the client evidence for the Display menu
and the print pass is **34 tests, 34 passed / 0 failed** (`scenario-difference-report.test.ts` plus
`scenario-merge-dialog.test.ts`) on the head that merges `origin/main` = `6ce5e8c65`, with CI's own
`test (3.11)` 13m21s, `test (3.12)` 13m0s, `test (3.13)` 11m10s, four typecheck legs and the `web`
leg green on the same combined head (merged as `437a46e29`). Re-measured after `origin/main` was merged
in again for SC-16 (`294dba37d`), the same two files still answer **34 tests / 34 pass / 0 fail**, which
is the number DEC-017's witness block quotes. The page-level witness for the preview
surface (probe **S13**/**S14**) is queued behind this host's resource gate and is recorded in the
fix log when it runs, not before.
Refreshed on 2026-12-31 for the journey itself: the contract is `cubi-scenario-register-mount.v9` from
SC-44 onward. The sentence above was stale the moment its own day ended — DEC-017's block below records the
S13/S14 walk as **executed**, on `fb60749c1` — and what SC-44 measured is that the harness had meanwhile become
unable to finish at all: SC-41's `001d260ac` put Help p.24's Delete on every register row on 2026-12-22 without
re-walking this probe, so **S1** and **S3** were structurally red and the journey aborted on its first leg before
either difference-report scenario ran. v9 re-states those two legs on the shipped menu — every item's command,
text, disabled state and reason named, nothing relaxed — and walks **21 pass / 0 fail** on a clean tree at
`93f3cbf10` (0 exceptions, 0 console errors, 0 unexpected API failures, 2 expected refusals, `dirty 0`,
`capturedAt=2026-12-30T21:12:05.008Z`), re-measuring S13's seven Display commands and S14's paper, collapsed-node
note, merge marks, HTML write and single print pass on the current tree. The failing message, the instrument gate
and both scenario records are in the SC-44 row of `docs/audit/fix-log-scenario.md`; DEC-017's `v7` numbers stand
as the artifact they were, and this paragraph is the only thing that moved in them.

---

## DEC-001 — does a schedule write raise `project_revision`?

**Question.** `scenario_diff.py` binds a difference run to a `(project, revision)`
pair on each side, per CMP-01 §4. To say *why* a source-only row exists (Help p.113
of 187 gives two causes: "deleted from the reflection" or "added to the source
project after the reflection was created"), the engine would have to know whether the
source moved after the copy.

**Help evidence.** The Reflection chapter (printed p.19-24 of 61, corpus lines
15347-15700) does not use the word "revision" at all — zero matches. Across the whole
v26 engineering corpus "revision" appears seven times only, and none of them is a
system-maintained project counter: a project-template form field ("Revision: The
revision of the project", printed p.119 of 187), document/work-product "revision
date" columns, and the word "revision" inside an example activity-step list (printed
p.65 of 68). **Help v26 therefore has no explicit rule about an auto-incrementing
project revision, and none is implemented here.**

**Repository evidence.** `src/construction_pm/preview/storage.py` increments only
`settings_revision`, at three sites: metadata update (line 897), status change
(line 986), checkout/in (line 1071). No schedule repository touches
`preview_project.revision`. Confirmed by execution: creating a reflection and then
editing its activities leaves both projects at the revision the copy started from
(`tests/test_scenario_service.py::test_reflection_edit_never_touches_the_source`, and
`tests/test_scenario_diff.py::test_a_record_added_to_the_source_afterwards_is_not_in_reflection`,
which pins `provenance.source_moved_after_reflection is False` after a real source
write).

**Decision (OPEN, provisional).** Do not invent a counter. The pinned
`source_revision` in `scenario_reflection` stays what it provably is — the snapshot
the copy was taken from — and is reported as such. Because drift cannot be observed,
a *Not in Reflection* row states **both** documented causes and cites p.113 instead of
choosing one, and `provenance.source_moved_after_reflection` is emitted as the narrow
signal it really is (set only by metadata/status writes). Making schedule writes bump
`project_revision` would be a cross-cutting change to every project store for a rule
the Help does not state, and is out of Line 2 scope.

**What would settle it.** A canonical-database or product statement that a project
revision increments on data change, or an explicit decision to introduce a
change-counter column owned by the project store. Until then the merged wording is the
non-misleading form, and CMP-01 §29's "say what you did not compare" is satisfied by
`coverage.not_compared` plus the row note.

---

## DEC-002 — the reflection's own name and default cost account

**Question.** Help p.112 says project changes appear in their own banding. Two
columns always differ on a freshly created reflection for reasons that are not user
edits.

**Decision (CLOSED).**
- `name` is excluded from the Project band: the service derives
  `<source> - Reflection N` at creation, so reporting it would make every clean
  reflection look edited, and a merge that honoured it would rename the source
  project. Pinned by
  `tests/test_scenario_diff.py::test_the_derived_reflection_name_is_not_reported_as_a_change`.
- `default_cost_account_id` is excluded and the reflection is created with an empty
  one (`scenario_api.py`, comment at the create call): cost accounts belong to the
  source project's hierarchy and the lifecycle service rejects a reference the new
  project does not own. Every other Project Summary column **is** copied at creation,
  so a Project-band difference is a real edit.
- `status` (source `active` vs reflection `what_if`) and the checkout columns are
  excluded as identity, not content.

---

## DEC-003 — deleting a reflection after a merge

**Question.** Help's merge dialog offers "Delete the current reflection project" and
"Replace the current reflection project with the source project" as two radio answers
of the *After merging* group (dialog reference, printed p.113-114 of 187; the same
three answers — Keep / Delete / Replace — appear in the chapter's procedure, printed
p.21-22 of 61).

**Decision (CLOSED, 2026-12-20: Replace under DEC-021, Delete under DEC-023).** The
project store now has a delete path: `PreviewProjectRepository.delete_for_user` walks the
live SQLite schema and removes every project-scoped row for the project (with deferred
foreign keys), and `PostgresProjectRepository.delete_for_user` performs the equivalent
schema-discovered deletion in dependency order; `ProjectLifecycleService.delete_project`
requires project-admin authority, refuses shared reference projects, and refuses
compositions whose repository has no delete path. `after_merging = "delete"` therefore runs
inside the merge transaction after the source writes and removes the merged reflection
project from the register with its schedule, baseline, mapping, field, layout and scenario
rows (the append-only merge journal survives as the audit record); a failed delete rolls the
source writes back. `after_merging = "replace"` refreshes the same reflection in place and
reopens the link (DEC-021).

Where the decision becomes visible: the dialog's Keep, Delete and Replace radios are all
reachable (`apps/web/src/scenario-merge-dialog.ts`), and the legacy
`delete_reflection`/`replace_reflection` flags are refused with
`SCENARIO_OPTION_UNSUPPORTED` pointing at the `after_merging` radio values. Over HTTP a
composition that cannot delete refuses `after_merging = "delete"` with the same code and
the DEC-023 reason.

---

## DEC-004 — ".xer backup of the source project" before merging

**Question.** Help p.113 lets the user create a rollback baseline copy and/or an .xer
backup inside the merge dialog ("Prior to merging: Create a copy of source project (x)
as a baseline" with the `-Bx` name, and "Create a backup file (.xer)" with a desktop
location chooser).

**Decision (CLOSED, updated 2026-12-20 under DEC-022).** The baseline half is
available: the baseline surface (`p6_baseline`, `p6_baseline_activity`,
`p6_baseline_role_assignment`) is already wired into reflection creation and a
pre-merge baseline copy is a normal capture, reached from the dialog through the
`baseline_copy` merge option (preview reports `requested`/`would_create`/`name`, the
apply reports `created`; pinned by `tests/test_scenario_http_routes.py`). The .xer half
is now implemented rather than refused: `scenario_xer_backup.build_xer_backup` assembles
`PROJECT`, `PROJWBS`, `WBSMILESTONE`, `TASK` and `TASKPRED` rows from the source project's
stores and encodes them with the repository's `P6XerCodec`, so the merge option
`xer_backup: true` returns a real `.xer` document (`name`, `sha256`, `bytes`, `content`)
on apply and a name/count prediction on preview; the dialog's checkbox is live and the
browser downloads the document when the merge completes. The desktop location chooser is
replaced by the browser's own download prompt. The document round-trips through
`P6XerCodec`; applying it back to a project remains the separate XER import path and is not
claimed as a new restore engine here (DEC-022).

---

## DEC-005 — duplicate records and merge selectability

**Question.** Help p.113 lists "Duplicate Record" as a status, and p.25 states that
duplicates are not resolved automatically by a merge (and that resources will not be
updated for a duplicate activity id).

**Decision (CLOSED).** The engine never picks a winner: `_unique_by` keeps one
deterministic row per identity for value comparison and an additional
*Duplicate Record* row is emitted for the collision. CMP-01 §5's richer vocabulary
rides on the row as `classification` (`added`/`removed`/`changed`/`moved`/`renamed`/
`ambiguous`), so the grid keeps exactly Help's four statuses. A duplicate row, and any
row without an activity (Project band), has `merge_selectable = false`; the activity
selection default is every changed activity, per Help p.20 ("all check boxes are
selected by default").

**Witnessed in the page, and made reachable, by SC-10 (2026-12-09).** The claim was engine-level
until two things were true: a relationship collision had to exist to show, and the preview grid had
to be capable of showing it. It was not. `ScenarioMergeService._grid` emitted one line per *field
detail*, and every whole-record row -- *Added*, *Not in Reflection*, *Duplicate Record*, the three
statuses p.113 of 187 names besides *Updated* -- is built by `scenario_diff` with no fields at all,
so those rows could never reach the dialog: an offline run of the real stack reported a plan that
created `A900` and refused a duplicate while the grid carried a single `Updated` line. `_grid` now
gives a field-less row one line of its own (`_record_detail`), with the record's title placed in the
before/after columns by the status, and a row that carries fields but hides them all (p.24 scheduling
dates, DEC-009) still produces nothing.

The collision itself still has to be staged, because `activity_master`'s primary key is
`(tenant_id, project_id, activity_id)` and the activities branch cannot be reached through the
product at all; `relationship_master` is keyed by `relationship_id` while the diff's identity is
`(predecessor, successor, type)`, which is exactly the case Help p.25 describes.
`apps/web/e2e/stage-duplicate-relationship.py` writes that second row through
`SQLiteRelationshipMasterRepository.save`, and probe contract `cubi-scenario-register-mount.v6`'s
**S10** then measures, in the real page: one `Duplicate Record` row in the relationships grid,
`merge_selectable: false`, `marked: false`, `will_apply: false`, `operation: ""`,
`classification: "ambiguous"`, its title on both sides of the before/after pair; the plan listing it
under `not_applied` with "a Duplicate Record is not resolved automatically by a merge"; an `Added` row
for the staged relationship itself with `operation: "relationship.create"`; the plan marking no band
the grid fails to offer; and a dialog whose status cell reads `Duplicate Record (not applied)` over an
empty Merge cell, because `renderGridBody` offers a checkbox only for a `merge_selectable` row
(`apps/web/src/scenario-merge-dialog.ts:408-417`). A real *Select All* click leaves marks that never
carry the collision's identity. The same render call used to anchor the box to the group's *first*
row, so a refusal could swallow the box of a writable row beneath it; the box now belongs to each
activity's first merge-selectable row (`carriesCheckBox`), and contract v6's **S11**/**S12** show the
consequence in the page rather than in prose: an *Added* activity created over `POST /p6/activities`
arrives with a live ticked box and is read back from the source project after the merge, a
*Not in Reflection* relationship arrives with `relationship.delete` behind it and really leaves the
source, and a *Not in Reflection* activity arrives with `will_apply: false`, the manual-deletion
sentence, and the activity still present in the source afterwards.

**Measured rough edge, kept.** The collision's `entity_id` is built with `scenario_diff._display`
of the relationship type, and `RelationshipType` is a plain `(str, Enum)` mixin, so the published
identity reads `A100~A110~RelationshipType.FS`. Nothing on screen shows it (the grid renders
`title`, "A100 -> A110"), and the same string keys `plan.not_applied`, so it is an API-level
spelling rather than a user-visible defect; it is recorded here instead of being reformatted
silently.

---

## DEC-006 — "project superuser" and "opened in Exclusive mode" in the unified model

**Question.** The merge procedure says "You will also need superuser access to the
source project" (printed p.21 of 61) and the FAQ disables *Merge Reflection Changes*
when "You do not have super user privileges to both the source project and the
reflection", plus two state conditions: "The source project has been checked out" and
"The reflection project has been opened in Exclusive mode by another user" (printed
p.25 of 61).

**Decision (CLOSED for the permission half, OPEN for the mode half).**

- A project superuser is expressed as `Permission.PROJECT_ADMIN` granted on **both**
  scopes through the unified Engineering model (`RoleBasedAuthorizationPolicy`), because
  `project_admin` is the role that carries every project permission in
  `security_privileges.py` and no separate "superuser" privilege exists in this
  repository. `global_admin` expands to `{"planner", "project_admin"}` through
  `effective_project_roles()`, so the platform owner is never narrowed (Invariant 1) —
  pinned by `tests/test_scenario_merge.py::test_the_platform_owner_may_merge_a_reflection_they_do_not_author`
  and the refusal path by `...::test_a_planner_without_project_superuser_is_refused`
  (which also asserts the `scenario.merge.refused` audit event, not just the error).
- The checkout gate keeps Help's asymmetry: **any** lease on the source blocks the merge,
  including the actor's own (p.25 states the condition without a qualifier), while the
  reflection blocks only when the holder is another user (p.25 says "by another user").
  Pinned by `...::test_a_checked_out_source_blocks_the_merge_even_for_its_holder` and
  `...::test_a_reflection_held_by_another_user_blocks_and_the_actors_own_does_not`.
- **Disclosed gap:** this repository models an open project only as
  `ProjectCheckoutLease` (checkout in/put). There is no state that corresponds to
  "opened in Read mode" versus "opened in Exclusive mode" by another user, so the lease
  is the closest observable proxy and nothing finer is claimed. Refusing on a lease the
  actor holds on the reflection is therefore *not* the documented Exclusive-mode rule;
  it is the nearest thing this stack can see.

**What would settle it.** A product or canonical-database statement mapping the P6
Professional open modes (Read / Exclusive / Shared) onto a stored state, so the gate can
name the mode instead of the lease.

---

## DEC-007 — a merge removes logic links but never the listed record kinds

**Question.** Help p.113 (printed p.113 of 187) lists what a merge does not remove from
the source project when the item is missing from the reflection: activities, WBS
elements, milestones and the other named elements — "you will have to manually delete
them from the source project". Logic links are not in that list, and the Help never says
what happens to a relationship the reflection removed.

**Decision (OPEN, provisional).** A *Not in Reflection* row in a protected domain is
reported in `manual_deletion_required` with the p.113 sentence as its reason and is
**not** applied; a *Not in Reflection* relationship row **is** applied as a delete,
because the what-if's logic is the point of the reflection and the Help's protected list
does not name it. Every such removal carries a warning that names DEC-001 — the engine
cannot distinguish "deleted from the reflection" from "added to the source after the
copy" — and points at the Prior-to-merging baseline as the reversible path.

Pinned by `tests/test_scenario_merge.py::test_an_activity_deleted_in_the_reflection_survives_in_the_source`,
`...::test_a_relationship_removed_in_the_reflection_is_removed_from_the_source`, and
`...::test_a_marked_band_holding_only_a_protected_deletion_is_refused` (a merge that can
only report manual deletions is refused with `SCENARIO_NOTHING_TO_APPLY` rather than
reported as a success).

**What would settle it.** A statement that source-side relationships added after the
reflection was created survive a merge. Until then the removal is disclosed instead of
silently applied, and a merge with the baseline option marked is the documented
mitigation.

---

## DEC-008 — one atomic apply, a journal row for both outcomes, no second merge

**Question.** What happens when a merge write fails part-way through, and what happens
when the user merges the same reflection again?

**Help evidence.** p.25 answers a failed merge with "the system responds with a message
that the merge process failed, creating the prmReflectionMerge.log file in the temporary
directory, and notifying of log file's location"; nowhere does the corpus describe a
partially merged source project. Nothing in the Reflection chapter describes merging the
same reflection twice.

**Decision (CLOSED for this repository).** Every record write of one merge, plus the
link-status change, runs inside a single `TransactionManager.transaction()`
(`SQLiteTransactionManager`: `BEGIN IMMEDIATE` outer, `SAVEPOINT` nested). On failure the
transaction is rolled back and an append-only `scenario_merge` journal row with
`outcome = "failed"` is written **outside** it — that row is the merge log — before the
error surfaces as `SCENARIO_MERGE_APPLY_FAILED` with `source_changed: false`. A merge of
a link already `SCENARIO_MERGED` is refused (`SCENARIO_ALREADY_MERGED`) rather than
re-derived, so the journal stays the record of what was applied instead of being
overwritten by a second interpretation. All-or-nothing is the closest implementable
reading of the Help wording, not a documented rule.

**Disclosed deviation (verified 2026-12-09, not fixed here).** Help's failure answer names
a file — `prmReflectionMerge.log` written to the temporary directory, whose location the
message announces. This repository has no such writer: `scenario_merge.py` opens no
temporary file (no `tempfile`, no `gettempdir`, no `.log` writer), so the durable record of
an attempt is the append-only `scenario_merge` journal row, reachable through
`GET /api/projects/<id>/scenario/merge/history`, and the refusal message names the code
instead of a path. The behaviour is Help-*equivalent* in what it guarantees (nothing
half-applied, the attempt recorded, the user told where to look) but it is not Help-*literal*
in the artifact. Inventing a `.log` file to match the sentence would add a second, weaker
copy of the same truth, so the deviation is recorded rather than papered over.

**The refusal is now readable, not just correct (SC-09, 2026-12-09).** The second-merge
refusal was pinned over HTTP (`tests/test_scenario_http_routes.py`) long before anything
showed what a user sees, and what they saw was the bare code: `ClientError`
(`apps/web/src/client.ts`) carries `code`, `retryable`, `message_key`, `available_actions`
and `details` but **no `message`**, so the sentence the route writes never arrives, and
`_already_merged` puts `status`/`merged_at`/`merged_by` in its detail without a `reason`.
`refusalNotice` in `apps/web/src/scenario-merge-dialog.ts` closes that gap in the dialog's
existing `*Reason(locale)` convention: the stable code stays in front (it is what the
journal, the audit event and the tests name) and a localized sentence follows, falling back
to the server's own `detail.reason` for codes this line does not own. Scenario **S9** of
the v5 probe witnesses it in Chromium and proves the "nothing was written" half by
comparison rather than by wording — the source activity's duration, the merge journal and
the baseline list are identical before and after the refused preview, and no dialog opens.

**Repository defect found while pinning this (fixed here, in line with the activity
repository).** `SQLiteRelationshipMasterRepository.save`/`delete` called
`self.connection.commit()` unconditionally, which ended the *caller's* transaction: a
merge that wrote an activity and then a relationship committed the activity mid-way, so a
later failure left the source half-changed — and the next savepoint release died with
`sqlite3.OperationalError: no such savepoint`. Both methods now capture
`was_in_transaction` on entry and only commit or roll back when the caller did not open
the transaction, exactly as `SQLiteActivityMasterRepository` already does. A single-write
caller sees identical behaviour (it still commits); `tests/test_relationship_master_repository.py`,
`tests/test_p6_relationship_api.py` and `tests/test_project_checkout.py` (96 passed with
the scenario suites) pin that no existing caller depended on the old commit. The atomic
outcome itself is pinned by
`tests/test_scenario_merge.py::test_a_failed_write_leaves_no_partial_change_and_journals_the_attempt`.

**What the page said about the refusal (SC-09, 2026-12-09).** The refusal was always
correct over HTTP and always silent on screen. `_scenario_error` in
`http/scenario_routes.py` writes `{code, message_key, message, detail}`, but
`ClientError` in `apps/web/src/client.ts` keeps `code`, `retryable`, `message_key`,
`available_actions` and `details` — there is no `message` field, so the server's sentence
could not reach the browser, and `_already_merged` sends no `reason` in its detail either.
The register therefore answered *Preview Changes failed (SCENARIO_ALREADY_MERGED)*, a bare
code. `refusalNotice` in `apps/web/src/scenario-merge-dialog.ts` now keys the codes this
line owns to a localized sentence in the same `*Reason(locale)` convention as the dialog's
other disclosures, keeps the stable code in front of the sentence, and falls back to the
server's own `detail.reason` for a code it does not own. **S9** of the v5 probe witnesses
the whole claim in Chromium: the refused preview opens no dialog, the notice carries both
the code and the sentence, and the source activity's duration, the merge journal and the
baseline list are identical before and after the attempt — so "Nothing was written" is
measured, not asserted in prose.

---

## DEC-009 — hidden scheduling date fields are applied and named

**Question.** p.25 states "Scheduling related date fields are not shown in the preview
but may be updated upon merging changes". "May" is not "must", and the user cannot see
the values being merged.

**Decision (CLOSED, with a transparency addition).** The merge applies them: the value in
the reflection is the value the user edited, and refusing to write it would silently
discard a real edit from the only surface that can carry it. Because the grid hides the
change, the merge does not — each applied field is listed in `scheduling_fields_applied`
(e.g. `A100.planned_finish`), repeated in the journal detail, and called out in
`warnings` with the p.25 sentence. Pinned by
`tests/test_scenario_merge.py::test_scheduling_dates_hidden_from_the_grid_are_applied_and_recorded`.

Identity is the other half of the same question: a changed **Activity ID** cannot be an
update, because the id is the match key. Help p.21 answers it directly — the source then
holds "two activities, A1000 and A1005, which are identical except for the Activity ID" —
so the merge creates the reflection's id and leaves the old source record for manual
deletion. Pinned by `...::test_a_renamed_activity_id_becomes_a_new_source_record`.

---

## DEC-010 — what transport carries the scenario surfaces

**Question.** Help G57535-02 describes Reflection as a desktop command set (Projects
view context menus, p.19-24 of 61; the *Preview Changes to Project* dialog,
p.112-114 of 187). It never names a transport. What carries the journey in this
repository — and is that a documented rule or a local choice?

**Help evidence.** The word "HTTP" has **zero matches** across the whole v26
engineering corpus (`docs/reference/help/engineering-v26/pages.txt`, re-grepped
2026-12-08); the Reflection chapter speaks only of commands and dialogs. **Help v26
therefore states no transport rule; the choice below is a repository decision, not a
Help reading.**

**Decision (CLOSED for this repository).** The scenario surfaces ride the product's
existing authenticated HTTP layer, exactly like the rest of the workspace: one
middleware (`src/construction_pm/http/scenario_routes.py`) serves
`/api/projects/{id}/scenario` (the stored link, p.24-25's visibility rule: the Create
Reflection conditions are printed on p.24, the Merge Reflection ones on p.25),
`.../scenario/reflections` (the source-scoped Create/List of p.19-20, POST answered
201) and `.../scenario/merge[/preview|/history]` (the dialog of p.21-22/p.112-114).
The middleware is mounted inside the *deployed* preview composition
(`preview/runtime.py`, ahead of the app it wraps) and every session goes through the
same lifecycle identity path as the rest of the product; the stable error codes are
mapped to HTTP statuses in one table so a client never guesses from message text
(`_STATUS_BY_CODE`, with the product's no-existence-leak 403 for
`PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`, matching `project_lifecycle_routes.py`).
Evidence: `tests/test_scenario_http_routes.py` drives every route through
`open_preview_runtime`'s real composition (11 passed, 2026-12-08), including 401 for
no/invalid cookie, 403 for the planner, and the 201/409/400 create paths.

---

## DEC-011 — how much of the dialog's UI is wired, and what remains

**Question.** Help gives the dialog a concrete contract (pp.112-114): group changes by
Activity (default) or Subject Area; the four grid columns plus the Merge check box on
activity rows only; Select All / Clear All; the Prior-to-merging baseline copy and
.xer box; the After-merging Keep/Delete/Replace radio group; Merge Changes; the
Display: Reflection Differences menu. How far is this line's wiring, and where is the
boundary drawn honestly?

**Decision (CLOSED — server half, dialog contract, and page mounting).**

- **Server half (CLOSED).** The routes above answer the whole contract: the grid rows
  carry Help's own columns and statuses (`_grid` in `scenario_merge.py`, cited to
  printed p.112-113), the selection default marks every mergeable activity (p.21),
  and the refusals are by name (DEC-003/DEC-004).
- **Dialog contract (CLOSED).** `apps/web/src/scenario-api.ts` shape-checks every
  response before a caller sees it; `apps/web/src/scenario-merge-dialog.ts` implements
  the state machine with pure functions — group-by switch, per-activity marking,
  Select/Clear All, the baseline answer, the `[A-Z]{3}` currency override (DEC-012),
  Merge Changes disabled while nothing is marked (mirroring the server's
  `SCENARIO_SELECTION_EMPTY`), and the after-merging radio group. That last pair moved after
  this unit was first measured: the .xer box and the Delete/Replace radios were disabled and
  carried their DEC-003/DEC-004 refusal reasons in both UI languages, and SC-39, SC-40 and SC-38
  made all three live (`xer_backup`, `after_merging: "delete"`, `after_merging: "replace"`), so
  the dialog now sends the answer rather than explaining why it cannot. Evidence: the two
  colocated test files, 18 tests (`npx tsx --test src/scenario-merge-dialog.test.ts
  src/scenario-api.test.ts` → **18 passed / 0 failed** on the 2026-12-09 merged tree),
  inside the web suite (**1849 + 16 passed, `tsc` clean**).
- **Page mounting (CLOSED, 2026-12-09).** `apps/web/src/main.ts` owns the single
  `ScenarioClient` and mounts `mountScenarioMergeDialog` from the Projects-register row
  menu that `apps/web/src/workspace-view.ts` supplies through the `project-row` context
  kind and `projectRowMenuItems`; `ProjectBootstrap.refreshProjects()` re-reads the
  session register so the new What-If row appears without navigation. That is exactly
  the mounting surface Help describes (printed p.19-24), and it is witnessed in a real
  Chromium over the managed preview runtime, not only in unit tests:
  `apps/web/e2e/projects-scenario-e2e.mjs`, contract `cubi-scenario-register-mount.v5`
  — S1 the source row's **Create Reflection**, S2/S2b the reflection row in the register
  and made genuinely different through the live `PATCH …/p6/activities/…` route, S3 the
  What-If row's **Preview Changes to Project**, S4 the dialog opened over the server grid,
  S4b the controls behaving in the page (default marks every mergeable activity, Clear All
  → Merge Changes disabled, Select All → enabled again, an individual mark moving the
  Merge state, the Activity/Subject-Area switch changing the grid keys while preserving the
  marks, and the Display pair rendering Help's own "Display: Reflection Differences"),
  S5 Merge Changes applied to the source, S6/S7 the shared/personal classification, and S8 the
  **baseline copy the dialog promises actually landing in the source project**: the box arrives
  unticked and enabled, a real click survives the dialog's re-render, the apply closes the
  dialog, and `GET /api/projects/preview-rps-01/p6/baselines` afterwards lists exactly one new
  baseline named `<source> - B<number>` with id `B<number>`, `baseline_type: "USER_SELECTED"`
  and notes citing the reflection it guards (G57535-02 p.22), and S9 the refusal of a
  second merge on that same merged reflection: the row menu opens no dialog, the register's
  own notice line carries `SCENARIO_ALREADY_MERGED` *and* its sentence, and the source
  activity's duration, the merge journal and the baseline list are identical before and
  after the attempt.
  Evidence: `docs/workspace/evidence/scenario-register-mount-2026-12-08/` (contract
  `cubi-scenario-register-mount.v5`, re-run at `gitHead bacbd6b97` after main was merged in,
  11 pass records, 0 exceptions, 0 console errors).
- **What DEC-011 does not claim.** The command bar / toolbar / menu surfaces belong to
  the command bar line (`docs/audit/fix-log-commandbar.md`), and the deployed-Preview
  walkthrough is the open SC-06 row in `docs/audit/fix-log-scenario.md`; the mounting
  closure above is the register journey on the managed runtime.

---

## DEC-012 — the baseline's currency

**Question.** Help p.113's *Prior to merging* baseline copy says nothing about money:
no currency field, no currency rule. Yet the baseline surface stores amounts that need
one (`p6_baseline_role_assignment.currency`). Where does the currency come from, and
may the user override it?

**Help evidence.** The Reflection chapter (printed p.19-24 of 61) has **zero matches**
for "currency" (re-grepped 2026-12-08); the dialog reference's baseline block
(printed p.113 of 187) names only the copy and the .xer file. **Help v26 states no
currency rule; what follows is a repository decision.**

**Decision (OPEN, provisional).** The capture takes the currency from the source
project's own cost rows and refuses `BASELINE_CAPTURE_CURRENCY_REQUIRED` when they
carry none — the capture boundary's documented rule — rather than guessing a default.
The dialog may pass an explicit `baseline_currency` override, validated as a
three-letter uppercase ISO-4217-style code (`_CURRENCY_CODE` in `scenario_merge.py`;
anything else is `SCENARIO_OPTION_INVALID` with the expectation named). The merge
never invents a currency: no source cost rows and no override is a 409 refusal the
user can act on, not a silent default. Evidence over HTTP:
`tests/test_scenario_http_routes.py::test_the_dialogs_currency_option_reaches_the_preview_and_a_refused_capture_is_409`
(echo on preview, lowercase rejected 400, missing-rows apply refused 409 with no
baseline, no journal entry and no source write), and on the client:
`apps/web/src/scenario-merge-dialog.test.ts` (the override accepts only the
three-letter form; DEC-012 in the test name).

**What would settle it.** A product or canonical-database statement about the
baseline's currency — either that it inherits the source project's cost currency
(the current provisional reading) or that a currency choice belongs in the dialog.
Until then the refusal-with-reason is the honest form.

---

## DEC-013 — a shared reference project is not a reflection source

**Question.** The Projects register lists the session's own builds and the tenant's
shared reference builds in one table. What happens when the *source* of Create
Reflection is one of those shared builds — may a user copy another team's read-only
reference project into a what-if and merge into it?

**Help evidence.** The Reflection chapter (printed p.19-24 of 61, engineering-v26 pdf
pages 281-287) has **zero matches** for "reference" or "read-only" (re-grepped
2026-12-09 through `tools/help_pdf_lookup.py`). Help describes the reflection as a copy
of the planner's own build that later merges back, and never contemplates a shared
source. **Help v26 states no rule for this case; what follows is a repository
decision.** The deciding fact is the merge half of the feature: a reflection exists to
apply its differences to a project someone owns, and a shared reference build is the
canonical data other teams read. Allowing it would turn a read-only reference into a
write target two steps away.

**Decision.** A shared reference project is never reflected, and the refusal is about
the data's nature, not a missing grant:

- One read model decides what "shared" means. `GET /api/shared-projects` answers from
  the `cubi_reference_project` registry (both `preview/storage.py` and
  `postgres_project_lifecycle.py` pin the DAM identity `CUBI-DAM-001`), and both doors
  consult it: `projectRowMenuItems` disables the row's Create Reflection when the id is
  absent from the personal list and present in the shared one, and
  `ScenarioService.create_reflection` refuses the same set through
  `list_shared_reference_projects`. A project-id pattern is never the test: the seeded
  `CUBI-REF-001..003` bundle projects stay personal and stay reflectable.
- The service answers `SCENARIO_SHARED_REFERENCE_READ_ONLY`, which routes to **403**
  (`_STATUS_BY_CODE`), with `detail.source_project_id` naming the source. That closes
  the DEC-010 rule from the other side: a surface can no longer be more permissive
  than the service, and a caller that bypasses the menu hears the sentence the menu
  shows (`main.ts` renders the same text in both UI languages).
- The gate is read before any write, so a refused create leaves no half-created
  reflection project, no source link, and no `-R1` row in the register.
- The merge side needs no second gate: `scenario_merge.py` resolves the project it
  writes from the stored link (`record.source_project_id`, line 350), never from a
  caller-supplied target, so a shared build can only be reached through the create
  this decision closes.
- No grant on that project unlocks it. Per CUBI-ARCH-ROLE-001/D-44 the answer is a
  capability refusal rather than a role denial: the planner, the project administrator
  and the enterprise persona all receive the same code, and the message never names a
  permission.
- **Invariant 1 is untouched.** `global_admin` / the platform owner bypasses the gate,
  because the owner's reach is not capped by a data-classification rule; the exemption
  is checked against the session's roles and account type, not against a demo persona.

**Evidence.** `tests/test_scenario_service.py` (five tests: the shared build is listed
apart and absent from the personal list, the create refuses with the code and writes
nothing, project authority does not unlock it, the global administrator still reflects
it, a personal build stays reflectable beside it) and
`tests/test_scenario_http_routes.py::test_a_shared_reference_source_is_refused_with_the_read_only_code`
(403 + envelope + empty list for two roles, 201 for the owner). The staging recipe both
tests share is the product's own path — `PreviewStore.insert_project` plus
`SQLiteReferenceJournal.prepare/register_reference/commit` — not hand-written rows, and
membership rows are deleted so a grant cannot be the explanation. Browser witness:
`apps/web/e2e/projects-scenario-e2e.mjs` scenario **S7**, staged through
`apps/web/e2e/stage-shared-reference.py` into the probe's own temporary database,
asserting the badged row, the disabled menu item with its reason, that a forced click on
that disabled control changes nothing, and the service's 403 over the same session
cookie (evidence contract `cubi-scenario-register-mount.v2`).

**What would settle it.** A product statement about shared reference builds: either
that they are strictly canonical and never reflected (the reading here, which keeps the
merge path pointed at owned data), or that a read-only *copy* of one is allowed — in
which case the register needs a distinct command for it, not the existing Create
Reflection, and the 403 becomes a different code with its own reason.

---

## DEC-014 — the register's scenario menu is the merge service's own answer, not a second opinion

**Question.** Help G57535-02 prints the conditions a row's right-click must respect —
Create Reflection hidden for a group band node or a multi-selection and disabled without
access to create projects within the EPS node (printed **p.24** of 61, corpus lines
15651-15658), Merge Reflection into Source Project hidden for five row shapes and
disabled for three (printed **p.25**, corpus lines 15671-15687). It never says *which
layer* evaluates them. Should the web client derive the state from the row data it
already has, or ask the service?

**Help evidence.** The FAQ states conditions, not architecture: "The right click option is
hidden when any of the following is true" and "The right click option is disabled when any
of the following is true" (p.24/p.25). The three disable reasons on p.25 are the *same*
facts the merge itself refuses on (p.21's superuser requirement, the checkout, the
exclusive open), which means a client-side copy would be a second implementation of a
guard that already exists. **Help v26 states no rule about which layer decides; what
follows is a repository decision.**

**Decision (CLOSED — one authority, read-only, widening forbidden).**

- `ScenarioService.menu_state()` in `src/construction_pm/scenario_merge.py` is the only
  place a scenario menu state is computed. It reports the merge service's *own*
  predicates — `_superuser_missing` (the guard `_require_superuser_on_both` raises
  with), the checkout holders, the stored link's status — instead of a paraphrase of them,
  so a menu and the merge it previews cannot disagree. Contract
  `cubi-scenario-menu-state.v1`, carried over HTTP by `GET
  /api/projects/{id}/scenario/menu-state` (DEC-010's transport).
- **The read is an observation.** The route is GET-only, the service writes nothing on
  this path, and the tests assert `stack.audit.events == []` after a hidden, a blocked and
  an enabled read. Opening a right-click never journals a refusal, because a refusal the
  user never attempted is not an event.
- **The client may be stale, never wider.** `apps/web/src/main.ts` prefetches the answer
  per row and `projectRowMenuItems` in `apps/web/src/workspace-view.ts` renders from that
  payload only; it can hide or disable an entry, and it can never add one the service did
  not confirm. After an apply the row's answer is re-read, so the merged reflection's merge
  entry goes disabled without a page reload.
- **Unobservable clauses stay visible.** `menu_state` returns `divergences`:
  the band-node and multi-selection hides (`MENU_HIDE_GROUP_BAND_NODE`,
  `MENU_HIDE_MULTI_PROJECT_SELECTION`, listed on both pages, cited `pp.24-25`), the EPS-node
  create scope (`MENU_CREATE_EPS_NODE_SCOPE`, p.24) and the exclusive open
  (`MENU_DISABLE_EXCLUSIVE_OPEN`, p.25), each with its clause text and the DEC that explains
  why CUBI has no state for it. A rule that cannot be implemented is accounted for, not
  dropped.
- **Reasons come from the same table as the dialog's notices.** The disabled entry's sentence
  and the refused merge's sentence are produced from one code-keyed table
  (`refusalReasons` in `apps/web/src/scenario-merge-dialog.ts`), in both interface languages,
  prefixed with the stable code (DEC-008).
- **A menu already open is not repainted under the pointer (settled 2026-12-21).** PR #2393 carried a
  third fix alongside the two that landed as SC-42: a late `cubi-scenario-menu-state.v1` answer
  refreshing the open row menu (`refreshContextMenuItems` in
  `apps/web/src/workspace-context-menu.ts`). It was reviewed and left out. G57535-02 says nothing about
  a menu that mutates while the pointer rests on it, and this line's own probe states the opposite
  contract: "the menu open at the moment of a change shows the answer the page already had and the
  next open shows the answer the service just gave. That is the product's own stated contract"
  (`apps/web/e2e/projects-scenario-menu-state-e2e.mjs`, contract note). The portal keeps no per-item
  subscription today (`let active` holds one `ActiveMenu` and `openContextMenu` begins with
  `close(false)`), so live repaint would be new behavior rather than restored behavior, and new
  behavior needs a Help clause. The row stays as shipped: **the answer is taken when the menu opens.**

**Evidence.** `tests/test_scenario_merge.py` (the menu-state family, including
`test_menu_state_disables_the_merge_entry_for_the_authority_rules_p25_names`,
`test_menu_state_hides_the_merge_entry_for_the_row_shapes_p25_names` and
`test_menu_state_names_the_help_rules_this_product_cannot_observe`, which now asserts the
printed page per divergence code) and
`tests/test_scenario_http_routes.py::test_the_menu_state_route_agrees_with_what_the_routes_actually_do`
("The menu may never be more permissive than the merge itself", checked against the write
each claim predicts rather than against a second copy of the rule). Client half:
`npx tsx --test src/scenario-merge-dialog.test.ts
src/scenario-api.test.ts` — **25 tests, 25 passed / 0 failed** at `677b76c8e` (17 dialog,
8 api). The browser witness is its own probe,
`apps/web/e2e/projects-scenario-menu-state-e2e.mjs` (contract
`cubi-scenario-register-menu-state.v1`, P1 route-vs-DOM agreement, P2 the created
reflection's row, P3 a real checkout through `POST /api/projects/{id}/checkout`, P4 the
merged row, P5 the shared reference). Written 2026-12-11, this sentence pointed at pass
counts the SC-12 row did not have: that row said in terms that the witness had **no
executed pass record**. It has one now, and the sentence names it instead of gesturing at
a folder — Actions run `50708393265`, harness `projects-scenario-menu-state-e2e.mjs`,
`verdict=GREEN scenarios=5 pass=5 fail=0`, `testedCodeSha=2527aed38`, recorded in
`docs/audit/fix-log-scenario.md` under the SC-12 follow-up of 2026-12-21.

**What would settle it.** A product statement that the menu may be computed locally from
row state. If that is the intended design, this read becomes an optimisation the client
may skip — and the no-widening rule above is the only thing keeping the two surfaces in
agreement, so it would need its own guard instead.

---

## DEC-015 — the register's Source Project column is answered by the scenario service; the Columns ▸ Customize dialog is not this line's surface

**Status: DOCUMENTED DIVERGENCE — Option A is the recorded path, with witness (Line 2, 2026-12-10).**
The owner's ruling of 2026-12-10 retires the wait: Help v26 is the authority, and where Help is not
explicit the divergence is *recorded* rather than left BLOCKED for a decision nobody is holding. This
row does not retire the clause — the visibility half stays a documented debt, stated below with its
cost — but it stops presenting an open question to the owner. Both readings stay costed here because
the rejection of Option B is a measurement, not a preference:

- **Option A — the column stays always-present and the dialog is another line's work.** Nothing further
  lands in this unit; p.24's procedure (15636-15641) stays unexecutable for a real user, and the row in
  the audit matrix (Line 3's file, not edited by this line) keeps its open status until the
  command-bar line lists `Source Project` in *Customize*. Cost: zero additional code here, one permanent documentation debt, and the visibility
  half of the clause is covered by no test.
- **Option B — Line 2 also implements the Customize entry for this one field.** Cost: it crosses the
  DEC-011 ownership boundary into the column-editor surface (`apps/web/src/workspace-view.ts` plus the
  view-preference storage its dialog reads/writes and their tests), needs a per-user column preference
  that does not exist yet, and collides with the command-bar line's files — so it is a second unit with
  a coordinated single PR, not an amendment to this one. It also makes this column's visibility a
  special case of a dialog that has no other scenario field in it.

This line has implemented only the value half (the batch read and the read-only cell). The visibility
half is recorded as divergent, not as absent by accident, and the measurement below is what that
recording rests on.

**Witness (measured on `c1c5e5b57`, 2026-12-10).**

| check | result |
| --- | --- |
| Projects register header | `apps/web/src/workspace-view.ts:4072-4073` — one fixed `<thead>`, **9 `<th>` cells**, derived from no stored preference; the only place a row carries the link is `workspace-view.ts:4017`, as `<code data-project-source-link=…>` (an element, not an input, which is how p.24's "this field is read-only" is honoured) |
| what the Columns dialog actually edits | `apps/web/src/main.ts:4933` opens `openP6ColumnsDialog` with `state.p6FieldRegistry` and reads its catalog through `loadLayoutCatalog(…, "activity")`; the registry read is `src/construction_pm/backend_p0/workspace_read_provider.py:322` → `list_fields(scope, registry_version, "Activity")` |
| is `source_project` a registry field? | `grep -c "source_project" src/construction_pm/p6_field_registry_repository.py` → **0**; the field registry is per-project/revision but its subject areas are the activity table's |
| the value half that *is* pinned | `tests/test_scenario_source_links.py` — 8 column tests (`:57`, `:82`, `:109`, `:126`, `:143`, `:167`, `:192`, `:213`) over the batch route, plus the browser witness `apps/web/e2e/projects-scenario-menu-state-e2e.mjs` and the p.24 row of `docs/audit/fix-log-scenario.md` |
| consequence, stated plainly | p.24's procedure (15636-15641) is **not executable in CUBI**: there is no project-register column chooser to move the field into, and the field cannot be hidden either. The visible outcome the FAQ promises is served, the route to it is not. |

Option B stays rejected for the recorded reason, not because nobody priced it: it enters the
column-editor surface (DEC-011), needs a per-user project-register preference that does not exist, and
collides with the command-bar line's files, which this line does not edit.

**Question.** Help G57535-02 (printed **p.24** of 61, corpus lines 15633-15643) answers
"Can I view the link in the reflection to the source project?" with a five-step procedure whose
payload sentence is: "Click OK. The system responds by displaying the name of the Project ID in the
Source Project field of reflection projects. Note that this field is read-only." Two surfaces are
involved: the dialog that decides which fields the register shows, and the register that shows the
value. Which one does Line 2 own?

**Help evidence.** The procedure routes the *visibility* through the View menu — "From the View menu,
select Columns, then select Customize" (15636), "In the General section of the Available Options
column, select Source Project and click to move the Source Project field into the Selected Options
column" (15638-15639), "Use the ... buttons to move the field's position" (15641) — and the *value*
through the row (15642-15643). The same FAQ adds the two facts that govern the value: several
reflections may point at one source (15645-15646), and "What happens to the reflection when I delete
the source project? A. The link is deleted from the source project field in the reflection."
(15648-15649).

**Decision.**

- **The value is this line's.** `ScenarioService.source_links()` answers a page of rows from
  `ScenarioRepository.list_for_tenant()` — the repository `require_reflection()` consults when a
  merge resolves its source — so there is one authority for the link (DEC-014) and no new store
  method was invented for a column. `GET /api/scenario/source-links` is a read: it audits nothing,
  accepts no write, and returns the stored link verbatim.
- **The field is read-only in the strict sense.** `apps/web/src/workspace-view.ts` renders it as a
  `<code>` label (`data-project-source-link`), never a control, and `workspace-view.test.ts` asserts
  that no `input`/`select`/`button`/`textarea`/`contenteditable` appears inside the cell. A row the
  service did not name renders an empty field (`data-project-source-link-empty`), so a stale or
  missing read can remove the value but can never supply one.
- **The visibility dialog is a DOCUMENTED DIVERGENCE.** Per **DEC-011**, the command bar, toolbar and
  menu surfaces — including *View ▸ Columns ▸ Customize* with its Available/Selected Options lists
  and its field-ordering buttons (15636-15641) — belong to the command-bar line, not here. This unit
  therefore ships the column **always present** in the Projects register's fixed table and records
  the divergence as *column visibility is not user-customisable yet*: no user can move or hide the
  field, and no per-user column preference is stored.
- **Deleting the source** is now a real lifecycle operation (DEC-023): `ProjectLifecycleService.delete_project`
  removes the source and the `scenario_reflection` rows that named it as their source, so the
  surviving reflection is an ordinary project whose Source Project field is empty through the
  same `source_links` read (`unlinked`, not `orphaned`). The append-only `scenario_merge` journal
  is preserved as the audit record. A link whose source vanished without that operation still
  answers `orphaned` and empties the cell.

**Evidence.** `tests/test_scenario_source_links.py` — **10 passed / 0 failed** at `5a44d9a55`,
including `test_the_column_answers_a_whole_page_from_one_store_read`,
`test_the_column_is_one_batched_read_per_tenant_not_one_per_row` (one tenant read for a four-row
page), `test_the_column_never_names_a_source_the_merge_would_not_resolve`,
`test_a_row_the_session_cannot_read_gets_no_answer`, `test_a_link_that_crosses_tenants_is_not_served`,
`test_deleting_the_source_project_empties_the_field`,
`test_reading_the_column_writes_nothing_and_audits_nothing`.
Route half: `tests/test_scenario_http_routes.py -k source_links` — **6 passed / 0 failed** (14
deselected), including
`test_the_source_links_route_applies_the_row_authority_to_the_page` (the page never answers a row the
per-row read refuses, checked for a member and for an outsider) and
`test_the_source_links_route_is_read_only` (POST → 405, and an invented sibling path is not owned).
Client half: `npx tsx --test src/scenario-api.test.ts src/workspace-view.test.ts` — **148 passed / 0
failed** (10 api, 138 view) with `npx tsc --noEmit` clean at the same head.

**What would settle it.** A product statement that the Projects register's columns are user-variant.
That moves the divergence out of this unit and into the columns surface, and this line's answer
shrinks to the batch route plus a column id the dialog can list.

**Page witness (SC-42, 2026-12-21).** The column's value half is now witnessed the way an operator
sees it, in the served preview, by scenario **S17** of `apps/web/e2e/projects-scenario-e2e.mjs`
(contract `cubi-scenario-register-mount.v8`): a reflection created through the real row menu in the
same document — no reload, proven by a window marker set before the create and read after the paint —
following p.20's procedure through whichever fork it takes, so on this journey the create is carried
past the Copy Baselines dialog that SC-36's helper drives, because S8 left a real baseline in that
source by then. The new row
carries the source's Project ID in the cell, at the index the register's own header names, as a
`<code>` label with no editor in it, and that label survives a double-click unchanged. Every row that
names a source is a What-If row, the ordinary rows show the empty field, and the painted cell is
compared against both routes that answer it: the batch read the column prefetches and the per-row
read the dialog uses. The notice carry-over is read in the page as well as in the unit test: after the
column lands, the create's own success sentence is still the same sentence, still inside the register,
beside at least two filled cells. Landing that witness required two product repairs, both pinned at unit speed in
`apps/web/src/workspace-view.test.ts`: `refreshProjectRegister` resolves the render record through the
`#workspace` host its caller's repaint actually belongs to — `renderMainWorkspace` keys the record by
the node it paints into, so the async column read that lands after the paint used to find no record and
return silently, which is why the cell only filled on a page reload — and the same repaint now carries
the register's live operation notice across its `outerHTML` swap, so the sentence that names what the
create or the merge just did is still on screen when the column arrives. The visibility half of the
FAQ procedure stays the documented divergence above.

---

## DEC-016 — p.24's Contributor module note has no module to gate against (DOCUMENTED DIVERGENCE), and the reflection's OBS is the source's own assignment

**Status: DOCUMENTED DIVERGENCE — Option A is the recorded path, with witness (Line 2, 2026-12-10).**
The owner's ruling of 2026-12-10 retires the wait. Help v26 states no rule about which module keys an
installation has — the row's own evidence paragraph says so — so this is the case the ruling names:
where Help is not explicit, the divergence is recorded with a witness rather than held open. Both
readings stay costed, and the enforcement half is not a claim: the pin test deliberately fails the
moment a Contributor module appears, so the clause has to be re-read instead of quietly dropped.

- **Option A — record the clause as unobservable.** Keep `MODULE_KEYS == ("engineering", "enterprise")`
  pinned and the divergence BLOCKED in the matrix. Cost: no code, no migration, but p.24's Contributor
  sentence remains enforced only indirectly by the membership and privilege gates, and the audit matrix
  carries an open row for it.
- **Option B — add a Contributor module and enforce the sentence.** Cost: `MODULES` is the account's
  right-to-enter-an-environment list, so a new key changes login-time entitlements for every existing
  tenant, needs a data migration for stored module lists, and puts a scenario clause into the security
  surface that this line does not own; the WBS/activity restriction would then also need its own gates
  and tests outside `scenario/*`. That is a security change with an owner decision and a review in front
  of it, not a scenario unit.

Line 2 implemented the OBS half (the reflection inherits the source's `obs_id`) and recorded the
Contributor half as unobservable.

**Witness (measured on `c1c5e5b57`, 2026-12-10).** `construction_pm.security_privileges.MODULES`
(`security_privileges.py:1036`) defines exactly `engineering` and `enterprise`, `MODULE_KEYS` is
derived from it at `:1055`, and the pin at `tests/test_scenario_source_links.py:274-277` —
`test_the_contributor_module_note_has_no_module_to_gate_yet`, defined at `:258` — asserts that derived
inventory, so
adding a Contributor module without reading p.24's sentence (corpus 15624-15629, printed under the
`Page 24 of 61` footer at 15665) fails the suite. The OBS half has its own pin at
`tests/test_scenario_source_links.py:224`
(`test_the_reflection_is_created_assigned_to_the_sources_obs`). Every WBS/activity write a reflection
makes is governed by the gates the product does have (`privilege_gates.py`), which is what the
sentence's *effect* reduces to in CUBI today.

**Question.** The same printed page carries two sentences that name surfaces outside the scenario
journey: "Regardless of security privilege settings, users with Contributor module access (assigned
using P6) can not add, delete, or edit WBS elements and they can not add or delete activities or
delete resource assignments." (corpus lines 15624-15629) and the create-procedure bullet "Create the
Reflection project, assigning it to the appropriate OBS." (15621). Does CUBI enforce the first, and
what is "the appropriate OBS" for a copy?

**Help evidence.** Both sentences are printed on p.24 (footer at corpus line 15665), inside the
reflection FAQ's lead-in, and neither names a CUBI object. **Help v26 states no rule about which
module keys an installation has; what follows is a repository decision grounded in the code.**

**Decision.**

- **Contributor module access — DOCUMENTED DIVERGENCE.** CUBI's module inventory is the account's
  right to enter an environment: `construction_pm.security_privileges.MODULES` defines exactly
  `engineering` and `enterprise`, and `MODULE_KEYS` is derived from it. There is no Contributor
  module, so the sentence's precondition cannot be evaluated, and the restriction it states is
  enforced today only through the gates the product does have — project membership and the privilege
  matrix (`privilege_gates.py`), which already govern every WBS/activity write a reflection makes.
  This register records the clause as unobservable-rather-than-unimplemented, and
  `tests/test_scenario_source_links.py::test_the_contributor_module_note_has_no_module_to_gate_yet`
  pins `MODULE_KEYS == ("engineering", "enterprise")` so that adding a Contributor module fails the
  suite and forces p.24's sentence to be read again instead of quietly going unenforced.
- **The appropriate OBS is the source's own assignment.** `ProjectSummary.obs_id` is a validated node
  (`normalize_obs_id` and `obs_node_exists` in `application/project_lifecycle.py`), and
  `create_reflection` passes `obs_id=source.obs_id` through `create_project` rather than writing the
  column afterwards, so the reflection is assigned to an OBS the tenant actually has and the node
  check still applies. CUBI asks the user for no OBS during Create Reflection — the Help's own create
  dialog (p.19-20) has no OBS field — so inheriting the source is the only assignment the documented
  flow can mean. `test_the_reflection_is_created_assigned_to_the_sources_obs` proves it against a real
  `p6_obs_node` row and the stored project record.

**Evidence.** `tests/test_scenario_source_links.py` (the OBS and Contributor cases named above) and
`tests/test_scenario_service.py::test_copied_records_keep_every_schedule_field` for the copy itself.
Pass counts are as recorded in DEC-015's evidence block, all at head `5a44d9a55`.

**What would settle it.** An enterprise module list that includes a Contributor (or Team Member)
module key. Then p.24's sentence becomes enforceable per module, this divergence closes, and the pin
test turns into a real gate on the WBS and activity routes.

## DEC-017 — the Print Preview dialog pages a sheet the application never paginates (DOCUMENTED DIVERGENCE)

**Status: DOCUMENTED DIVERGENCE — Option A is the recorded path, with witness (Line 2, 2026-12-10).**
The owner's ruling of 2026-12-10 retires the wait. p.114 lists the reference dialog's controls;
it states no rule that a continuous sheet breaks — Help is describing a pager, not requiring one —
so this is the case the ruling names: the divergence is recorded with a witness rather than held
BLOCKED. SC-11 ships the Print Preview surface with the controls that act on something in this code
base and leaves the six page-stepping controls out, said out loud in the surface itself. Both
readings stay costed, because the rejection of Option B is a measurement and not a preference:

- **Option A — keep the continuous sheet.** The preview carries print, output to an HTML file,
  magnify/reduce and close. Cost: nothing beyond this register row and the sentence already written in
  the module header; the audit matrix keeps an open clause for p.114's paging buttons.
- **Option B — add page stepping.** Cost: the reference text conditions those buttons on "if multiple
  pages are printed horizontally/vertically", and page breaks here are the browser's — there is no
  page breaker to step, so a pager has to invent one (a viewport-height scroller plus a computed page
  count) that the browser may contradict when the sheet is actually printed. Roughly a page-break
  calculator, its tests, and a preview that can disagree with its own printout.

**Question.** Does CUBI reproduce p.114's paging controls as a simulated breaker, or is the continuous
sheet the product's answer?

**Help evidence.** "Display: Reflection Differences: Displays a menu that permits you to perform the
following operations: copy, select all, find, find next, print preview. expand all, and collapse all."
(corpus lines 33859-33860, sheet footer `Page 113 of 187` at 33896) and the Print Preview dialog box
control list (33905-33956, sheet footer `Page 114 of 187` at 33964), which names first page, next page
to the left, next page to the right, previous page back, next page forward, last page, magnify, reduce,
Help and Close next to print and output-to-HTML.

**Decision.** Option A, recorded: the preview ships the controls that change something and the sheet
they act on. `renderPreviewSurface`
(`apps/web/src/scenario-difference-report.ts:658-678`, measured on this head — the row quoted
`:657-676` until now, and this sweep corrected its own line reference the same way it corrected the
citations) carries the four actions plus the percentage readout; `scenario-merge-dialog.ts:957` prints
through the frame's own `view.print()`, which hands the default-printer, paper-size and orientation
choices to the browser dialog the user already has (p.20's step 6).

**Consequence.** p.114's six paging controls and its Help button stay unimplemented, stated in the
module header, in the preview surface's own note, and in the SC-11 row of
`docs/audit/fix-log-scenario.md` rather than covered by dead markup. Line 3's audit matrix keeps the
clause as its own row — that file is Line 3's to edit, and this row is the answer Line 2 records
for it, which is what closes the owner-ruling half of it.

**Witness (measured on the combined head `294dba37d`, 2026-12-10).**

| check | result |
| --- | --- |
| what the preview bar offers | `apps/web/src/scenario-difference-report.ts:658` `renderPreviewSurface`, buttons at `:667-673` — print, output to an HTML file, magnify, reduce, close — plus the percentage readout at `:671`; every control in the bar changes something |
| is the gap stated to the user? | `previewNote` at `:448-452`, in both locales: "The sheet below is continuous: the browser breaks it into pages in its own print dialog, and the paper is the one Page Setup sets. The reference dialog's page-by-page buttons belong to a pager this application does not have, so they are not offered here." |
| is there a pager to step? | `grep -in -e "first page" -e "last page" -e "next page" -e "previous page" apps/web/src/scenario-difference-report.ts apps/web/src/scenario-merge-dialog.ts` → **0 hits**; the module carries no page model, so a stepping control has nothing to move |
| where pagination actually lives | the report document's own `@page` rule — `reportPageCss` at `:475`, read back by `pageSetupFromDocument` at `:519` — printed through the frame: `apps/web/src/scenario-merge-dialog.ts:957` `view.print()`. Paper and orientation are the browser dialog's, which is p.20 step 6's own surface |
| what is pinned | `apps/web/src/scenario-difference-report.test.ts:283` (file name, document, controls and the named gap in one assertion) and `:299` (magnify/reduce cannot be clicked out of a usable range); the two scenario client files measure **34 tests / 34 pass / 0 fail** on this head |

Option B stays rejected for that recorded reason: a breaker would have to invent page geometry the
browser may contradict at print time — a preview that disagrees with its own printout — and it would
add dead controls to a bar whose every button is live. What the sheet's paging *would* need is a
page-break model owned by the print surface, which is a Line-3-scale change, not a scenario one.

**Page-level witness (executed).** The same controls were exercised in the browser by probe scenarios
**S13/S14** of `apps/web/e2e/projects-scenario-e2e.mjs` on contract `cubi-scenario-register-mount.v7`, on
`fb60749c1` after `npm run build`: probe exit 0, **16 pass records** (S1, S2, S2b, S3, S4, S4b, S5, S8, S9, S10, S11, S12, S13, S14, S6, S7),
0 fail, 0 exceptions, 0 console errors, captured 2026-12-10T19:22:18.154Z. S14's own record is the one DEC-017
is about: on `preview-rps-01-R6` it closes the band `A100`, opens the preview, and
reads the document inside the frame - the paper carries 1 row against 1 row visible
in the grid, the closed node arrives as a node with zero rows and the note "Collapsed node: 1 difference (1 marked for merge) are not printed.",
1 merge mark survives, the HTML command writes 2538 bytes as `difference-report-preview-rps-01-R6-diff-cubi-pr...`,
and the print button reaches the report document's own print pass once on the sheet
`size: A4 landscape; margin: 10mm 10mm 10mm 10mm;` (application rule). No page-stepping control exists to click, which is the divergence
this row records rather than a gap the operator has to discover; the two probe repairs the run itself
demanded are recorded in the SC-11 fix-log row, not hidden by it.


## DEC-018 — p.21's identity-field clause: one of its six fields can add a record, the other five have no reflection surface (DOCUMENTED DIVERGENCE)

**Status: DOCUMENTED DIVERGENCE — recorded with a witness (Line 2, 2026-12-11).** Help lists six fields in one
breath and predicts the same outcome for all of them, but the outcome it describes belongs to the tables those
fields key, not to the activity row. CUBI's Scenario Service compares five domains and hands resources and
costs to their own surfaces, so only the Activity ID case is reproducible by a reflection today. The divergence
is recorded here with the measurement that shows it, and each of the five stays named rather than quietly
dropped.

**Question.** When a reflection changes Project ID, Activity ID, Resource ID, Role ID, Cost Account or
Price/Unit, does the merge add new entries to the source project for all six?

**Help evidence.** "Changes you make to the following fields in a reflection project will result in new entries
being added to the source project when you merge a reflection into the source project: Project ID, Activity ID,
Resource ID, Role ID, Cost Account, and Price/Unit. For example, assume that the source project contains an
activity with an Activity ID of A1000. After creating a reflection, you change the Activity ID from A1000 to
A1005 in the reflection project. Then, when you merge the reflection project into the source project, the
source project now contains two activities, A1000 and A1005, which are identical except for the Activity ID."
(corpus lines 15471-15478, sheet footer `Page 21 of 61` at 15501; the sheet is the 61-page reflections chapter
of G57535-02, so the page number is meaningless without that size.)

**Decision.** Field by field, following where the value is stored:

- **Activity ID — Help's behavior, shipped.** `_ACTIVITY_FIELDS` (`scenario_merge.py:216-218`) is the record's
  own field set *minus* `activity_id`, so a renamed id can never be written as an update; the only path that
  carries it is `activity.create` for a row the source does not have (`:935-953`). A rename therefore leaves
  the original activity in place and adds the new one — p.21's A1000/A1005 result, already witnessed by
  `test_a_renamed_activity_id_becomes_a_new_source_record`.
- **Cost Account — a column, not a record.** `ActivityMaster.cost_account_id` is one comparable column of the
  activity row (`FIELD_LABELS` at `scenario_diff.py:155`, and the activity comparison skips only `name` and
  `wbs_id`), and a column change travels `activity.update`, which rebuilds the *existing* source row
  (`scenario_merge.py:972-983`). The merge applies the new account to the activity the user edited and adds no
  second record. Costing Option B (an added row per changed column) shows why it is not taken: the row already
  exists on both sides, so duplicating it on a column edit would fork the activity the moment a planner
  reclassified costs, and every later difference run would compare two candidates for one id.
- **Resource ID, Role ID, Price/Unit — no reflection surface.** Those fields key assignment and expense rows,
  and `NOT_COMPARED_DOMAINS` (`scenario_diff.py:105-119`) declares resources owned by the resource surface and
  costs owned by the cost surface (CMP-01 §6.5-§6.8). `ActivityMaster` has no column for any of three, so the
  grid can neither offer the edit nor mark it, and the merge has nothing to add. The domains ride on the served
  contract (`result["coverage"]["not_compared"]`) so the silence is stated, not implied.
- **Project ID — the reflection's own identity.** `_PROJECT_VOLUME_FIELDS` (`scenario_diff.py:184-198`) holds
  `project_id` precisely so that a difference there reads as two different projects rather than a change to
  merge, and the project comparison skips that set (`:779`). The source keeps its id.

**Consequence.** p.21's clause is covered for the one field whose record the Scenario Service owns, and the
other five are recorded as divergences with their reason: a column that updates in place, three fields on
domains the service does not read, and one field that is the reflection's identity. `default_cost_account_id`
stays excluded from the project band for the reason already registered, and no existing assertion is relaxed:
the rename test, the marked-band refusal and the duplicate-record handling all keep their witness.

**Witness (measured on `f101773f0`).** `py -3 -m pytest tests/test_scenario_identity_fields.py` returned **5 pass records, 0 failures, 0 errors, 0 skips** in 15.889 s (junit `tests=5 failures=0 errors=0 skipped=0`, timestamp 2026-12-11T05:48:44.538129+03:30), from a clean worktree at that head. The five: `test_a_changed_cost_account_updates_the_source_activity_itself`, `test_the_activity_id_is_not_a_mergeable_field_at_all`, `test_resource_and_cost_rows_are_outside_the_difference_model`, `test_the_source_project_keeps_its_own_identity_after_a_merge`, `test_activity_master_has_no_column_for_the_p21_assignment_fields`. The Cost Account case is the measured half: after the merge the source still holds exactly `A100` and `A110`, with `A100.cost_account_id` carrying the reflection's new value, so no second record was added; the replay of the stored difference run reports the same row set as the live comparison. The branch then took current main `70f4ca32d` as a parent (`a6d7bdc3c`), because those 125 files include 5 server modules that this unit's tests import through the same package. On that combined tree the same file re-ran from a clean worktree: **5 pass records, 0 failures, 0 errors, 0 skips** in 10.727 s (junit `tests=5 failures=0 errors=0 skipped=0`, timestamp 2026-12-11T12:04:34.545540+03:30), and the scenario family whose helpers it borrows (`test_scenario_diff.py`, `test_scenario_merge.py`, `test_scenario_service.py`) ran with it: **127 records, 0 failures, 0 errors, 0 skips** in 24.703 s. Neither run relies on the installed package: with `PYTHONPATH` pointed at this clone the interpreter resolves `construction_pm.privilege_gates` to `C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc20\src\construction_pm\privilege_gates.py` and, measured in the same command, without it the same interpreter resolves the module to `C:\Users\SAAM FF\Documents\GitHub\consttruction-pm-platform\src\construction_pm\privilege_gates.py` — a second clone. None of main's 125 files touches anything this branch touches (intersection 0), so the merge moves no line the five records assert on.

## DEC-019 — the reflection's name: Help's "incremental number appended", the product's " - Reflection N" (DOCUMENTED DIVERGENCE)

**Status: DOCUMENTED DIVERGENCE — recorded with a witness (Line 2, 2026-12-14). BLOCKED on the owner's ruling; both options costed below.** Help promises the source project's name with an incremental number appended to it. The product appends " - Reflection N": the source name survives whole and the distinguishing increment arrives with the word "Reflection" in front of it. The clause's keep-and-append half is shipped and pinned; the exact suffix wording is the product's own choice, and that is what this row costs.

**Question.** When a reflection of "Tower Block A" is created, what name does the new project carry?

**Help evidence.** "The reflection you create will have the same name as the source project with an incremental number appended to it." (corpus 15384-15385, sheet footer `Page 19 of 61` at 15392.) The clause names two things: the source name is kept, and an incremental number is appended. It does not spell a separator, a word, or a format for that increment.

**Decision.** Both readings costed; the owner's ruling decides:

- **Option A — keep " - Reflection N" (what the product ships).** `stored.name` for three creations of Tower Block A reads "Tower Block A - Reflection 1", "Tower Block A - Reflection 2", "Tower Block A - Reflection 3", and the derived identities are `preview-rps-01-R1`, `-R2`, `-R3` from the same increment (`create_reflection`, `scenario_service.py`; pinned by `test_p19s_naming_rule_keeps_the_source_name_and_appends_an_increment` and the earlier `test_names_and_ids_are_derived_and_stay_unique`). Cost: the suffix carries one word the clause never names, so a reader comparing the letter of the sentence to the dialog sees more than the sentence promises.
- **Option B — append the number alone (the literal reading).** "Tower Block A1", "Tower Block A 1" or "Tower Block A (1)" — the clause fixes none of the three, so the literal reading itself has to choose, and the choice is unverifiable against the sheet. Cost: a rename of the naming rule, every fixture and expected name in the scenario family, and a re-derivation decision for the `-R1` identity convention that the e2e probes and the HTTP routes already key on. No operator value has been identified for it, and "never weaken a test" means Option B cannot land without the owner rewriting the pins on purpose.

**Consequence.** The clause is covered on its keep-and-append half by a real three-creation pin, and the suffix wording is a named divergence instead of an unspoken assumption. Until the owner rules, the product's own behaviour is what the pin asserts, the row stays BLOCKED, and neither option is treated as decided.

**Witness (measured on this branch's worktree, base `f6f71a908`).** `PYTHONPATH=src py -3 -m pytest tests/test_scenario_service.py` returned **42 pass records, 0 failures** in 46.05 s from the SC-23 worktree, and `npx tsx --test src/scenario-merge-dialog.test.ts` returned **26 pass records, 0 failures**; both runs are re-verified on the final tree before the merge witness attaches. The three-creation pin asserts the exact name list and the exact identity list quoted under Option A, so both halves of the clause's sentence are load-bearing in CI and not in prose alone.

## DEC-020 — the merge check boxes outside the Activity grouping: Help says unavailable, the product gives every activity a box (DOCUMENTED DIVERGENCE)

**Status: DOCUMENTED DIVERGENCE — recorded with a witness (Line 2, 2026-12-14). BLOCKED on the owner's ruling; both options costed below.** Help's grouping note says two things in one sentence: marking or clearing a box in the Activity grouping has a corresponding effect in the Subject Area grouping, and the check boxes "are not available" there. The product ships the correspondence half and diverges on the availability half: every activity in the group gets its own box under both groupings.

**Question.** In the Subject Area grouping, does the operator get a merge check box per activity?

**Help evidence.** "Marking or clearing an activity check box in the Activity grouping has a corresponding affect in the Subject Area grouping even though the check boxes are not available. Ensure the Activity radio button is marked if you need to understand or change which activities are to be merged." (corpus 15510-15513, sheet footer `Page 22 of 61` at 15554; the "affect" spelling is the sheet's own.)

**Decision.** Both options costed; the owner's ruling decides:

- **Option A — boxes in both groupings (what the product ships).** `carriesCheckBox` offers one box per selectable activity whichever grouping is on the radio button (`scenario-merge-dialog.ts`), pinned by `test_subject-area grouping gives every activity in the group its own box` (SC-10) and carried across groupings by the pin SC-23 adds under the title "p.22's correspondence: a mark made under one grouping carries to the other". Cost: the letter of "the check boxes are not available" is not what the dialog draws, and Help's advice to mark the Activity radio button first reads as conservative rather than necessary.
- **Option B — boxes only in the Activity grouping (the literal reading).** The Subject Area grouping would render its rows without boxes, marks would carry invisibly exactly as the clause describes, and the operator would switch to the Activity grouping to change one. Cost: SC-10's pin is rewritten — which "never weaken a test" forbids without an owner decision on purpose — plus an unavailable state in the render and a loss of the direct fix the product offers today when a planner spots a wrong mark while grouping by subject area.

**Consequence.** The correspondence invariant (one mark state, two orders) is pinned as Help behaviour in both directions, and the availability gap is a named divergence with its cost on both sides. The row stays BLOCKED until the owner rules; the shipped behaviour stays pinned meanwhile, so a merge can never drop a record because a band was displayable but unmarkable.

**Witness (measured on this branch's worktree, base `f6f71a908`).** `npx tsx --test src/scenario-merge-dialog.test.ts` returned **26 pass records, 0 failures** (49.97 s for the file's suite), including the correspondence pin (toggle under `subject_area` reads `["A-2"]` under `activity`, the remark reads `["A-1", "A-2"]` back under `subject_area`, and a clear under either grouping clears the other) and SC-10's box pin unchanged. `npx tsc --noEmit` over `apps/web` is clean, so the dialog's own types carry the mark state as one map keyed by activity id, which is the mechanism the correspondence clause describes.


---

## DEC-021 — "Replace reflection" after merging: an in-place refresh, not a project delete (CLOSED)

**Question.** Help's *After merging* group offers "Replace reflection" (printed p.22-23 of 61;
p.113-114 of 187): "Mark the Replace reflection checkbox if you would like to replace the
reflection with an updated reflection based on the current data in the source project after the
merge", and the Note on p.23 adds "the new reflection will be created with the same baselines
that were in the original reflection". CUBI has no project delete (DEC-003), so a literal
"create a new project and delete the old one" is not available. What is the conservative reading?

**Help evidence.** "Replace reflection (x): Mark this radio button to replace the reflection
with an updated reflection based on the current data in the source project after the merge."
(printed p.114 of 187, corpus 33900-33902) and "If you choose the Replace reflection option, the
new reflection will be created with the same baselines that were in the original reflection."
(printed p.23 of 61, corpus 15561-15562; the same sentence is repeated in the p.25 FAQ at
15701-15703). Help fixes what the reflection must contain afterwards — the source's current
data, with the original reflection's baselines — and does not name the project identity the
new reflection carries.

**Decision (CLOSED).** `after_merging = "replace"` refreshes the reflection in place inside the
same merge transaction (`ScenarioMergeService._refresh_reflection`): the reflection's WBS
elements, milestones, activities and logic links are rebuilt from the source's post-merge
state, its baselines are left exactly as they were, and `ScenarioRepository.reopen` returns the
source link to `open` after the refresh so the reflection can be used again. The reflection
keeps its project id and name because the store cannot delete a project to make way for a new
id; that identity choice is the conservative path, recorded here rather than asked of the
owner. A refresh failure rolls the whole merge back (`SCENARIO_MERGE_APPLY_FAILED`) and the
journal records a failed outcome; a successful one journals `after_merging.applied = replace`
with its `reflection_refresh` counts. `after_merging = "delete"` still needs a project delete
(DEC-003) and is refused.

**What moved.** `src/construction_pm/scenario_merge.py` (option, refresh, response/journal),
`src/construction_pm/scenario_repository.py` (`reopen` on the protocol and both adapters),
`src/construction_pm/activity_master_repository.py` (`delete` with the WBS assignment, SQLite
and PostgreSQL), `apps/web/src/scenario-merge-dialog.ts` and `scenario-api.ts` (Replace radio
reachable, `after_merging` travels in the request), and the matching tests.

**Tests.** `tests/test_scenario_merge.py`: replace refreshes the reflection from the post-merge
source while keeping its baselines and reopening the link, replaces unmarked reflection edits
and reflection-only rows, does not act on a preview, and rolls back the whole merge when the
refresh fails. `tests/test_scenario_http_routes.py` pins that the preview accepts
`after_merging: "replace"` as a no-op while `delete` and the legacy flag stay refused.
`apps/web/src/scenario-merge-dialog.test.ts` pins Replace in state and request.

---

## DEC-022 — the Prior to merging .xer backup is built from the source stores and returned to the dialog (CLOSED)

**Question.** Help offers "Create a backup file (.xer)" under *Prior to merging* (p.22 of 61,
p.113 of 187): the checked box creates an XER file "which you can use to rollback the changes
you made with this dialog box via an XER import". DEC-004 refused the option because
`P6InterchangeAPI.export_document` takes caller-supplied rows rather than reading a project.
What is the honest implementation while that import boundary is unchanged?

**Decision (CLOSED).** Assemble the rows explicitly from the source project's authoritative
stores with the repository's `P6XerCodec` (`src/construction_pm/scenario_xer_backup.py`):
`PROJECT`, `PROJWBS`, `WBSMILESTONE`, `TASK` and `TASKPRED`, one row per stored record, with
dates/decimals/enums serialized as XER strings. `after_merging` and the backup are independent:
`options.xer_backup = true` previews as `requested: true, created: false, would_create: true`
with the file name and table counts (no document body, no writes); on apply the document is
built **before** the baseline capture and `_apply` source writes, and the applied response
returns `name`, `format: XER_PROJECT`, `encoding: utf-8`, `bytes`, `sha256` and the full
`content`. The journal stores the identity (`name`, `sha256`, `bytes`, `tables`) but never the
document body. If the backup cannot be built the merge is refused with
`SCENARIO_XER_BACKUP_FAILED` (500) before any source row is written. The web dialog's checkbox
is live, travels as `xer_backup` in the merge request, and downloads the returned document
through the browser when the merge completes (the desktop location chooser is replaced by
the browser's own download prompt).

**Boundary kept.** The produced file is a real XER document encoded by `P6XerCodec` and
decoded back unchanged by it (pinned in `tests/test_scenario_merge.py`). Restoring it into a
project remains the separate XER import/mapping path; this unit does not add a new restore
engine and does not claim one.

**Tests.** `tests/test_scenario_merge.py` pins the pre-merge snapshot (the backed-up A100 still
carries the source's value while the merge writes the reflection's), the XER codec round-trip,
the preview shape, the journal summary without content, and the refusal-before-write path.
`tests/test_scenario_http_routes.py` pins the preview over HTTP; `apps/web/src/scenario-merge-dialog.test.ts`
and `scenario-api.test.ts` pin the checkbox state/request, the download payload and the strict
response parser.

---

## DEC-023 — "Delete reflection" after merging removes the project and its scoped rows in the merge transaction (CLOSED)

**Question.** Help's *After merging* group offers "Delete reflection": "Mark this radio button to
clean up the database by deleting the reflection after merging it with the source project"
(printed p.22 of 61; p.113-114 of 187). The project store had no delete path, so DEC-003 refused
the outcome. What is the honest implementation?

**Decision (CLOSED).** A schema-discovered project deletion now exists and runs inside the
merge's single transaction after the source writes and the link stamp:
- `PreviewStore.delete_project_rows` (`preview/storage.py`) lists every SQLite table with
  `tenant_id` + `project_id`, deletes those rows, also deletes `scenario_project_id`-keyed
  scenario rows (except the append-only `scenario_merge` journal, DEC-008) and links where the
  deleted project was the source of a reflection, and defers foreign keys for the transaction
  so the commit checks the project is wholly gone. `PreviewProjectRepository.delete_for_user`
  exposes it.
- `PostgresProjectRepository.delete_for_user` discovers the same project tables from
  `information_schema`, orders them by `pg_constraint` foreign-key dependencies (referencing
  tables first) and deletes the rows; `scenario_merge` is preserved and
  `scenario_reflection.source_project_id` links are removed.
- `ProjectLifecycleService.delete_project` requires the project-admin permission, refuses
  shared reference projects, and refuses compositions whose repository has no `delete_for_user`
  (`PROJECT_DELETE_UNAVAILABLE`). `supports_project_delete()` lets the merge refuse
  `after_merging = "delete"` before any write with `SCENARIO_OPTION_UNSUPPORTED` and the DEC-023
  reason when the composition cannot honour it.
- In `ScenarioMergeService._apply`, `after_merging = "delete"` calls `delete_project` inside the
  transaction; a failed delete rolls the source writes back and journals a failed merge. The
  applied merge journal row is inserted after the deletion and remains with the audit trail;
  the response reports `after_merging.applied = "delete"` with the `reflection_deletion` counts
  and `scenario.status = "merged"`. Preview reports the requested choice with `applied: "none"`
  and writes nothing. The web dialog enables the Delete radio and carries `after_merging`
  through the existing request; the legacy `delete_reflection` flag points at that radio.

**Tests.** `tests/test_scenario_merge.py` pins the full deletion (project gone, schedule, WBS,
baseline and scenario link rows gone, a schema sweep reports no project-scoped rows left, source
keeps the merged values, journal remains), the preview no-op, and the failed-delete rollback.
`tests/test_scenario_http_routes.py` pins the preview over HTTP; `apps/web/src/scenario-merge-dialog.test.ts`
pins the live Delete radio and request; the e2e dialog-state assertion now expects all three
radios live.

---

## DEC-024 — Help's reflection-as-.XER round trip: the product has the backup half, not the round trip (BLOCKED)

**Question.** Help's list of what a reflection enables contains one workflow that is a file
round trip rather than a dialog: "Reviewing changes to a project by exporting a reflection as
an .XER file. You can send the .XER file to outside users who can import the file into their
database. After making changes to the project, the outside users can export the file and send
the resulting .XER file back to you. By importing the .XER file back into your reflection, you
can decide which changes to keep when you merge the reflection back into the source project"
(`docs/reference/help/engineering-v26/pages.txt:15367-15371`, the work-flow list that opens
*Creating and using reflections*). Is CUBI's reflection an .XER round-trip object, or only a
database sibling?

**Measured, leg by leg.** The clause is three legs and the product has one and a half:

- *Reflection → .XER bytes*: exists, but only as the merge dialog's **Prior to merging** backup
  (DEC-022, `scenario_xer_backup.build_xer_backup`, reached from
  `scenario_merge._capture_xer_backup`). There is no export command on a reflection itself, so
  the file cannot be produced until a merge is already being decided — the reverse of Help's
  order, where the export is how the outside review begins.
- *.XER → a database*: exists for a **new** project. The importer's only "overwrite" is
  `authorized_calendar_overwrites=()`, an argument of a calendar privilege check
  (`exchange_application.py:2144`), not a project-level overwrite mode.
- *.XER → this same reflection, link intact*: absent. `scenario_reflection` is named by
  `scenario_repository.py`, `scenario_api.py`, `preview/storage.py`,
  `postgres_project_lifecycle.py` and SC-43's read tool, and by nothing in
  `exchange_application.py` or `importing/` — zero matches in each. Re-importing a returned file
  would therefore create a second project with no source pointer, and the merge dialog would
  have nothing to compare: the difference engine reads that link, not a filename.

**Decision (BLOCKED — the owner's call, not this line's).** Both costs are on the table:

- **Option A — build the round trip: ≈ 4.5 working days**, in four cuts. A reflection-scoped
  `.XER` export reusing DEC-022's builder (0.5); an import that replaces an existing project's
  rows inside one transaction, so a returned file lands where its export came from (2.0);
  preserving and restoring the `scenario_reflection` link so the re-imported reflection still
  knows its source and the difference engine recomputes against it (1.0); tests plus the CI
  witness leg (1.0). The cost is honest but not island-local: it edits
  `exchange_application.py`, which the enterprise import line also edits, so it needs a merge
  window with that line rather than a solo PR.
- **Option B — record a documented divergence: ≈ 0.5 working day.** This DEC, the
  coverage-matrix row, and the Help citation; DEC-022's backup stays shipped as the honest half
  and the row states that the outside-user leg is unimplemented until an overwrite import exists.

**What neither option does.** Neither promotes a row. No witness of a completed round trip
exists — no export, no outside edit, no re-import, no merge from a re-imported reflection — so
the row stays BLOCKED/UNVERIFIED either way, and per the standing rule this line does not raise a
status to make the matrix greener. Option A would create the witness; Option B would record its
absence.
