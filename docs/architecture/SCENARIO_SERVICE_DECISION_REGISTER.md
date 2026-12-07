# Scenario Service Decision Register (Line 2)

Owner: Line 2 (`feat/line2-scenario-2026-12-07`). Purpose: record the decisions the
Scenario Service had to make where **official Help G57535-02 (v26) is silent**, so
that no behaviour in `scenario_api.py`, `scenario_diff.py` or a later
`scenario_merge.py` is mistaken for a documented product rule.

Authority: `docs/reference/help/engineering-v26/` (printed page numbers decided by
the `Page N of M` footer, per the corpus rule). The single-author audit matrix is not
edited here and is not affected by this file.

Status vocabulary: **CLOSED** = decided and implemented; **OPEN** = decided
provisionally, the product behaviour is not claimed to match a Help rule;
**BLOCKED** = cannot be implemented in this repository as it stands.

Nothing in this register is VERIFIED unless the linked test file was actually run.
Test evidence at the time of writing: `tests/test_scenario_service.py` (34 passed),
`tests/test_scenario_diff.py` (34 passed), `tests/test_scenario_postgres_runs.py`
(4 passed), `tests/test_preview_platform_owner_writes.py` (5 passed), run serially on
2026-12-07. The full suite was deliberately not run while Line 3 works on WS-010.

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

**Question.** Help's merge dialog offers "Delete reflection (x)" and
"Replace reflection (x)" (printed p.113-114 of 187).

**Decision (BLOCKED).** There is no project-delete path anywhere in
`src/construction_pm`: no repository method removes a project row and its schedule
rows together. A reflection that must not be deleted can still be *kept*, and the
merged state is recorded on the link (`SCENARIO_MERGED`, guarded by
`expected_status`), but "Delete reflection" cannot be offered until the project store
gains a delete. This is disclosed rather than faked by leaving the project row
orphaned.

---

## DEC-004 — ".xer backup of the source project" before merging

**Question.** Help p.113 lets the user create a rollback baseline copy and/or an .xer
backup inside the merge dialog.

**Decision (PARTIALLY CLOSED / OPEN).** The baseline half is available: the baseline
surface (`p6_baseline`, `p6_baseline_activity`, `p6_baseline_role_assignment`) is
already wired into reflection creation and a pre-merge baseline copy is a normal
capture. The .xer half is **not** one-call: `P6InterchangeAPI.export_document` takes
caller-supplied rows rather than reading a project from the store, so the service
cannot produce a backup file from a project id alone. The merge package must either
assemble those rows explicitly or refuse the option with a clear error; it must not
mark the option as satisfied.

---

## DEC-005 — duplicate records and merge selectability

**Question.** Help p.113 lists "Duplicate Record" as a status, and p.24 states that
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
