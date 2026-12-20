# SCH-007 — non-driving activity types scheduled by the rules Help states: clause-by-clause audit and build notes

- Line: `feat/line3-sch007-non-driving-types`, cut from `main` after SCH-006 (#2358) merged as
  `86d3218b0`; authority is the pass-2 audit row **SCH-007** in
  `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` (single-author; the row
  stays the owner's to move).
- Matrix row, verbatim: `SCH-007 | Non-driving activity types are scheduled by the rules Help states, not
  by the driving network | Help: Scheduling Projects > Scheduling "nondriving" resource assignments,
  printed page 26 of 61 (PDF page 288) | Forward pass, LOE/resource-dependent handling, float display |
  Level of Effort and Resource Dependent activities receive the dates Help describes, stay out of the
  critical path where Help says so, and the exclusion is named per activity | NOT_AUDITED (…)`.
- Method for this pass: the committed Engineering V26 corpus only
  (`docs/reference/help/engineering-v26/pages.txt`, `outline.json`), read clause by clause against source,
  plus executed tests. **No Preview browser session was opened, so nothing here is a page witness and no
  row moves to VERIFIED on the strength of this file.**

## 1. The three Help pages that decide this row

Each citation below was resolved through `outline.json` rather than from memory: entry 474 *Scheduling
"nondriving" resource assignments* (page 288), entry 498 *Leveling resources on Task, Resource Dependent,
and WBS summary activities* (page 302) — both under top-level entry 428 *6 Managing Projects* — and entry
313 *Define activity types* (page 200) under entry 303 *5 Developing Projects*. The printed footer on the
page that carries each passage was read back out of `pages.txt` (lines 15775, 16535 and 10979
respectively), which is what the "printed page" column states.

| Passage (pages.txt lines) | Printed / PDF page | What it decides |
| --- | --- | --- |
| Scheduling "nondriving" resource assignments, 15743–15764 | Page 26 of 61 / PDF 288 | how a driving vs nondriving assignment is defined, anchored and bounded |
| Leveling resources on Task, Resource Dependent, and WBS summary activities, 16499–16515 | Page 40 of 61 / PDF 302 | five leveling rules plus the report requirement that a failed assignment be noted |
| Define activity types, 10948–10963 | Page 6 of 68 / PDF 200 | which calendar each type uses, and the three "you cannot" rules for LOE, milestones and WBS Summary |

## 2. First review: "Scheduling nondriving resource assignments" (Page 26 of 61)

| Clause, verbatim | What CUBI does, with the measured location | Verdict |
| --- | --- | --- |
| "Resources that do not drive the dates of the activity to which they are assigned are considered to be nondriving." | `scheduling/resource_dependent.py` carries `is_driving` per assignment fact; `scheduling/resource_dependent_placement.py:839-842` refuses a fact whose flag is `NULL` (`RESOURCE_DEPENDENT_DRIVING_FLAG_REQUIRED:<assignment>`), so "nondriving" is always an asserted value and never an absence. | MET |
| "You can define resources as driving or nondriving **by default** in the Projects Window, Project Details, Resources tab." | No project-level default is stored anywhere: assignment creation takes the flag from the request body (`http/project_lifecycle_routes.py:8224`, `is_driving=payload.get("is_driving")`) and leaves it `NULL` when absent, and the placement core then refuses that `NULL`. `scheduling_option_code_reference.py` OPT-RES-001 now states exactly this (its stale claim about Resource Dependent scheduling was corrected on this branch). | DIVERGENCE — §5, D1 |
| "…P6 Professional calculates the early start date of the activity as the earliest Early Start date of all driving resource assignments." | The direction is inverted here: `resource_dependent_placement.py:8-9, 58-60` fix a driving assignment **to the authoritative activity start** ("A driving assignment is fixed to the authoritative activity start/finish"), and the module never calculates activity dates (`:28-30`). The activity's early start therefore comes from the CPM pass, not from a search over its driving assignments' calendars. | DIVERGENCE — §5, D2 |
| "Once the Early Start of the activity is calculated …, all nondriving resources are scheduled on or after this date using its assignment duration. The Early Finish dates of the nondriving assignments can fall earlier or later than the Early Finish of the activity." | `resource_dependent_placement.py:14-18`: a nondriving assignment is placed "at the earliest resource working date on or after the activity start where all of its ordered time-phased units fit the remaining capacity. It may finish before or after the activity and may extend beyond the project finish; it never moves the activity." The duration is the persisted consecutive positive-capacity periods, not the activity duration (`:37-38`). | MET |
| "When scheduling on the backward pass, the Late Start date of the activity and all nondriving resources are calculated as the earliest Late Start date of all driving resource assignments." | `:42-50`: the late window is "the last such run whose start is on or before the authoritative activity late start", anchored on the **activity** late start, with a negative-float window reported rather than clamped, and a documented fallback when a zero-float activity starts on a non-capacity date. Same inversion as the forward clause. `placement_direction="LATE"` is mandatory-input-checked at `:798-801` (`RESOURCE_DEPENDENT_LATE_ACTIVITY_DATES_REQUIRED`). | MET for the anchoring-on-late-start half, DIVERGENCE for the driving-derived half — §5, D2 |
| "The finish dates of the nondriving resource assignments can fall later than the latest calculated Early Finish date of the project, which is driven by the activity dates." | Implemented and pinned by an executed test: `tests/scheduling/test_resource_dependent_placement.py:161`
  `test_nondriving_assignment_can_finish_after_activity_and_project_finish`. | MET |
| "If no driving resources exist on the activity, the activity dates are used as the calculated dates for the nondriving resources." | With no driving fact to commit, the nondriving window search starts at the activity early start (`:39-41`), which is precisely the fallback Help states. | MET |

## 3. Second review: leveling rules (Page 40 of 61) and activity-type rules (Page 6 of 68)

| Clause, verbatim | What CUBI does, with the measured location | Verdict |
| --- | --- | --- |
| "If you level a Task dependent activity with driving and nondriving resource assignments, P6 Professional requires that all resources be available in order to place the activity." | Leveling moves a Task Dependent activity as one block over its whole demand set (`scheduling/resource_leveling.py`, fed by `p6_persisted_resource_leveling_resolver.py`), so a window is accepted only if every demand of the activity fits it. | MET |
| "If you level a Resource dependent activity …, P6 Professional requires that all driving resources assigned to the activity be available in order to place the activity. All nondriving resources will be leveled on or after the activity dates, which are driven by the driving resources." | `resource_dependent_placement.py:1009-1011` commits the driving facts first, and `:19-21` states that only Task Dependent and driving demand occupies capacity before nondriving placement; the nondriving ledger is then placed on or after the activity dates. | MET |
| "P6 Professional will place the resources on or after the earliest possible start date of the activity. These resources can be placed any time in the future after this candidate date." | The early window is the *first* fitting run on or after the activity early start, with no bound at the activity or project finish (`:39-41, 14-18`). The search is finite in code, however: `max_candidates` defaults to 10,000 windows (`:732`), so "any time in the future" is implemented as "any time within the capacity data the caller supplied, up to that many candidate windows". | MET with a stated bound — §5, D3 |
| "…the driving resource succeeds in finding availability, while the nondriving resource fails, the nondriving assignment dates will be delayed based on where the driving resources are placed." | A failed nondriving row carries **no** dates: `:651` `_failed_assignment` returns `start=None, finish=None` with a diagnostic code, and this branch is the case the witness reproduces (`tests/test_leveling_log_assignment_deferral.py`, where the placement ends `FAILED` with `early_start is None and late_start is None` because no day in the supplied capacity reaches the demanded units). Help's sentence assumes capacity exists later; CUBI reports exhaustion instead of searching past the supplied capacity horizon. | DIVERGENCE — §5, D4 |
| "WBS Summary activities are ignored during the leveling process." | Two skip sites in `p6_persisted_resource_leveling_resolver.py`: the activity loop at `:257-271` and the assignment loop at `:338-347`, which records each such assignment in `ignored_nonleveled_assignment_ids` so its presence "must not fail the whole schedule query"; the omission is pinned in `tests/test_persisted_resource_leveling_resolver.py`. The stale comment at the first site that described the omission as a rejection was corrected on this branch: the omission *is* the documented behaviour, and only a *driving* assignment on a summary is rejected, at composition. | MET |
| "If any resource assignment fails leveling, it is noted in the leveling report, even in cases where the driving resources succeed." | This is the clause the unit was missing, and it is now implemented and witnessed — §4, leg A. | MET (was the gap) |
| "To indicate that each of the activity's resources are scheduled according to his/her own calendar, select Resource Dependent." | Every driver fact and capacity row carries its own calendar identity (`ResourceDependentDriverFact.calendar_id/calendar_version`; `ResourceCapacity(..., "RC-1", "v1", <hash>)`), and the placement walks resource-capacity dates rather than activity-calendar dates. | MET |
| "You cannot apply constraints to Level of Effort and WBS Summary activities." | Three seams now agree: the write API refuses both types (`p6_constraint_api.py:32-34`, `_UNSUPPORTED_ACTIVITY_TYPES`); the Shared Core refuses LOE outright (`forward_pass.py:562-568`) and skips summary constraints (`:569-571` "Constraints are not considered for WBS Summary activities."); and the snapshot composer now refuses both (`LEVEL_OF_EFFORT_CONSTRAINT_UNSUPPORTED`, and the new `WBS_SUMMARY_CONSTRAINT_UNSUPPORTED` in `authoritative_schedule_input_composer.py:886-899`). Before this branch the composer enforced only the LOE half, so a summary constraint that reached the store by another path was silently ignored rather than refused. | MET |
| "Start and Finish Milestones do not have time-based costs, resource assignments, or durations." | `MILESTONE_RESOURCE_ASSIGNMENT_UNSUPPORTED` at composition, and `INVALID_PERSISTED_ACTIVITY:<id>` for a persisted milestone with a nonzero duration, pinned by `test_milestone_with_nonzero_persisted_duration_fails_closed`. | MET |
| "You cannot assign resources that drive activity dates to WBS summary activities." | New in this branch: `WBS_SUMMARY_DRIVING_RESOURCE_UNSUPPORTED:<activity>:<assignment>` (`authoritative_schedule_input_composer.py:476-495`). A nondriving, or `NULL`-flag, assignment on a summary is allowed through unchanged and contributes no leveling demand; the flag is not coerced in either direction. §4, leg B. | MET (was unguarded) |
| "…the activity's duration is dependent on the activities assigned to the same WBS level." | `forward_pass.py:716-718` rolls a WBS Summary up "from every activity in its WBS element, including LOE activities" — i.e. by WBS element membership (parent/subtree), not by the literal "same WBS level" wording. | DIVERGENCE (wording) — §5, D5 |

## 4. What this branch changed

Leg A — one real calculation feeds both leveling ledgers (`leveling_log.py`, `leveling_log_api.py`,
`schedule_evaluator.py`).

The register's deferral section had three reasons (`float-limit`, `resource-selection`,
`no-accepted-shift`), all derived from the activity-level conflict ledger. That ledger's whole rule is "a
conflict on an activity that took no accepted shift", so the case Help describes at Page 40 of 61 — the
driving side placed, the activity moved, a nondriving assignment failed — produced an **empty** deferral
list over a run whose own payload reported a failed assignment. The log literally could not say the run
failed. This leg adds a fourth reason, `assignment-placement-failed`, taken from the Shared Core's
placement ledger for the *same* run:

* `LevelingRunFacts.resource_dependent_placement` carries the placement result the evaluator already
  computed (`schedule_evaluator.py:348-354`), so no second calculation is introduced;
* `_placement_deferrals()` (`leveling_log.py:1058-1123`) turns each `FAILED` row into a note whose period
  is the engine's own derived date (early start, else late start, else the activity start it was anchored
  to), whose excess is the assignment's own unplaced units, and whose code is the engine's diagnostic;
  a row with no date or no demanded units is skipped rather than given one;
* `DeferredRecord` gained `assignment_id`, `is_driving` and `diagnostic_code`, and an
  `assignment-placement-failed` note **must** carry all three
  (`LEVELING_LOG_DEFERRED_ASSIGNMENT/_DRIVING/_DIAGNOSTIC`), because a note that cannot name which
  assignment failed and whether it drove cannot support the sentence it exists for;
* a note landing on a `(period, resource, activity)` key the conflict ledger already recorded is not
  doubled;
* the contract id stays `p6-leveling-log.v1`: the three keys are additive and optional, readers never
  recompute a stored digest, and `tests/test_leveling_log_persistence.py` proves a row written before the
  keys existed still reads back with `(None, None, None)` identity per note and unchanged verdict, reasons
  and counts.

`tests/test_leveling_log_assignment_deferral.py` is the witness for the clause and contains no stub:
`evaluate_schedule_snapshot` runs a persisted snapshot carrying a Resource Dependent assignment fact, the
evaluator's own `leveling_recorder` seam receives the facts, `LevelingLogService.sink` writes them into a
real `SQLiteLevelingLogStore`, and the note is read back out of the stored document. Measured outcome of
that single run, asserted rather than described: the activity `A` moved and `RD-1` kept its float of 4, the
conflict ledger saw exactly one conflict (`R-1` on 2026-10-19) on the activity that moved, the placement
ended `FAILED` for `AS-FLEX` with `RESOURCE_DEPENDENT_NONDRIVING_CAPACITY_EXHAUSTED`, and the register
stored exactly one deferral `("RD-1", "R-FLEX", "assignment-placement-failed")` with excess `8` and the
activity start `2026-10-19` as its date. Resubmitting the same facts returns `created is False` and leaves
one row; withholding the placement ledger from the same run identity raises
`LEVELING_LOG_RUN_CONFLICT`; and with the ledger withheld from scratch the log stores no note at all, which
is the gap stated from the other side.

The fifth test in that file takes the note one seam further than the store: the leveling-log route family is
mounted on the real WSGI adapter over the same register, and `GET /api/projects/P-1/p6/leveling-log/<id>`
answers with the deferred row exactly as written — `assignment_id: "AS-FLEX"`, `is_driving: false`,
`diagnostic_code: "RESOURCE_DEPENDENT_NONDRIVING_CAPACITY_EXHAUSTED"`, `period: "2026-10-19"`,
`excess: "8"`, `total_float: 4` — while the list row reports `deferred_activity_count: 1` and
`GET …/<id>/export` carries the same identity. That matters because the seam is a passthrough
(`LevelingLogService.open_log` returns `log.as_document()`, `http/leveling_log_routes.py:236-246`), which is
an argument that no field list could drop the note; the served body is the witness.

Leg B — the activity-type rules enforced at the seam that builds the snapshot
(`authoritative_schedule_input_composer.py`). Both guards are witnessed in
`tests/test_authoritative_schedule_snapshot_composer.py`: a driving assignment on a summary is refused with
the activity and assignment ids and the stored master row is left untouched, while a nondriving or
legacy `NULL`-flag assignment composes successfully, keeps `ActivityType.WBS_SUMMARY` and contributes no
Resource Dependent fact. The summary-constraint guard is witnessed through the real HTTP publication seam
(`400 Bad Request`, `WBS_SUMMARY_CONSTRAINT_UNSUPPORTED:WBS-C`, and no snapshot row written), mirroring the
existing Level of Effort case.

Leg C — claims in the code that the corpus proved wrong were corrected rather than left as documentation:
the resolver comment described an omission as a rejection (fixed, and it now cites Page 40 of 61 and names
the test that pins the behaviour), and OPT-RES-001's `known_gap` still claimed "the current authoritative
schedule composer still rejects Resource Dependent activity scheduling", which stopped being true when the
composer began emitting `resource_dependent_assignment_facts` (fixed, with the real remaining gap: no
project-level default is stored).

## 5. Open decisions for the owner (costed; nothing below was changed silently)

Each of these is a proposal, not a change. The row stays `NOT_AUDITED → WIRED_WRITE` on this branch's
evidence only, and §5 items keep it from `VERIFIED` until the owner decides.

- **D1 — project-level driving/nondriving default (Page 26 of 61, "by default in … Project Details,
  Resources tab").** Option A: store a per-resource default flag on project schedule settings, apply it when
  `payload.get("is_driving")` is absent, and let the composer stop seeing `NULL`. Cost: one settings field,
  a migration, a read/write API surface, and two new composer/persistence witnesses; the flag then changes
  meaning for existing rows that were created without it. Option B: record CUBI's rule as "the flag is
  per-assignment and mandatory at placement" and keep OPT-RES-001 as a known gap. Cost: documentation only.
- **D2 — driving assignments deriving the activity's early/late start (Page 26 of 61, both bullets).**
  Option A: compute an RD activity's ES as the earliest ES over its driving assignments' own calendars,
  inside `forward_pass.py`, then let placement fix them there. Cost: the CPM pass gains a resource-calendar
  dependency it does not have today, which touches float, critical path and every RD regression test; this
  is the single largest change in this row and it is not part of this unit. Option B: keep the activity date
  authoritative (the current, tested contract) and state the deviation in the schedule report so a reader
  can see that CUBI anchors placement on the CPM date. Cost: a wording change in the placement diagnostics
  plus a matrix note.
- **D3 — "any time in the future" vs `max_candidates=10_000`.** Option A: raise or remove the cap and prove
  the cost at capacity-horizon scale. Option B: keep the cap and publish it as a named bound in the
  placement result. Cost of B: one field; cost of A: a scale witness for a search that currently has no
  measured ceiling problem in any test.
- **D4 — failed nondriving assignment: delayed dates vs exhaustion (Page 40 of 61, fourth bullet).**
  Option A: search past the supplied capacity horizon so a failed nondriving assignment can be reported as
  "delayed to <date>", which needs a defined horizon. Option B: keep the `FAILED` row with no dates (an
  honest absence) and rely on leg A's note to reach the leveling report. Cost of A: a horizon contract plus
  the capacity source for it; cost of B: none — it is what this branch shipped and witnessed.
- **D5 — WBS Summary rollup population ("the activities assigned to the same WBS level").** Option A:
  change the rollup to same-level membership. Option B: keep WBS-element (subtree) membership, which is what
  a WBS Summary means in every other CUBI surface and what #2358's per-activity naming reports. Cost of A:
  it changes summary dates for any project with nested WBS levels, which no Help sentence requires more
  strongly than the current reading. Recommendation: B, with the wording difference recorded here.

## 6. Reproduction

Executed on this branch, each command exactly as written, with the interpreter's own summary line as the
number (host notes: `python` is not on PATH, `py -3` is; the editable install points at a sibling clone, so
`PYTHONPATH` must name this worktree's `src`):

```
cd "C:/Users/SAAM FF/Documents/GitHub/cubi-line3-sch007"
PYTHONPATH="C:/Users/SAAM FF/Documents/GitHub/cubi-line3-sch007/src" py -3 -m pytest -q \
  -p no:cacheprovider tests/test_leveling_log_assignment_deferral.py tests/test_leveling_log_model.py \
  tests/test_leveling_log_persistence.py tests/test_leveling_log_production_composition.py
PYTHONPATH="C:/Users/SAAM FF/Documents/GitHub/cubi-line3-sch007/src" py -3 -m pytest -q \
  -p no:cacheprovider tests/test_authoritative_schedule_snapshot_composer.py
PYTHONPATH="C:/Users/SAAM FF/Documents/GitHub/cubi-line3-sch007/src" py -3 -m pytest -q \
  -p no:cacheprovider tests/test_activity_constraint_validation.py tests/test_p6_constraint_api.py \
  tests/test_secondary_constraint_validation.py tests/test_persisted_resource_leveling_resolver.py \
  tests/scheduling/test_activity_type_scheduling.py tests/test_scheduling_activity_semantics.py
```

**Path note (2026-12-20, line 3):** the block above keeps its `C:/Users/…` coordinates as the record of the
run that was measured there. Those checkouts are gone; line 3 now runs from
`D:\CUBI\Documents\GitHub\consttruction-pm-platform` with unit worktrees under `D:\CUBI\AppData\Local\`, so
substitute the current clone/worktree path before re-running.

§7 is that same gate after current `origin/main` was merged into this branch, which is the tree the PR
head is. The client stages are deliberately not claimed here: `git diff --name-only origin/main...HEAD`
over this branch names no file under `apps/web`.

## 7. Gate on the merged tree

**What was merged.** `origin/main` at `ac8afb1b7` — 38 commits since this unit was cut from `86d3218b0` —
merged into the branch, then a later merge of two documentation-only commits (`331dfced5`, `850d3eb6a`)
whose whole diff is one file, `docs/deploy/PRODUCTION_VERCEL.md`. One conflict, in this matrix's §2.1
status-update table: this branch's SCH-006 row records the CI leg and the squash merge, main's copy of the
same row predates both, so a sentence-by-sentence comparison showed main's side holding nothing this side
lacked and the branch's row was kept; main's TRK-001/TRK-002 row was taken as it arrived.

Two full-suite runs started on the pre-merge head were stopped at 84% and 86% once main was merged, because
a transcript of a tree that no longer exists cannot witness this one. Everything below was printed by runs
on the merged tree, and the archived files in this directory are those runs.

| Run | Command | Printed result | Transcript |
|---|---|---|---|
| Group A | §6's first command (four leveling-log suites, incl. `test_leveling_log_assignment_deferral.py`) | `63 passed in 10.86s` | `sch-007-merged-group-a-leveling-log.txt` |
| Group B | §6's second command (composer suite) | `39 passed in 29.06s` | `sch-007-merged-group-b-composer.txt` |
| Group C | §6's third command (constraint/type/resolver suites) | `66 passed in 18.95s` | `sch-007-merged-group-c-constraints.txt` |
| Full suite | `python -m pytest -q`, CI's own command | `7501 passed, 401 skipped, 33 warnings, 17 subtests passed in 3798.04s (1:03:18)`; exit code 0; `grep -cE "^FAILED\|^ERROR"` over the transcript returns `0` | `sch-007-merged-pytest.txt` |

**CI on the same head** (read from the API against the full head sha, not from `--watch`): workflow
`ConstructionPM CI` — `test (3.11)` success in 958 s, `test (3.12)` success in 751 s, `test (3.13)` success
in 445 s; workflow `Client Typecheck` — completed/success, with `typecheck (apps/web)`,
`(apps/desktop)`, `(apps/mobile)` and `(apps/client-sync)` each success. The only red on the head is the
commit status `Vercel – cubi-web-preview`, description `Deployment rate limited — retry in 24 hours.`, i.e.
the account's build quota and not a check on this code.

**What this does not claim.** No Preview browser session was opened for row SCH-007 on any of these heads,
so the leveling-log window's rendered row stays unbrowsed and the row is `WIRED_WRITE`, not `VERIFIED`; and
the merged-tree python numbers above are the gate for this branch's code as of `e4f9ecb07` — main moved
again before the merge, and §8 records the head that actually merged.

## 8. The head that merged, and the merge

By the time every real check on §7's head was green, `origin/main` had advanced 29 further commits —
including the merge of the CUBI Qoder Plugin integration and the migration-version reconciliation that
renumbered OAuth to 51 (tracking-layout staying at 49, leveling-log at 50). That merge produced no conflict,
and the witness was re-run on the resulting head rather than carried over from §7:

| Run on the merged head | Printed result | Transcript |
|---|---|---|
| four leveling-log suites (§6's first command) | `63 passed in 14.23s` | `sch-007-final-group-a-leveling-log.txt` |
| `tests/test_authoritative_schedule_snapshot_composer.py` | `39 passed in 38.67s` | `sch-007-final-group-b-composer.txt` |
| constraint / type / resolver suites | `66 passed in 22.35s` | `sch-007-final-group-c-constraints.txt` |
| the five migration suites the renumbering could break (`test_migrations_tracking_registers`, `_oauth_authorization`, `_baseline_registers`, `_global_change_registers`, `_consent_notices`) | `21 passed in 18.72s` | `sch-007-final-migrations.txt` |
| `test_migrations_revision_drift.py`, `test_database_migration_parity.py` | `13 passed in 4.48s` | `sch-007-final-migration-drift-parity.txt` |
| `python -m pytest -q`, whole suite | `8007 passed, 401 skipped, 33 warnings, 17 subtests passed in 4076.32s (1:07:56)`, exit code 0, `grep -cE "^FAILED\|^ERROR"` = `0` | `sch-007-final-pytest.txt` |

The suite grew from 7,501 to 8,007 because main's incoming commits carry their own tests; that delta is
main's, and this unit's contribution to the group-A count is unchanged at 63.

CI on that same head: `ConstructionPM CI` completed/success with `test (3.11)`, `test (3.12)` and
`test (3.13)` all success; `Client Typecheck` completed/success with all four typecheck jobs success; and —
the only head in this unit's run to get one — the commit status `Vercel – cubi-web-preview` read
`Deployment has completed` instead of the account's quota failure. So the merge condition held on the exact
head: every real check green.

**PR #2394 was squash-merged into `main` as `86854101ae4388580770cdcaa8e3d1b3bd6fd80b`.** The row's status
does not move with the merge: SCH-007 is `WIRED_WRITE`, the five divergences in §5 are still the owner's,
and nothing in this bundle claims a page witness.

This §8 arrives as a documentation-only commit on `main`, so it does not re-gate anything: the numbers above
were printed on the head that merged, and `git diff --name-only origin/main...HEAD` for this commit names
files under `docs/` alone.
