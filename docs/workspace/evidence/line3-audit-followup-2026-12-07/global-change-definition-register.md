# Global Change specifications register — what is now real, and what is still a claim

Date: 2026-12-08. Line 3, branch `feat/line3-help-parity-2026-12-07`, HEAD before this package:
`b98ce3de2` (merge of `origin/main`, which carries the Comparisons package `90033e9bc`).
Code commit: `45f5ce546` (25 files, 10 044 insertions). Every witness, suite and gate below was run
against that tree — the working tree at head `b98ce3de2` plus exactly those files, which is the head
`global-change-definition-gates.txt` records.

## Where it landed

Recorded after the fact, on this branch, exactly as the Comparisons unit did it:

| | |
| --- | --- |
| code + tests | `45f5ce546` |
| evidence | `16acccdc4` |
| pull request | #2301 → `main` |
| squash merge | `36cb5372b166704ae51e2d0c19612b760a57f434`, merged 2026-12-08T15:25:16Z |

Merge was decided on the local gates (owner policy: GitHub carries commits and the PR), not on the
remote workflow. Because the squash means the branch and `main` now differ by history, the invariant
that matters was re-checked against `origin/main` after the merge: the seven files CUBI-003 forbids
this line to touch — `scenario_diff.py` `9a464bead565`, `scenario_merge.py` `18c492eb6044`,
`scenario_api.py` `eb129789be5d`, `scenario_repository.py` `3b1544bd62e8`,
`http/scenario_routes.py` `9d14e39cfc3e`, `scenario-api.ts` `325becfa46cd`,
`scenario-merge-dialog.ts` `7ca201cbd291` — are blob-identical on both sides, and the only other
`main` commits in between (`#2298`, `#2299`) touched audit documents.

**Merging without checking the result would have been the dishonest part.** `main` had moved past this
branch's base with CB-15 (`#2297`, `c499e8708`), which edits the same five shell-wiring files this
package edits — `main.ts`, `workspace-desktop-shell.ts`, `workspace-toolbar-registry.ts`,
`workspace-command-icons.ts`, `workspace-command-help.ts`. Git auto-merged that cleanly, which proves
only that the hunks did not overlap textually. So the gates ran a second time against the merged tree
itself, in a detached worktree at `36cb5372b`: `global-change-definition-post-merge-main.txt` — both
type-checks clean (a duplicated key in a merged object literal would fail there), **15 web test files
with 213 passing tests and no non-zero fail line** (the fifteenth is CB-15's own
`workspace-report-organizations.test.ts`, 6 tests, run to prove the two units coexist), and all eight
python suites passed: 20 · 15 · 24 · 67 · 10 · 35 · 35 · 93. The overlap section reads the merged files
and shows `tools.global-change` present once per wiring site while CB-15's report commands sit beside
it (`workspace-desktop-shell.ts`: 14 report-command mentions), so neither unit displaced the other.

## The audit gap this closes

`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` carries **UTIL-001**
("Global Change preview and apply"), audited 2026-11-14 as MISSING. This line later shipped the v1
*engine* — typed filter/assignment whitelist, project-revision-bound single-use preview token,
server-computed before/after, immutable `GCH-<n>` runs — under contract `p6-global-change-api.v1`
(see `util-001-global-change-status.md` in this folder). What the engine never had, and what Help
v26 Ch.11 actually describes, is the **saved specification**: the operator builds a named
specification of ordered statements once, keeps it in a register, shares it, and runs it against a
project later. Without that register the engine is a one-shot form, not the P6 tool.

Help basis (G57535-02, inside the committed v26 corpus): Ch.11 "Create a global change
specification" (chunk 439), "Edit a statement" (chunk 441), "Global change statements run in the
order they are presented" (chunk 442), "Copy/paste a specification" and "Delete a specification"
(chunk 443), the field/operator pages (chunks 440-444), Ch.14's specification list, Available To box
and history wording (chunks 602, 621), and the Administration guide boxes that own the privileges:
"Run Global Change option" (chunk 491) and "Edit Global Change Definitions option … available to all
users" (chunk 482).

SCOPE: Engineering module only, per the owner's standing rule for this line. Enterprise-side roles
remain announced in the audit and are not implemented here, and nothing in this package depends on
them.

## What was added

| File | Lines | Role |
| --- | --- | --- |
| `src/construction_pm/global_change_definition.py` | 469 | The document: name normalisation, `MAX_STATEMENTS=20`, `MAX_NAME_CHARS=64`, `AVAILABLE_TO=("current-user","all-users","another-user")`, per-statement `digest` = sha256 of canonical `{filter, action}`, revision starting at 1, and the *delegating* validation — every stored statement is handed to the engine's own `validate_plan`, so an unsupported field or operator surfaces the engine's code, not an invented one |
| `src/construction_pm/global_change_definition_persistence.py` | 264 | SQLite register `global_change_definition`: additive `initialize()` (leaves all five v1 engine tables intact), tenant isolation, case-folded unique name index, `find_by_name(except_definition_id=…)`, visibility-aware `list_visible` with `DEFAULT_LIST_LIMIT=50` / `MAX_LIST_LIMIT=200`, compare-and-set `update`/`delete` on `revision`, `new_definition_id()` = `gcd-` + 16 hex |
| `src/construction_pm/global_change_definition_api.py` | 821 | Service: `catalogue` (read out of the engine's live field/operator tables, not a copy), `create`/`update`/`open`/`list`/`copy`/`delete`/`set_availability`, `run_plan` (the ordered v1 preview/apply envelope with `caveats`), `record_run`, `AuditRecorder` best-effort |
| `src/construction_pm/http/global_change_definition_routes.py` | 869 | `/api/projects/<id>/p6/global-change-definitions[…]`: verb table, gate order, `kind`/contract refusal, the error envelope, and the privilege swap described below |
| `src/construction_pm/http/production_composition.py` | +50 | Builds the store on the deployment's SQLite connection and mounts the family additively beside the engine |
| `src/construction_pm/http/wsgi.py` | +3 | Query-string passthrough for `/p6/global-change-definitions` (`?limit=`, `?revision=`), the same rule as the other families |
| `src/construction_pm/privilege_gates.py` | +59 | Two rules, keyed to the Help text: the namespace is gated on `project.run_global_change` (chunk 491); a body or path that *stores an audience* — `/availability`, or a create/update carrying `all-users`/`another-user` — falls to `global.edit_global_change_definitions` (chunk 482). A run-plan or a copy does not trip the second gate; fail-closed when no administration matrix is wired |
| `src/construction_pm/global_change_api.py` | +11/−2 | **Engine fix found by the witness**, see "The defect the drive exposed" |
| `apps/web/src/global-change-contract.ts` | 417 | The request documents (`definitionDocument`, `copyDefinitionDocument`, `availabilityDocument`, `runPlanDocument`, `runRecordDocument`, `previewRequestBody`, `applyRequestBody`, `statementsToDrafts`) and the error vocabulary |
| `apps/web/src/global-change-api.ts` | 1077 | Read side: strict parsers (`parseDefinition`, `parseCatalogue`, `parseRunPlan`, `parsePreview`, `parseRun`, `parseRunReceipt`) that refuse an unexpected contract version, and one call per endpoint, including the PUT/DELETE-capable transport check |
| `apps/web/src/workspace-global-changes.ts` | 1697 | The register window: four tabs (specifications, If/Then statements, run plan, runs), the editor bound to the served catalogue's fields/operators/enums/limits, and the ordered drive that previews → applies one statement at a time and reports the result through `/run-record` |
| `apps/web/src/{workspace-desktop-shell,workspace-toolbar-registry,workspace-command-icons,workspace-command-help,main}.ts` | +48 | The `tools.global-change` command, at the six sites every other Tools command occupies: DesktopCommand member, `Alt+T, G` mnemonic, Tools flyout row, Tools/Schedule rail row (with its `disabledReason`, which the rails gate requires), icon, and the help row. P6 Help Ch.11 names the command but the traceability set records no command topic for it, so `NO_OFFICIAL_TOPIC` states that instead of citing a page |
| `tests/test_global_change_api.py` | +27 | One engine regression test for the `percent_complete` defect below, asserted against the stored record rather than the response body |
| `tests/test_global_change_routes.py` | +9 | The v1 composition test compares the objects in `sqlite_master` against an **exact set**. Its name-prefix query runs on the connection that now also mounts the register, so the register's three objects join the expected set: the assertion stays exact-equality and still fails on an object nobody claimed, and the register's own shape is asserted in `test_global_change_definition_persistence.py` |

Tests: `tests/test_global_change_definition.py` (20), `tests/test_global_change_definition_persistence.py`
(15), `tests/test_global_change_definition_api.py` (24), `tests/test_global_change_definition_routes.py`
(67 collected from 43 functions — six `parametrize` blocks cover the session-cookie states, the `limit`
boundaries, the verb table, the contract/kind refusals, the malformed-JSON bodies and the revision
guard),
`tests/test_global_change_definition_production_composition.py` (10), `tests/test_global_change_api.py`
(+1 engine regression), `apps/web/src/global-change-api.test.ts` (29),
`apps/web/src/workspace-global-changes.test.ts` (16).

## The endpoints

| Verb | Path | Why it exists |
| --- | --- | --- |
| GET | `/p6/global-change-definitions` | the specifications this user may open |
| GET | `/p6/global-change-definitions/catalogue` | the fields, operators, enum values and limits a dialog may offer — served from the engine's live tables |
| POST | `/p6/global-change-definitions` | save a new specification |
| GET / PUT / DELETE | `/p6/global-change-definitions/<id>` | open, replace at the revision it was opened at, delete |
| POST | `/p6/global-change-definitions/<id>/copy` | a second name for the same statements |
| POST | `/p6/global-change-definitions/<id>/availability` | the Available To box |
| POST | `/p6/global-change-definitions/<id>/run-plan` | the ordered v1 preview/apply requests this specification expands to |
| POST | `/p6/global-change-definitions/<id>/run-record` | report what a drive did, so specification and runs stay associated |

## The drive, measured

`global-change-definition-live-witness.py` (output in `global-change-definition-live-witness.txt`)
boots the deployed composition and drives a saved two-statement specification against a real
activity of the preview project. From the recorded bodies:

- the register is mounted in production: list `200`, catalogue `200`, save `201` at `revision 1`,
  two statement digests `sha256`.
- the run-plan names the exact v1 requests, and its second statement filters on the duration the
  first one produces. Previewing statement 2 **before** statement 1 applied is answered
  `404 GLOBAL_CHANGE_NO_MATCHES`; after it applied the same request is `200 matched_count 1`. That
  is chunk 442 ("statements run in the order they are presented") observed in stored rows.
- applying moved the stored activity: `duration_value 10 → 12`, `percent_complete → 50.0`,
  `record_revision 1 → 2 → 3`, while `project_revision_before == project_revision_after == 7`.
- the revision guard is real: the same specification planned against `revision 8` reproduces the
  identical statement digest and the engine answers `409 GLOBAL_CHANGE_REVISION_CONFLICT` at the
  first preview.
- both applies are ordinary v1 runs (`GCH-1`, `GCH-2` in `GET /p6/global-changes`); `run-record`
  returns a `201` receipt `applied 2, failed 0, skipped 0` and adds **no table** — the association
  lives in the central audit (`global_change.definition.run_recorded`, alongside `.plan_issued`
  and `.save`), which is what chunk 621's history wording allows.
- the gates answer with the privilege's own name: a member with no security profile reads the list
  (`200`) but is refused the save (`403 PRIVILEGE_DENIED`, `details.privilege =
  project.run_global_change`); after a project profile grants it, the save is `201`; the same
  account publishing to `all-users` is refused `403 PRIVILEGE_DENIED` with
  `global.edit_global_change_definitions` (chunk 482) and the row **stays** `current-user`.

## The defect the drive exposed

`Activity Master` types its decimal columns per field: `duration_value` is a `Decimal`,
`percent_complete` is a `float`. The engine validates a decimal assignment as a `Decimal` and, in
`_replace_field`, converted it to `int` only for `remaining_duration`/`original_duration`. So a
statement that assigns `percent_complete` **previewed as a change and then died at apply** with
`500 GLOBAL_CHANGE_APPLY_FAILED` (`ActivityPersistenceError`), rolling the whole batch back — the
worst possible shape of failure, because the operator was shown rows that were never written.
`_replace_field` now writes a `Decimal` into `percent_complete` as a `float`, and
`tests/test_global_change_api.py::test_a_decimal_field_the_store_keeps_as_float_is_written_as_float`
guards it against the stored record, not just the response body. Step 7 of the witness is the
before/after: `stored_percent_complete 50.0`, `stored_percent_python_type "float"`.

## Two claims this package had to correct

Both were in code shipped earlier in this line and were falsified by stored data, so the code was
changed rather than the assertions:

1. `http/global_change_definition_routes.py` forwarded the request envelope
   (`contract_version`, `kind`, `definition_id`, `revision`) into the document validator, which
   refuses unknown fields — every `PUT` would have failed with
   `GLOBAL_CHANGE_DEFINITION_UNKNOWN_FIELD`. The route now strips its own envelope before handing
   the document down (`_without_envelope`), and a routes test asserts the service receives only
   document keys.
2. The shipped caveat said each statement apply advances the project revision. It does not:
   applying moves each touched activity's `record_revision` and leaves the project revision alone,
   which is *why* one plan can be driven statement by statement. The caveat list and the `run_plan`
   docstring now say that, and cite the composition suite as the verification.

## Honest deviations from Help v26 (each is a scope decision, not an oversight)

SCOPE: v1 has no Else/"otherwise" assignment branch. Help's "if the first condition set does not
match, try the next" is not implemented; a specification is a flat ordered list, and
`catalogue.not_supported` says so.
SCOPE: no text concatenation, no functions, no blank-field search, no row selection at apply time —
all listed in `not_supported` rather than silently ignored.
SCOPE: single subject, `activities`. The three subjects named in Help are reported by the
catalogue as `subjects_named_in_help` and refused if requested.
SCOPE: a drive is **statement-by-statement** from the client. The engine has no whole-plan apply, so
the register serves an ordered plan envelope and the caller runs it; a mid-drive failure leaves the
earlier statements applied, and the plan's `caveats` carry that warning.
SCOPE: `run-record` is a *report*, not a fact. It records what the caller says it ran; the
authoritative before/after remains in the v1 run register. The route docstring states this so the
receipt cannot be mistaken for an audit of the engine.
SCOPE: no export/import of specifications, no statement-level "apply to selected rows", no schedule
analysis after a change — Help pages that need them stay NOT_AUDITED until the owner observes them.
SCOPE: matrix rows are the owner's to write. This document is the evidence; nothing here edits
`v26-window-traceability-and-acceptance-matrix.md`.
SCOPE: the window ships functional, not styled. Its rules exist only under `.cp-p6`, which a modal
appended to `document.body` is outside of — measured, shared with two windows that shipped before it,
and left for one app-wide decision rather than a fourth local workaround. See "The styling gap,
measured and left open".

## Verification

Five artifacts, all reproducible, none of them a screenshot:

- `global-change-definition-live-witness.py` → `global-change-definition-live-witness.txt`: the
  deployed composition, driven over plain WSGI; the numbered blocks above are its output (fifteen
  blocks — 0, 0b and 1-13 — in 309 recorded lines).
- `global-change-definition-web-parse.mts` → `global-change-definition-web-witness.txt`: the same
  run's *served* bodies (written with `GCD_BODIES_OUT`) fed to the browser client's own parsers.
  It checks the values the parsers return **and** the paths/bodies the client sends, so a client
  that would post a valid document to the wrong route fails. 33 checks pass, including
  `digests are byte-preserved`, `before/after of the served rows: [["10","12"]]`,
  `project revision reported unchanged: [7,7]`,
  `the run-record results fold to what the server said it folded: [2,0,0]`, and
  `the client asked for exactly the endpoints the envelope named` — eight routes, the eighth being
  `POST …/run-record`.
- The last six checks of the same script read the shell's own sources and fail if the window stops
  being reachable: the Tools menu row, the `Alt+T, G` mnemonic, the toolbar row, its icon, its
  help-map entry, and `main.ts`'s dispatch to `mountWorkspaceGlobalChangesDialog`.
- Python and TypeScript gate runs: `global-change-definition-gates.txt` (owner policy: run the CI
  gates in this environment; GitHub carries commits and the PR only) — 15:03:54Z → 15:20:05Z on head
  `b98ce3de2`, and its own section 6 counts back over the file: 14 web files with 14 pass lines and no
  non-zero `fail`, 8 suite invocations plus the repository run with no `failed`, `ERROR` or
  `no tests ran` line, 2 of 2 type-checks clean. The whole-repository gate on
  this tree: `6721 passed, 354 skipped, 12 warnings, 17 subtests passed in 3158.21s (0:52:38)`,
  exit 0. The skips are the host's, not this package's — the Postgres suites need
  `P6_TEST_POSTGRES_DSN`, which this machine does not configure — and the one warning about
  `pages.txt` byte reproduction is the recorded xpdf-on-win32 caveat, not a new failure. The run that
  preceded the routes fix reads `1 failed, 6720 passed, 354 skipped, 12 warnings`; the failure was
  `tests/test_global_change_routes.py::test_the_family_is_mounted_by_the_production_composition`, the
  object-set assertion described in the table above. Identical skip and warning counts on both sides
  of that change is what makes them attributable to the host rather than to this package.
- `global-change-definition-css-reach.py` → `global-change-definition-css-reach.txt`: which of the
  stylesheet's 3 995 rules can actually reach this window, measured for this package and for the two
  modal windows that shipped before it. See "The styling gap, measured and left open".

The client gap this document used to record is closed: `…/run-record` now has a call in
`src/global-change-api.ts` (`recordDefinitionRun`, with the kinded body built in
`src/global-change-contract.ts`) and the window reports a finished drive through it, so the witness
line no longer reads `GAP … has no client call yet`. The receipt parser rejects a body whose
`run_ids` are not all readable text, because a silently shortened list would let the window report
fewer runs than ran.

The view layer is tested against the served payloads, not a mock narrative:
`apps/web/src/workspace-global-changes.test.ts` (16 tests) drives the mounted window with the
catalogue, list, document, run-plan, both previews, both runs and the receipt the composition
actually answered. It asserts the two revisions that share one field name (the plan carries the
**project** revision 7, the save carries the **specification** revision 1), that apply only opens
on the step whose own preview returned the token, that a `GLOBAL_CHANGE_NO_MATCHES` refusal stops
the sequence before any apply, and that the reported results are
`[{position: 0, status: "applied", run_id: "GCH-1"}, {position: 1, …, "GCH-2"}]`.

One of those tests found a real hole while it was being written: the Plan button is disabled for a
subject the v1 engine cannot evaluate, but `doPlan` did not re-check that, so a console click could
still issue a plan the engine would never run. The handler now refuses it (`state.editing.subject
!== GLOBAL_CHANGE_SUPPORTED_SUBJECT` → warning, no request), which is the same discipline the
read-only refusals already follow: `disabled` is a hint, not a gate.

The privilege citations themselves are not taken on trust:
`tests/test_privilege_gates_v26.py::test_the_cited_page_of_the_committed_help_carries_the_box`
re-reads every cited box out of the committed `docs/reference/help/engineering-v26/pages.txt`, so
`project.run_global_change` → v26 p.491 and `global.edit_global_change_definitions` → v26 p.482 fail
if the page ever moves. That suite passes with both new rules present (93 tests).

## The styling gap, measured and left open

The window emits 12 classes. Read against `apps/web/public/styles.css`, **every rule that styles any
of them is scoped behind a `.cp-p6` ancestor** — 85 rules (`cp-register-table` 42,
`cp-register-filters` 16, `cp-admin-body` 8, `cp-calendar-notice` 4, `cp-register-toolbar` 4,
`cp-table-scroll` 4, `cp-register-notice` 3, `cp-register-tabs` 3, `cp-calendar-empty` 1) — and the
modal is appended to `document.body`, which is outside `.cp-p6` (`src/main.ts` puts `cp-p6` on the app
shell). Three of the window's own hooks (`cp-gchange-row`, `cp-gchange-rows`, `cp-gchange-statement`)
have no rule at all. The measurement is a script, not prose:
`global-change-definition-css-reach.py` → `global-change-definition-css-reach.txt` (3 995 rules parsed,
both tracked copies of the stylesheet verified byte-identical, every reported line number cross-checked
against the file).

This is not a defect this package introduced, and the reason it is left open is measured rather than
assumed. The same script run over the other modal windows in this app gives the shape of the gap:
the merged Comparisons window (`workspace-comparisons.ts`, merged as `90033e9bc`) emits 10 classes and
the identical 85 rules are behind `.cp-p6`, and line 2's owner-authored scenario-merge dialog emits 20
classes with only 22 rules of its own (4 behind `.cp-p6`), so it survives on `.cp-desktop-dialog`,
`.cp-dialog-buttons` and browser defaults. Four windows, one missing decision: the app has no CSS
strategy for a body-appended modal that reuses register markup. Adding `cp-p6` to the `<dialog>` is not
the fix: the bare `.cp-p6` rule (`styles.css:5213`) declares `display: flex; height: 100vh;
overflow: hidden`, which would turn the modal into a clipped full-viewport box (the only other bare
rule, `styles.css:6766`, is a narrow media override). The one in-repo precedent for styling a modal is
per-window sizing — `.cp-desktop-dialog.cp-columns-dialog { width: min(860px, …) }` at
`styles.css:8440` and the `[data-desktop-dialog="…"]` widths at 3905-3908, 3961, 10812 — which would
widen the frame here but leave the tabs, filters and 9-column table on browser defaults.

So the honest state is: the register is reachable and behaves correctly (the tests and witnesses above
are the evidence), and it renders unframed until the app decides how a modal should inherit the
`.cp-p6` register styles. That is one owner decision covering all four windows, not four patches, and
this package does not pre-empt it. Nothing was claimed as "styled" anywhere in this document.

