# P6 Activity Dissolve and Fill Down — write-contract request (ENG-KEY-K023 / K033)

Status: design only. No endpoint, no command and no register row is changed by this branch. It exists so the
server contract can be agreed with the owning line while line 5 keeps the shell/menu/register side ready to
wire in one small follow-up.

## 1. What Help v26 actually says

Dissolve is an **activity** command, not a WBS command:

- `pages.txt:2077` — `Alt-E, O    Dissolve` (the Edit-menu hot-key table).
- `pages.txt:2920-2926` — Edit Toolbar row: "Dissolve — Deletes the selected activity and joins its predecessor
  and successor activities with a finish to start relationship. This command is enabled when you select an
  activity …" with the window column reading **Activities**.
- `pages.txt:4779-4783` — the command table repeats the sentence and the path `Edit > Dissolve`.
- `pages.txt:11283-11300` — the topic "Dissolve an activity": dissolving removes the activity and rejoins the
  network; **an activity without both a predecessor and a successor cannot be dissolved**; when re-linking, the
  first half of the predecessor→dissolved relationship becomes the first half of predecessor→each successor, and
  the second half of each new relationship stays what it was against the dissolved activity.

Fill Down is a **table cell** command:

- `pages.txt:3000-3004` — "When you select multiple rows in a table, choosing this command copies text from one
  row to successive rows in a column", available in "All windows with table views", Edit Toolbar.
- `pages.txt:4837` (and the `Ctrl+E` row of the hot-key table) binds the same behaviour to Ctrl+E.

## 2. What the product says today, and why the register text is wrong

- `apps/web/src/workspace-desktop-shell.ts:592` and `apps/web/src/workspace-view.ts:5285` explain the disabled
  Dissolve as "Dissolving a **WBS band** while keeping its activities has no server contract; move its activities
  and delete the band instead"; `workspace-desktop-shell.ts:1502` titles the toolbar button "Dissolve the
  selected WBS band" and restricts it to `windows: ["schedule", "wbs"]`;
  `apps/web/src/workspace-toolbar-registry.ts:133` mixes both readings.
- `docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs:389-395` (K023) repeats the WBS-band reading in its
  `why` field.

Both are divergences from Help §1: the command's object is an activity and its effect is relationship surgery, so
the WBS-band sentence must be replaced, and the command's window scope must include the Activities window. This
correction belongs to the register sitting together with K033's flip; it is not a code change on its own.

*Landed - this section is kept as the request's history, not re-pointed.* PR #2920 (merge `3aefe9b1c`, landing
`88ccc8444`) shipped the correction this section asks for: the product's Dissolve strings state Help's activity
semantics and its refusal precondition (`apps/web/src/workspace-desktop-shell.ts:999`, the toolbar title at
`:2323`), the command is scoped to the Activities column of the schedule window, and the WBS-band reading is out of
the register as well - `build-key-matrix.mjs`'s K023 row is VERIFIED / `RESOLVED_BY_2920` on that evidence, with the
served walk in `tests/test_dissolve_production_composition.py`. The coordinates above stay where they were measured
when this was written: re-pointing them would make the retired WBS-band reading look current. K033's flip waits on
the fill-down write contract's landing (PR #2932 at this writing).

## 3. Contract request A — atomic activity dissolve

`POST /api/projects/<id>/p6/activities/<activity_id>/dissolve`

Request: `{"expected_revision": <int>, "idempotency_key": "<string>"}`.

Behaviour, in one transaction:

1. Read the activity's relationship set. Refuse when it has no predecessor or no successor
   → `409 P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS` (Help `pages.txt:11287-11288` — the command is documented as
   enabled only for such activities, so the refusal is the server half of the same rule).
2. For every successor that was linked to the dissolved activity, create predecessor→successor where the type's
   first half comes from predecessor→dissolved and the second half from dissolved→successor
   (`pages.txt:11289-11300`).
3. Delete the activity, bump the project revision, and write one audit row listing every relationship created
   and removed.

Response: `{"kind":"activity_dissolve","activity_id":…,"created_relationships":[…],"removed_relationships":[…],
"project_revision":<new>}`. Errors: `P6_ACTIVITY_NOT_FOUND`, `P6_REVISION_CONFLICT`, `P6_WRITE_FORBIDDEN`,
`P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS`, and one deliberate refusal: **an activity that has child activities** —
Help's topic never says what happens to children, so the contract refuses with
`P6_ACTIVITY_DISSOLVE_HAS_CHILDREN` instead of inventing a re-parent rule; the register records that as the
documented boundary of the row, and the child case stays on Delete + Move.

Owner: `src/construction_pm/http/project_lifecycle_routes.py` (it already routes `/p6/relationships` at line
4107 and owns the activity verbs) and the p6 relationship service — **line 3's files**. Line 5 touches none of
them.

## 4. Contract request B — Fill Down as a scoped write over the global-change engine

The merged Replace work (main `18f32bd14`) already gives the engine `contains`/`not_contains` filters and a
preview→apply, single-use token, fingerprint and run-audit path. Fill Down needs one more thing: a **row scope**
instead of a value filter, because "successive rows in a column" is an ordered selection, not a predicate.

Proposed minimal extension, reusing the existing contract rather than a new endpoint:

- allow `{"field":"activity_id","operator":"in","operand":[…ids…]}` as a condition for any writable field kind
  (ids come from the client's ordered selection, so the engine stays the single place that decides whether a row
  is written);
- `{"field":<column>,"operator":"set","value":<source cell value>}` as the assignment — `set` already exists;
- the preview returns the same three counts, so the user sees how many rows change before anything is written.

Client half (line 5, plus one boundary crossing):

- the activity grid has no notion of a current cell, which is exactly why
  `workspace-desktop-shell.ts:993` disables the command; a current-cell model must be added around the existing
  row machinery in `apps/web/src/workspace-view.ts` — the row key handler at `:1802-1810`, the selection request
  at `:1708` and the header hit-test at `:2124` are the three anchors, and the plan is one focusable cell per row
  of the active column, drawn with a ring, keyboard-moved, and never editable in place (values keep being written
  through the activity update path, so CUBI's "edit in Activity Details" model is preserved);
- then `edit.fill-down` (`workspace-desktop-shell.ts:1093,1649,2322`) and `workspace-toolbar-registry.ts:170,347`
  lose their `always(disabled)` reasons and gain the preview→apply flow, mirroring `workspace-replace.ts`.

`workspace-view.ts` is line 3's file, so by shared rule 6 the cell model must land in one PR with line 3 rather
than as a line 5 patch; the anchors above are the whole intersection and are deliberately small.

## 5. K130 and K134, recorded so no row is left without a status

- **K130 Spell Check** (`pages.txt:2251` and `4853`, F7): no spelling surface exists anywhere in the tree — the
  text inputs ship `spellcheck="false"` and no word list exists in the repository. Building the row means
  vendoring a dictionary, i.e. a dependency decision, not a shortcut. Disposition stays
  `BLOCKED_MISSING_SURFACE` with the read-only probe `apps/web/e2e/k130-k134-read-only-probe.mjs` as the witness
  that F7 reaches the page and nothing consumes it.
- **K134 Disable Auto-Reorganization** (`pages.txt:2263`, explanation `24291-24334`, Shift+F12): there is no
  automatic WBS reorganisation in the product, so the toggle would switch nothing off;
  `apps/web/src/workspace-desktop-shell.test.ts` keeps Shift+F12 unbound precisely so the chord is not faked.
  Disposition stays `BLOCKED_MISSING_SURFACE`, same probe, and the work belongs to whichever line builds
  auto-reorganisation.

## 6. Acceptance plan when the contracts exist

Each unit gets an eight-scenario harness on the local full-stack preview, on the model of
`apps/web/e2e/edit-replace-v26.mjs`: command reach (menu + toolbar), the Help hot-key sequence, enabled/disabled
state derived from Help's own precondition (Dissolve: predecessor + successor), refusal with the Help reason when
the precondition fails, a write that changes real data and is then reverted in the same scenario, a run/audit read
over HTTP, reload persistence, and the fa/RTL pass — plus the register flip in
`build-key-matrix.mjs:389` (K023) and `:403` (K033) with the three parity registers moving together.
